//! Atlas's trash bin (2026-12-13, the owner's ask: "anything Atlas deletes, notes or
//! files, goes there first and is kept for a set time", with the keep time his to
//! change for everything, per type and per item). One route, `GET`/`POST
//! /api/trash` (`jarvis_trash.py`; the module installs it through its own drop-in
//! folder, so no patch carries it).
//!
//! * [`get_trash`] - what is in the trash, the keep times and whether a card waits.
//!   A read.
//! * [`trash_change`] - ONE change: restore one item, change a keep time, delete
//!   chosen items for good, or empty the trash. Restoring and lengthening a keep
//!   time happen at once; deleting for good and SHORTENING a keep time make the PC
//!   raise ONE approval card listing what it would delete, and nothing happens
//!   without a person's yes. This command builds the body from its own typed
//!   arguments, so the page cannot send anything else.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const TRASH_PATH: &str = "/api/trash";

/// What a backend without `jarvis_trash.py` is told.
pub(crate) const TRASH_MISSING: &str =
    "Your PC's Atlas has no trash bin yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

/// The five changes the PC knows. Anything else is refused here, before any call.
pub(crate) const ACTIONS: [&str; 5] = ["restore", "delete", "empty", "keep", "settings"];

const READ_TIMEOUT: Duration = Duration::from_secs(15);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

