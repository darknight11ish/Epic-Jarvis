//! Settings -> "Routines" (2026-12-13; backend jarvis_routines.py;
//! JARVIS-API.md "Routines you say once").
//!
//! Two commands, Settings window only (permissions/surfaces.toml):
//!
//! * [`get_routines`] - `GET /api/routines`: the routines the owner saved by
//!   chat or Atlas Live (a name and his own sentences) and whether "Run
//!   routines by name" is on. A read.
//! * [`set_routines`] - `POST /api/routines`: EITHER `{"enabled": bool}` for
//!   the switch OR `{"delete": name}` for one routine. Never a save: a routine
//!   is made by saying it, so every step is a sentence the owner wrote.
//!
//! NEITHER IS HELD ON A STALE LINK and neither raises a card, the prompt
//! coach's shape: the switch only stops or restarts names the owner set up
//! (each step still raises its own card when it runs), and a delete removes a
//! routine he can say again. Written down here so "no card" stays a decision.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const ROUTINES_PATH: &str = "/api/routines";

/// What a backend without `jarvis_routines.py` is told. The page holds the
/// same words (`routines-settings.js`, `MISSING`).
pub(crate) const ROUTINES_MISSING: &str =
    "Your PC's Atlas cannot show routines yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const MAX_NAME_CHARS: usize = 40;

const READ_TIMEOUT: Duration = Duration::from_secs(15);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

fn readable(v: &serde_json::Value) -> bool {
    v.get("enabled").is_some_and(|e| e.is_boolean())
        && v.get("routines")
            .and_then(|r| r.as_array())
            .is_some_and(|rows| {
                rows.iter().all(|r| {
                    r.get("name").is_some_and(|n| n.is_string())
                        && r.get("steps").is_some_and(|s| s.is_array())
                })
            })
}

/// [`get_routines`]'s reading of the answer: the PC's own body once it really
/// carries `enabled` and a `routines` list of `{name, steps}`;
/// `available: false` from a PC without the route; the PC's own sentence
/// otherwise.
pub(crate) fn view_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(readable)
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": ROUTINES_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A change's answer: the same body as the read (the PC sends the whole view
/// back with `said`), [`ROUTINES_MISSING`] from an older PC, and the PC's own
/// sentence for a refusal.
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(readable)
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Err(ROUTINES_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// The body of ONE change, or why it is not sent: the switch, or one delete,
/// never both and never neither.
pub(crate) fn change_body(
    enabled: Option<bool>,
    delete: Option<&str>,
) -> Result<serde_json::Value, String> {
    match (enabled, delete.map(str::trim)) {
        (Some(on), None) => Ok(serde_json::json!({ "enabled": on })),
        (None, Some(name)) if !name.is_empty() && name.chars().count() <= MAX_NAME_CHARS => {
            Ok(serde_json::json!({ "delete": name }))
        }
        (None, Some(_)) => Err("Name the routine to delete.".to_string()),
        _ => Err("Change one thing at a time: the switch, or one routine.".to_string()),
    }
}

/// One change from the page, as ONE nested object - the prompt coach's lesson
/// (prompt_coach.rs `CoachChange`): one object has no argument order to get
/// wrong.
#[derive(serde::Deserialize, Default, Debug)]
#[serde(default)]
pub struct RoutinesChange {
    pub enabled: Option<bool>,
    pub delete: Option<String>,
}

/// The saved routines and the switch: `GET /api/routines`.
#[tauri::command]
pub async fn get_routines(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{ROUTINES_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

/// The switch, or one delete: `POST /api/routines`, sent by the page as
/// `{change: {enabled}}` or `{change: {delete}}`. At once, no card - see
/// this module's note at the top.
#[tauri::command]
pub async fn set_routines(
    app: AppHandle,
    change: RoutinesChange,
) -> Result<serde_json::Value, String> {
    let body = change_body(change.enabled, change.delete.as_deref())?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{ROUTINES_PATH}"))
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
    use super::{change_answer, change_body, view_answer, ROUTINES_MISSING, ROUTINES_PATH};

    /// jarvis_routines.view(), word for word.
    const VIEW: &str = r#"{"ok": true, "enabled": true, "routines": [
        {"name": "movie night", "steps": ["turn on quiet hours", "set a timer for 2 hours"]}],
        "max_routines": 20, "max_steps": 6}"#;

    #[test]
    fn the_view_is_passed_on_unchanged() {
        let want: serde_json::Value = serde_json::from_str(VIEW).unwrap();
        assert_eq!(view_answer(200, VIEW).unwrap(), want);
        assert_eq!(ROUTINES_PATH, "/api/routines");
        assert!(view_answer(200, r#"{"ok": true}"#).is_err());
        assert!(view_answer(200, r#"{"enabled": true, "routines": [{"name": 1}]}"#).is_err());
        let old = view_answer(404, "").unwrap();
        assert_eq!(old["available"], false);
        assert_eq!(old["why"], ROUTINES_MISSING);
    }

    #[test]
    fn a_change_is_the_switch_or_one_delete() {
        assert_eq!(
            change_body(Some(false), None).unwrap(),
            serde_json::json!({"enabled": false})
        );
        assert_eq!(
            change_body(None, Some(" movie night ")).unwrap(),
            serde_json::json!({"delete": "movie night"})
        );
        assert!(change_body(None, None).is_err());
        assert!(change_body(Some(true), Some("movie night")).is_err());
        assert!(change_body(None, Some("  ")).is_err());
        assert_eq!(change_answer(200, VIEW).unwrap()["enabled"], true);
        assert_eq!(change_answer(404, "").unwrap_err(), ROUTINES_MISSING);
        let body = serde_json::json!({"ok": false, "why": "You have no routine called \"x\"."})
            .to_string();
        assert!(change_answer(400, &body).is_err());
    }
}
