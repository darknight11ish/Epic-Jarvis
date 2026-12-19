//! Smart memory's five switches (2026-12-13): "build all of them with the
//! ability to turn them off". One route, `GET`/`POST /api/memory/smart`
//! (`jarvis_smart_memory.py`; the module installs it through its own drop-in
//! folder, so no patch carries this feature).
//!
//! Two commands:
//!
//! * [`get_smart_memory`] - `GET /api/memory/smart`: the five switches with the
//!   PC's own titles and details, and whether each is on. A read, never a card.
//! * [`set_smart_memory`] - `POST /api/memory/smart {"switch": id, "on": bool}`:
//!   ONE switch, cardless in both directions. No switch removes a fact by
//!   itself: a tidy question still asks before anything changes.
//!
//! The values are the PC's own, so a chat sentence ("turn on quieter recall")
//! changes the same thing these switches show.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

/// The one route. Both commands use it; a change is the same path as a POST.
pub(crate) const SMART_MEMORY_PATH: &str = "/api/memory/smart";

/// What a backend without `jarvis_smart_memory.py` is told. The Settings page
/// carries the same sentence as its own fallback.
pub(crate) const SMART_MEMORY_MISSING: &str =
    "Your PC's Atlas has no smart memory switches yet - run apply-patches.ps1 on the PC.";

/// A 2xx whose body this app cannot read. Never drawn as a switch state.
const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const READ_TIMEOUT: Duration = Duration::from_secs(15);
/// A write touches one small JSON file on the PC; nothing here calls a model.
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

/// A route this PC's backend does not have: a 404, or a 503 that says
/// `available: false`.
fn missing(code: u16, body: &str) -> bool {
    code == 404
        || (code == 503
            && serde_json::from_str::<serde_json::Value>(body)
                .ok()
                .and_then(|v| v.get("available").and_then(|a| a.as_bool()))
                == Some(false))
}

/// Every switch row carries an id and a real true/false. A row without them is
/// not drawn as a state, because a state that cannot be read is not "off".
fn switches_readable(v: &serde_json::Value) -> bool {
    v.get("switches")
        .and_then(|s| s.as_array())
        .is_some_and(|rows| {
            !rows.is_empty()
                && rows.iter().all(|r| {
                    r.get("id").is_some_and(|i| i.is_string())
                        && r.get("on").is_some_and(|o| o.is_boolean())
                })
        })
}

/// [`get_smart_memory`]'s reading of the answer: the PC's own body once it
/// carries the switch list, `available: false` from a PC without the route.
pub(crate) fn view_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(switches_readable)
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status, body) {
        return Ok(serde_json::json!({ "available": false, "why": SMART_MEMORY_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A change's answer: the PC's own body on a 2xx (it must carry the switch
/// list and the PC's sentence, `said`), [`SMART_MEMORY_MISSING`] from a PC
/// without the route, and the PC's own sentence otherwise.
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| switches_readable(v) && v.get("said").is_some_and(|s| s.is_string()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status, body) {
        return Err(SMART_MEMORY_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// The one body a change sends: one switch and its new value, nothing else.
pub(crate) fn change_body(switch: &str, on: bool) -> serde_json::Value {
    serde_json::json!({ "switch": switch, "on": on })
}

/// The five switches as they stand: `GET /api/memory/smart`. A read.
#[tauri::command]
pub async fn get_smart_memory(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{SMART_MEMORY_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

/// ONE switch on or off. Cardless both ways.
#[tauri::command]
pub async fn set_smart_memory(
    app: AppHandle,
    switch: String,
    on: bool,
) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{SMART_MEMORY_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&change_body(&switch, on))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    change_answer(status, &body)
}

#[cfg(test)]
mod tests {
    use super::{change_answer, change_body, view_answer, SMART_MEMORY_MISSING, SMART_MEMORY_PATH};

    /// The PC's own answer shape (`jarvis_smart_memory.state()`).
    const VIEW: &str = r#"{"ok": true, "title": "Smart memory", "detail": "...",
        "switches": [{"id": "skip_questions", "title": "Skip passing questions",
                      "detail": "...", "on": true, "default": true},
                     {"id": "quiet_recall", "title": "Quieter recall",
                      "detail": "...", "on": false, "default": false}],
        "tidy_on": true, "words": "..."}"#;

    #[test]
    fn the_real_view_is_passed_on_unchanged_and_the_route_is_the_agreed_one() {
        let view: serde_json::Value = serde_json::from_str(VIEW).unwrap();
        assert_eq!(view_answer(200, VIEW).unwrap(), view);
        assert_eq!(SMART_MEMORY_PATH, "/api/memory/smart");
    }

    #[test]
    fn a_change_sends_one_switch_and_its_value_only() {
        assert_eq!(
            change_body("quiet_recall", true),
            serde_json::json!({ "switch": "quiet_recall", "on": true })
        );
    }

    #[test]
    fn a_missing_module_is_said_in_words_not_read_as_off() {
        let got = view_answer(404, "{}").unwrap();
        assert_eq!(got["available"], false);
        assert_eq!(got["why"], SMART_MEMORY_MISSING);
        assert_eq!(change_answer(404, "{}").unwrap_err(), SMART_MEMORY_MISSING);
    }

    #[test]
    fn an_unreadable_body_is_never_read_as_a_switch_state() {
        assert!(view_answer(200, r#"{"switches": []}"#).is_err());
        assert!(view_answer(200, r#"{"switches": [{"id": "x", "on": "yes"}]}"#).is_err());
        assert!(
            change_answer(200, VIEW).is_err(),
            "a change reply needs the PC's sentence"
        );
        let mut with_said: serde_json::Value = serde_json::from_str(VIEW).unwrap();
        with_said["said"] = serde_json::json!("Quieter recall is on.");
        assert!(change_answer(200, &with_said.to_string()).is_ok());
    }
}