/// A read's answer: the PC's own body once it carries the `items` list.
pub(crate) fn view_trash(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("items").is_some_and(|s| s.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": TRASH_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A change's answer. 200 (done, or nothing to do) and 202 (a card is waiting) both
/// carry the PC's own `message` and a fresh `view`; a 202 is NOT a done change.
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| {
                v.get("message").is_some_and(|s| s.is_string())
                    && v.get("view").is_some_and(|s| s.get("items").is_some())
            })
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Err(TRASH_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// A keep time as the PC reads it: a whole number of days, "forever" or "default".
fn keep_value(raw: &serde_json::Value) -> Option<serde_json::Value> {
    match raw {
        serde_json::Value::Number(n) => n
            .as_u64()
            .filter(|d| (1..=3650).contains(d))
            .map(|d| serde_json::json!(d)),
        serde_json::Value::String(s) if s == "forever" || s == "default" => {
            Some(serde_json::json!(s))
        }
        _ => None,
    }
}

/// The ONE body a change sends, built from typed arguments; `Err` (plain words)
/// for anything the PC would refuse anyway, so a bad tap never reaches it.
pub(crate) fn change_body(
    action: &str,
    id: Option<&str>,
    ids: Option<&[String]>,
    keep: Option<&serde_json::Value>,
    default_keep: Option<&serde_json::Value>,
    types: Option<&serde_json::Value>,
) -> Result<serde_json::Value, String> {
    if !ACTIONS.contains(&action) {
        return Err("That is not a change the trash knows.".to_string());
    }
    let clean_id = |raw: Option<&str>| -> Result<String, String> {
        let id = raw.map(str::trim).unwrap_or("");
        if id.is_empty() || id.len() > 64 || !id.chars().all(|c| c.is_ascii_alphanumeric()) {
            return Err("Pick one item in the trash first.".to_string());
        }
        Ok(id.to_string())
    };
    match action {
        "empty" => Ok(serde_json::json!({ "do": "empty" })),
        "restore" => Ok(serde_json::json!({ "do": "restore", "id": clean_id(id)? })),
        "delete" => {
            let list = ids.unwrap_or(&[]);
            if list.is_empty() || list.len() > 50 {
                return Err("Pick between 1 and 50 items to delete for good.".to_string());
            }
            let mut out = Vec::with_capacity(list.len());
            for one in list {
                out.push(clean_id(Some(one))?);
            }
            Ok(serde_json::json!({ "do": "delete", "ids": out }))
        }
        "keep" => {
            let keep = keep.and_then(keep_value).ok_or_else(|| {
                "A keep time is 1 to 3650 days, forever, or the default.".to_string()
            })?;
            Ok(serde_json::json!({ "do": "keep", "id": clean_id(id)?, "keep": keep }))
        }
        _ => {
            let mut body = serde_json::json!({ "do": "settings" });
            if let Some(d) = default_keep {
                let d = keep_value(d)
                    .filter(|k| k.is_u64() || k == "forever")
                    .ok_or_else(|| {
                        "The default keep time is 1 to 3650 days, or forever.".to_string()
                    })?;
                body["default"] = d;
            }
            if let Some(t) = types {
                let obj = t
                    .as_object()
                    .ok_or_else(|| "Send the item types as a list of keep times.".to_string())?;
                let mut out = serde_json::Map::new();
                for (name, value) in obj {
                    if !["notes", "documents", "pictures", "other"].contains(&name.as_str()) {
                        return Err(
                            "The item types are notes, documents, pictures and other.".to_string()
                        );
                    }
                    let v = keep_value(value).ok_or_else(|| {
                        "A type's keep time is 1 to 3650 days, forever, or the default.".to_string()
                    })?;
                    out.insert(name.clone(), v);
                }
                body["types"] = serde_json::Value::Object(out);
            }
            if body.get("default").is_none() && body.get("types").is_none() {
                return Err("Choose a keep time to change first.".to_string());
            }
            Ok(body)
        }
    }
}

/// What is in the trash: `GET /api/trash`. A read.
#[tauri::command]
pub async fn get_trash(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{TRASH_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_trash(status, &body)
}

/// ONE change. Deleting for good and a shorter keep time raise a card on the PC;
/// nothing is deleted or shortened without a yes.
#[tauri::command]
pub async fn trash_change(
    app: AppHandle,
    action: String,
    id: Option<String>,
    ids: Option<Vec<String>>,
    keep: Option<serde_json::Value>,
    default_keep: Option<serde_json::Value>,
    types: Option<serde_json::Value>,
) -> Result<serde_json::Value, String> {
    let body = change_body(
        &action,
        id.as_deref(),
        ids.as_deref(),
        keep.as_ref(),
        default_keep.as_ref(),
        types.as_ref(),
    )?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{TRASH_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    change_answer(status, &text)
}

#[cfg(test)]
mod tests {
    use super::{change_answer, change_body, view_trash, TRASH_MISSING, TRASH_PATH};
    use serde_json::json;

    const VIEW: &str = r#"{"ok": true, "title": "Trash", "count": 0, "items": [],
        "keep": {"default": 30}}"#;

    #[test]
    fn the_real_view_is_passed_on_and_the_route_is_the_agreed_one() {
        let view: serde_json::Value = serde_json::from_str(VIEW).unwrap();
        assert_eq!(view_trash(200, VIEW).unwrap(), view);
        assert_eq!(TRASH_PATH, "/api/trash");
    }

    #[test]
    fn each_change_sends_only_its_own_fields() {
        assert_eq!(
            change_body("empty", Some("x"), None, None, None, None).unwrap(),
            json!({"do": "empty"})
        );
        assert_eq!(
            change_body("restore", Some("ab12"), None, None, None, None).unwrap(),
            json!({"do": "restore", "id": "ab12"})
        );
        assert_eq!(
            change_body(
                "delete",
                None,
                Some(&["a1".to_string(), "b2".to_string()]),
                None,
                None,
                None
            )
            .unwrap(),
            json!({"do": "delete", "ids": ["a1", "b2"]})
        );
        assert_eq!(
            change_body(
                "keep",
                Some("a1"),
                None,
                Some(&json!("forever")),
                None,
                None
            )
            .unwrap(),
            json!({"do": "keep", "id": "a1", "keep": "forever"})
        );
        assert_eq!(
            change_body(
                "settings",
                None,
                None,
                None,
                Some(&json!(60)),
                Some(&json!({"pictures": "default"}))
            )
            .unwrap(),
            json!({"do": "settings", "default": 60, "types": {"pictures": "default"}})
        );
    }

    #[test]
    fn a_bad_change_never_reaches_the_pc() {
        assert!(change_body("rm", None, None, None, None, None).is_err());
        assert!(change_body("restore", Some("../x"), None, None, None, None).is_err());
        assert!(change_body("delete", None, Some(&[]), None, None, None).is_err());
        assert!(change_body("keep", Some("a1"), None, Some(&json!(0)), None, None).is_err());
        assert!(change_body("settings", None, None, None, Some(&json!("default")), None).is_err());
        assert!(change_body(
            "settings",
            None,
            None,
            None,
            None,
            Some(&json!({"music": 3}))
        )
        .is_err());
        assert!(change_body(
            "settings",
            None,
            None,
            None,
            None,
            Some(&json!({"notes": null}))
        )
        .is_err());
        assert!(change_body("settings", None, None, None, None, None).is_err());
    }

    #[test]
    fn a_missing_module_is_said_in_words() {
        let got = view_trash(404, "{}").unwrap();
        assert_eq!(got["available"], false);
        assert_eq!(got["why"], TRASH_MISSING);
        assert_eq!(change_answer(404, "{}").unwrap_err(), TRASH_MISSING);
    }

    #[test]
    fn a_waiting_card_is_an_answer_and_an_unreadable_body_is_not() {
        let waiting = r#"{"ok": true, "waiting": true, "message": "Waiting for your yes.",
            "view": {"items": []}}"#;
        assert!(change_answer(202, waiting).is_ok());
        assert!(view_trash(200, r#"{"title": "x"}"#).is_err());
        assert!(change_answer(200, r#"{"message": "hi"}"#).is_err());
    }
}
