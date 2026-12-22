//! The coaching dial and pause (2026-12-12): "never pushes harder than I
//! want". One route, `GET`/`POST /api/coaching` (`jarvis_coaching.py`; the
//! module installs it through its own drop-in folder, so no patch carries this
//! feature).
//!
//! Two commands:
//!
//! * [`get_coaching`] - `GET /api/coaching`: the three dial positions with the
//!   PC's own labels and reasons, the one in force, and whether coaching is
//!   paused (and until when). A read, never held, never a card.
//! * [`set_coaching`] - `POST /api/coaching` with ONE change: `{"push": "off" |
//!   "gentle" | "firm"}`, `{"pause": true, "days": 1..90}` (days left out:
//!   until resumed) or `{"pause": false}`. Cardless both ways - it only changes
//!   how often Atlas nudges the owner about their own habits and goals. An
//!   alarm, timer or reminder is never touched, whatever the dial says.
//!
//! A MODEL ANSWER CAN NEVER CHANGE IT: there is no model tool for this
//! feature, and the only writers are this command, the phone's matching
//! control and the deterministic chat sentences in `jarvis_quick.py`.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

/// The one route. Both commands use it.
pub(crate) const COACHING_PATH: &str = "/api/coaching";

/// What a backend without `jarvis_coaching.py` is told. The Settings page
/// carries the same sentence as its own fallback.
pub(crate) const COACHING_MISSING: &str =
    "Your PC's Atlas has no coaching setting yet - run apply-patches.ps1 on the PC.";

/// A 2xx whose body this app cannot read. Never drawn as a chosen position.
const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const READ_TIMEOUT: Duration = Duration::from_secs(15);
/// A write touches one small JSON file on the PC; generous only because it may
/// queue behind a busy backend.
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

/// A route this PC's backend does not have: a 404, or the 503 an unpatched
/// module answers with `available: false`.
fn missing(code: u16, body: &str) -> bool {
    code == 404
        || (code == 503
            && serde_json::from_str::<serde_json::Value>(body)
                .ok()
                .and_then(|v| v.get("available").and_then(|a| a.as_bool()))
                == Some(false))
}

/// True when a body really carries what the card draws: the position, the
/// choices and the pause flag.
fn readable_state(v: &serde_json::Value) -> bool {
    v.get("push").is_some_and(|s| s.is_string())
        && v.get("choices").is_some_and(|c| c.is_array())
        && v.get("paused").is_some_and(|p| p.is_boolean())
}

/// [`get_coaching`]'s reading of the answer.
pub(crate) fn view_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(readable_state)
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status, body) {
        return Ok(serde_json::json!({ "available": false, "why": COACHING_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A change's answer. `said` is required too, because the page words its line
/// from it - a body without it would have the page claim a state the PC never
/// named.
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| readable_state(v) && v.get("said").is_some_and(|s| s.is_string()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status, body) {
        return Err(COACHING_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// The one body a change sends: ONE change. A dial position wins if a caller
/// passes both, so the PC never sees two changes at once (it would refuse
/// them). Nothing given means nothing to change, which the PC refuses in words.
pub(crate) fn change_body(
    push: Option<&str>,
    pause: Option<bool>,
    days: Option<u32>,
) -> serde_json::Value {
    let mut body = serde_json::Map::new();
    if let Some(p) = push {
        body.insert("push".to_string(), serde_json::Value::from(p));
    } else if let Some(on) = pause {
        body.insert("pause".to_string(), serde_json::Value::from(on));
        if on {
            if let Some(d) = days {
                body.insert("days".to_string(), serde_json::Value::from(d));
            }
        }
    }
    serde_json::Value::Object(body)
}

/// The setting as it stands: `GET /api/coaching`. A read.
#[tauri::command]
pub async fn get_coaching(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{COACHING_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

/// ONE change: the dial, a pause, or the end of a pause. Cardless both ways.
#[tauri::command]
pub async fn set_coaching(
    app: AppHandle,
    push: Option<String>,
    pause: Option<bool>,
    days: Option<u32>,
) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{COACHING_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&change_body(push.as_deref(), pause, days))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    change_answer(status, &body)
}

#[cfg(test)]
mod tests {
    use super::{change_answer, change_body, view_answer, COACHING_MISSING, COACHING_PATH};

    /// The PC's own answer, in the shape `jarvis_coaching.state()` writes.
    const VIEW: &str = r#"{"ok": true, "push": "gentle", "default": "gentle",
        "title": "Coaching", "detail": "...",
        "choices": [{"id": "off", "label": "Off", "why": "..."}],
        "paused": false, "paused_until": null, "quiet": false,
        "status": "Coaching is gentle."}"#;

    #[test]
    fn the_real_view_is_passed_on_unchanged_and_the_route_is_the_agreed_one() {
        let view: serde_json::Value = serde_json::from_str(VIEW).unwrap();
        assert_eq!(view_answer(200, VIEW).unwrap(), view);
        assert_eq!(COACHING_PATH, "/api/coaching");
    }

    #[test]
    fn a_change_sends_exactly_one_change() {
        assert_eq!(
            change_body(Some("firm"), None, None),
            serde_json::json!({ "push": "firm" })
        );
        assert_eq!(
            change_body(None, Some(true), Some(7)),
            serde_json::json!({ "pause": true, "days": 7 })
        );
        assert_eq!(
            change_body(None, Some(true), None),
            serde_json::json!({ "pause": true })
        );
        // Days never ride with a resume, and the dial wins over a pause.
        assert_eq!(
            change_body(None, Some(false), Some(7)),
            serde_json::json!({ "pause": false })
        );
        assert_eq!(
            change_body(Some("off"), Some(true), Some(3)),
            serde_json::json!({ "push": "off" })
        );
    }

    #[test]
    fn a_missing_module_is_said_in_words_not_read_as_a_position() {
        let got = view_answer(404, "{}").unwrap();
        assert_eq!(got["available"], false);
        assert_eq!(got["why"], COACHING_MISSING);
        assert_eq!(change_answer(404, "{}").unwrap_err(), COACHING_MISSING);
    }

    #[test]
    fn an_unreadable_body_is_never_read_as_a_chosen_position() {
        assert!(view_answer(200, r#"{"push": "gentle"}"#).is_err());
        assert!(view_answer(200, r#"{"push": "gentle", "choices": []}"#).is_err());
        assert!(change_answer(200, VIEW).is_err());
        let ok = change_answer(
            200,
            r#"{"push": "firm", "choices": [], "paused": false, "said": "Coaching is firm now."}"#,
        )
        .unwrap();
        assert_eq!(ok["push"], "firm");
    }
}
