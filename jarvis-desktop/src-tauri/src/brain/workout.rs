//! The workout coach on the Brain's Work page (2026-12-12; JARVIS-API.md
//! section 243; backend `jarvis_workout.py`).
//!
//! Step 1 of the seven the owner asked for: the style profile. The owner's
//! own description of how they train, plus the few settings the coach's code
//! reads (units, days a week, rest between sets, how to move forward, and
//! things to stay away from). Chat answers the same sentences with no model,
//! so a change made here and one made in chat land on the SAME row.
//!
//! * [`brain_workout`] - `GET /api/workout/profile`: the profile, the PC's own
//!   limits, the choices and the sentences. A read.
//! * [`brain_workout_save`] - `POST /api/workout/profile {fields...}`: changes
//!   only the fields given.
//! * [`brain_workout_clear`] - `POST /api/workout/profile {"clear": true}`:
//!   back to the starting values.
//! * [`brain_workout_log`] - `GET /api/workout/log?days=N` (step 2): the
//!   owner's logged entries, newest first. A read.
//! * [`brain_workout_log_add`] - `POST /api/workout/log {entry}`: one entry,
//!   only the fields the PC knows.
//! * [`brain_workout_log_delete`] - `POST /api/workout/log {"delete": id}`.
//! * [`brain_workout_progress`] - `GET /api/workout/progress?days=N` (step
//!   3): history and bests per exercise, from the log only. A read.
//! * [`brain_workout_ideas`] - `GET /api/workout/ideas` (step 4): ideas for
//!   next time from the owner's own last sessions. A read; the owner decides.
//!
//! No card is raised and none is needed: writing down your own training style
//! is personal logging, like ticking a to-do, and the store is never learned
//! from (`backend/test_workout.py`). Every write is held on a stale link.
//!
//! The description and the avoid list are the owner's own words, so they come
//! back blanked while "Hide memory lists and chat history" or App lock hides
//! private lists (the rule `life_log.rs` follows). The settings stay.

use tauri::AppHandle;

use super::{require_link_live, READ_TIMEOUT, WRITE_TIMEOUT};
use crate::commands;

/// A PC whose backend has no workout coach yet.
pub(crate) const WORKOUT_MISSING: &str =
    "Your PC's Atlas does not have the workout coach yet - update the backend on the PC.";

const WORKOUT_TOO_OLD: &str = "Not changed: your PC's Atlas does not have the workout coach yet.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. \
     Update the backend on the PC.";

const PROFILE: &str = "/api/workout/profile";
const LOG: &str = "/api/workout/log";
const PROGRESS: &str = "/api/workout/progress";
const IDEAS: &str = "/api/workout/ideas";

/// The fields one log entry may carry - the PC's own list
/// (`jarvis_workout._ENTRY_FIELDS`).
pub(crate) const ENTRY_FIELDS: [&str; 10] = [
    "exercise", "sets", "reps", "weight", "unit", "minutes", "rounds", "feel", "note", "day",
];

/// The fields a save may carry - the PC's own list (`jarvis_workout._FIELDS`).
pub(crate) const FIELDS: [&str; 6] = [
    "words",
    "units",
    "days_per_week",
    "rest_seconds",
    "progress",
    "avoid",
];

fn parsed(body: &str) -> Option<serde_json::Value> {
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object())
}

/// A read's answer: the object, `{"available": false}` for a PC without the
/// coach, or an error.
pub(crate) fn read_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get("profile").is_some_and(|x| x.is_object()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 || status == 501 {
        return Ok(serde_json::json!({ "available": false, "why": WORKOUT_MISSING }));
    }
    Err(commands::backend_refusal(status, body))
}

/// A write's answer: the object on success, the PC's own sentence on a refusal.
pub(crate) fn write_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body).ok_or_else(|| UNREADABLE.to_string());
    }
    if let Some(msg) = parsed(body)
        .filter(|v| v.get("ok").and_then(|o| o.as_bool()) == Some(false))
        .and_then(|v| v.get("error").and_then(|e| e.as_str()).map(str::to_string))
        .filter(|s| !s.is_empty())
    {
        return Err(msg);
    }
    if status == 404 || status == 501 {
        return Err(WORKOUT_TOO_OLD.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

/// The profile with the owner's own words taken out. Settings stay.
pub(crate) fn redact_profile(mut answer: serde_json::Value) -> serde_json::Value {
    if let Some(obj) = answer.as_object_mut() {
        if let Some(serde_json::Value::Object(p)) = obj.get_mut("profile") {
            p.insert("words".into(), serde_json::json!(""));
            p.insert("avoid".into(), serde_json::json!(""));
        }
        obj.insert("hidden".into(), serde_json::json!(true));
    }
    answer
}

/// A log read's answer: the object, `{"available": false}` for a PC whose
/// coach has no log yet, or an error.
pub(crate) fn log_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get("entries").is_some_and(|x| x.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 || status == 501 {
        return Ok(serde_json::json!({ "available": false, "why": WORKOUT_MISSING }));
    }
    Err(commands::backend_refusal(status, body))
}

/// A progress read's answer: the object, `{"available": false}` for a PC
/// whose coach has no progress view yet, or an error.
pub(crate) fn progress_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get("exercises").is_some_and(|x| x.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 || status == 501 {
        return Ok(serde_json::json!({ "available": false, "why": WORKOUT_MISSING }));
    }
    Err(commands::backend_refusal(status, body))
}

/// An ideas read's answer: the object, `{"available": false}` for a PC whose
/// coach has no ideas yet, or an error.
pub(crate) fn ideas_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get("ideas").is_some_and(|x| x.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 || status == 501 {
        return Ok(serde_json::json!({ "available": false, "why": WORKOUT_MISSING }));
    }
    Err(commands::backend_refusal(status, body))
}

/// The log with every note taken out. The exercise names and numbers stay.
pub(crate) fn redact_log(mut answer: serde_json::Value) -> serde_json::Value {
    if let Some(obj) = answer.as_object_mut() {
        if let Some(serde_json::Value::Array(rows)) = obj.get_mut("entries") {
            for row in rows.iter_mut() {
                if let Some(r) = row.as_object_mut() {
                    r.insert("note".into(), serde_json::json!(""));
                }
            }
        }
        obj.insert("hidden".into(), serde_json::json!(true));
    }
    answer
}

/// One entry, only the known fields.
pub(crate) fn entry_body(entry: &serde_json::Value) -> Option<serde_json::Value> {
    let src = entry.as_object()?;
    let mut out = serde_json::Map::new();
    for key in ENTRY_FIELDS {
        if let Some(v) = src.get(key).filter(|v| !v.is_null()) {
            out.insert(key.to_string(), v.clone());
        }
    }
    (!out.is_empty()).then_some(serde_json::Value::Object(out))
}

/// Only the known fields, so the window can never send anything else.
pub(crate) fn save_body(fields: &serde_json::Value) -> Option<serde_json::Value> {
    let src = fields.as_object()?;
    let mut out = serde_json::Map::new();
    for key in FIELDS {
        if let Some(v) = src.get(key) {
            out.insert(key.to_string(), v.clone());
        }
    }
    (!out.is_empty()).then_some(serde_json::Value::Object(out))
}

async fn post(app: &AppHandle, body: serde_json::Value) -> Result<serde_json::Value, String> {
    post_to(app, PROFILE, body).await
}

async fn post_to(
    app: &AppHandle,
    path: &str,
    body: serde_json::Value,
) -> Result<serde_json::Value, String> {
    let base = commands::jarvis_base(app);
    let response = commands::jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{path}"))
        .headers(commands::jarvis_headers(app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    write_answer(status, &text)
}

/// The owner's workout style and settings. A read.
#[tauri::command]
pub async fn brain_workout(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{PROFILE}"))
        .headers(commands::jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    let answer = read_answer(status, &body)?;
    Ok(
        if crate::lock::private_hidden(&app) && answer.get("available") != Some(&false.into()) {
            redact_profile(answer)
        } else {
            answer
        },
    )
}

/// Changes only the fields given. No card. Held on a stale link.
#[tauri::command]
pub async fn brain_workout_save(
    app: AppHandle,
    fields: serde_json::Value,
) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    let body = save_body(&fields).ok_or_else(|| "Nothing to change.".to_string())?;
    post(&app, body).await
}

/// Back to the starting values. No card, immediate. Held on a stale link.
#[tauri::command]
pub async fn brain_workout_clear(app: AppHandle) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    post(&app, serde_json::json!({ "clear": true })).await
}

/// The owner's logged workouts for the last `days` days (1 to 366). A read.
#[tauri::command]
pub async fn brain_workout_log(app: AppHandle, days: u32) -> Result<serde_json::Value, String> {
    let days = days.clamp(1, 366);
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{LOG}?days={days}"))
        .headers(commands::jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    let answer = log_answer(status, &body)?;
    Ok(
        if crate::lock::private_hidden(&app) && answer.get("available") != Some(&false.into()) {
            redact_log(answer)
        } else {
            answer
        },
    )
}

/// History and bests per exercise for the last `days` days (1 to 366). A
/// read. It carries no notes - only names, numbers and the PC's summaries.
#[tauri::command]
pub async fn brain_workout_progress(
    app: AppHandle,
    days: u32,
) -> Result<serde_json::Value, String> {
    let days = days.clamp(1, 366);
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{PROGRESS}?days={days}"))
        .headers(commands::jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    progress_answer(status, &body)
}

/// Ideas for next time, from the owner's own last sessions and the progress
/// setting they chose. A read: nothing is logged or changed by it.
#[tauri::command]
pub async fn brain_workout_ideas(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{IDEAS}"))
        .headers(commands::jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    ideas_answer(status, &body)
}

/// Logs one entry. No card. Held on a stale link.
#[tauri::command]
pub async fn brain_workout_log_add(
    app: AppHandle,
    entry: serde_json::Value,
) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    let body = entry_body(&entry).ok_or_else(|| "Nothing to log.".to_string())?;
    post_to(&app, LOG, body).await
}

/// Removes one entry. No card, immediate. Held on a stale link.
#[tauri::command]
pub async fn brain_workout_log_delete(
    app: AppHandle,
    id: u64,
) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    post_to(&app, LOG, serde_json::json!({ "delete": id })).await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_missing_route_reads_as_unavailable_not_as_an_error() {
        let a = read_answer(404, "").unwrap();
        assert_eq!(a["available"], serde_json::json!(false));
        assert_eq!(a["why"], serde_json::json!(WORKOUT_MISSING));
        assert!(read_answer(200, "not json").is_err());
        assert!(read_answer(200, "{\"profile\":[]}").is_err());
        assert!(read_answer(200, "{\"profile\":{}}").is_ok());
    }

    #[test]
    fn the_pcs_own_refusal_sentence_is_passed_on_unchanged() {
        let e = write_answer(400, "{\"ok\":false,\"error\":\"Units are lb or kg.\"}").unwrap_err();
        assert_eq!(e, "Units are lb or kg.");
        assert_eq!(write_answer(404, "<html>").unwrap_err(), WORKOUT_TOO_OLD);
    }

    #[test]
    fn only_known_fields_are_sent() {
        let b = save_body(&serde_json::json!({"units": "kg", "clear": true, "x": 1})).unwrap();
        assert_eq!(b, serde_json::json!({"units": "kg"}));
        assert!(save_body(&serde_json::json!({"clear": true})).is_none());
        assert!(save_body(&serde_json::json!("words")).is_none());
    }

    #[test]
    fn hiding_blanks_the_words_and_keeps_the_settings() {
        let a = redact_profile(serde_json::json!({
            "profile": {"words": "bag rounds", "avoid": "jumping", "units": "kg", "rest_seconds": 90}
        }));
        assert_eq!(a["profile"]["words"], serde_json::json!(""));
        assert_eq!(a["profile"]["avoid"], serde_json::json!(""));
        assert_eq!(a["profile"]["units"], serde_json::json!("kg"));
        assert_eq!(a["hidden"], serde_json::json!(true));
    }

    #[test]
    fn a_log_read_needs_an_entries_list() {
        assert!(log_answer(200, "{\"entries\":[]}").is_ok());
        assert!(log_answer(200, "{\"entries\":{}}").is_err());
        let a = log_answer(404, "").unwrap();
        assert_eq!(a["available"], serde_json::json!(false));
    }

    #[test]
    fn hiding_blanks_every_note_and_keeps_the_numbers() {
        let a = redact_log(serde_json::json!({
            "entries": [{"exercise": "bag", "rounds": 5, "note": "left hook felt off"}]
        }));
        assert_eq!(a["entries"][0]["note"], serde_json::json!(""));
        assert_eq!(a["entries"][0]["rounds"], serde_json::json!(5));
        assert_eq!(a["hidden"], serde_json::json!(true));
    }

    #[test]
    fn an_entry_carries_only_known_fields() {
        let b = entry_body(&serde_json::json!({
            "exercise": "row", "sets": 3, "source": "chat", "delete": 4, "weight": null
        }))
        .unwrap();
        assert_eq!(b, serde_json::json!({"exercise": "row", "sets": 3}));
        assert!(entry_body(&serde_json::json!({"delete": 4})).is_none());
    }

    #[test]
    fn a_progress_read_needs_an_exercises_list() {
        assert!(progress_answer(200, "{\"exercises\":[]}").is_ok());
        assert!(progress_answer(200, "{\"entries\":[]}").is_err());
        let a = progress_answer(501, "").unwrap();
        assert_eq!(a["available"], serde_json::json!(false));
    }

    #[test]
    fn an_ideas_read_needs_an_ideas_list() {
        assert!(ideas_answer(200, "{\"ideas\":[]}").is_ok());
        assert!(ideas_answer(200, "{\"exercises\":[]}").is_err());
        let a = ideas_answer(404, "").unwrap();
        assert_eq!(a["available"], serde_json::json!(false));
    }
}
