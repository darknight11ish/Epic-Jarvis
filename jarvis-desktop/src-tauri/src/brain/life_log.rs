//! Habits and Mood on the Brain's Work page (2026-12-10; JARVIS-API.md
//! section 180; backend `jarvis_habits.py` and `jarvis_mood.py`).
//!
//! Both already answer in chat, with no model. This file is the screen's half:
//! it forwards the owner's own taps to the same two stores, so a tick or a mood
//! number made here and one made in chat land on the SAME rows.
//!
//! * [`brain_habits`] - `GET /api/habits`: every habit, each with its recent
//!   ticks, plus the PC's own limits and sentences. A read.
//! * [`widget_habits`] and [`widget_habit_done`] - the same read and the same tick, for the
//!   always-on widget's one-tap Done row (Streak step 2). Granted to the widget window only
//!   through the `widget-habits` set.
//! * [`brain_habit_days`] - `GET /api/habits/<id>?days=365`: one habit with a
//!   year of ticks, for its year grid and month calendar. A read.
//! * [`brain_habits_create`] - `POST /api/habits {"text"}`: a new habit.
//! * [`brain_habits_tick`] - `POST /api/habits/<id>/tick`: today's tick. The
//!   PC picks the day, so this window's clock never decides one.
//! * [`brain_habits_untick`] - `POST /api/habits/<id>/untick`: takes it back.
//! * [`brain_habits_stop`] - `POST /api/habits/<id>/stop`: stop tracking, every
//!   tick stays.
//! * [`brain_mood`] - `GET /api/mood`: the last 30 days, newest first, rows only.
//! * [`brain_mood_set`] - `POST /api/mood {"value", "words"?}`: today's number.
//! * [`brain_mood_clear`] - `POST /api/mood {"clear": true}`: removes today's.
//! * [`brain_trackers`] - `GET /api/trackers` (2026-12-15, backend
//!   `jarvis_trackers.py`): every tracker, its newest entries and this month's
//!   plain total. A read.
//! * [`brain_trackers_act`] - `POST /api/trackers`: ONE change - start, log,
//!   remove one entry, rename, or delete a whole tracker (the page asks "are
//!   you sure?" first). Built only by [`tracker_body`].
//!
//! No card is raised by any of it and none is needed: ticking a habit and
//! logging a mood are personal logging, like ticking a to-do, and neither store
//! is ever learned from (`backend/test_learning_exclusion.py`). Every write is
//! held on a stale link. There is no score, streak or percentage anywhere here:
//! the window draws the rows the PC sends and nothing computed from them.
//!
//! The habit's words, a tick's words and a mood's words are the owner's own, so
//! they come back blanked while "Hide memory lists and chat history" or App lock
//! hides private lists (the same rule `goals.rs` follows). The numbers, days and
//! ticks stay, so the page can still be used blind.

use tauri::AppHandle;

use super::{require_link_live, READ_TIMEOUT, WRITE_TIMEOUT};
use crate::commands;

/// A PC whose backend has no habit check-ins (or no mood log) yet.
pub(crate) const HABITS_MISSING: &str =
    "Your PC's Atlas does not have habit check-ins yet - update the backend on the PC.";
pub(crate) const MOOD_MISSING: &str =
    "Your PC's Atlas does not have the mood log yet - update the backend on the PC.";

/// How many days back a habit's year grid and month calendar read.
pub(crate) const HABIT_CALENDAR_DAYS: u32 = 365;

const HABITS_TOO_OLD: &str = "Not changed: your PC's Atlas does not have habit check-ins yet.";
const MOOD_TOO_OLD: &str = "Not changed: your PC's Atlas does not have the mood log yet.";

/// A habit that is not on the list any more.
pub(crate) const NO_SUCH_HABIT: &str = "That is not on the list any more.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. \
     Update the backend on the PC.";

/// A habit id as the PC makes them: "h" and ten lowercase hex digits
/// (`jarvis_habits._new_id`). "week" is a reserved word under the same path and
/// can never pass this.
pub(crate) fn valid_habit_id(id: &str) -> bool {
    id.len() == 11
        && id.starts_with('h')
        && id[1..]
            .chars()
            .all(|c| c.is_ascii_hexdigit() && !c.is_ascii_uppercase())
}

/// The mood scale the PC enforces (`jarvis_mood.MIN_VALUE` / `MAX_VALUE`).
pub(crate) fn valid_mood(value: i64) -> bool {
    (1..=5).contains(&value)
}

fn parsed(body: &str) -> Option<serde_json::Value> {
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object())
}

/// A body the backend itself classified as a refusal - `{"ok": false,
/// "error": "..."}` - passed on in its own words. `None` for a shape this
/// route never sends, which is how an old backend's 404 (no such route at all)
/// is told apart from "no such habit".
fn backend_error(body: &str) -> Option<String> {
    let v = parsed(body)?;
    if v.get("ok").and_then(|o| o.as_bool()) != Some(false) {
        return None;
    }
    v.get("error")
        .and_then(|e| e.as_str())
        .map(str::to_string)
        .filter(|s| !s.is_empty())
}

/// A read's answer: the object, `{"available": false}` for a PC without the
/// feature, or an error.
pub(crate) fn read_answer(
    status: u16,
    body: &str,
    key: &str,
    missing: &str,
) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get(key).is_some_and(|x| x.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 || status == 501 {
        return Ok(serde_json::json!({ "available": false, "why": missing }));
    }
    Err(commands::backend_refusal(status, body))
}

/// A write's answer: the object on success, the PC's own sentence on a refusal.
pub(crate) fn write_answer(
    status: u16,
    body: &str,
    too_old: &str,
) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body).ok_or_else(|| UNREADABLE.to_string());
    }
    if let Some(msg) = backend_error(body) {
        return Err(msg);
    }
    if status == 404 || status == 501 {
        return Err(too_old.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

/// The habit list with every habit's own words, and every tick's, taken out.
/// Ids, days and tick rows stay so the page still works blind.
pub(crate) fn redact_habits(mut list: serde_json::Value) -> serde_json::Value {
    if let Some(obj) = list.as_object_mut() {
        if let Some(serde_json::Value::Array(habits)) = obj.get_mut("habits") {
            for h in habits.iter_mut() {
                if let Some(o) = h.as_object_mut() {
                    o.insert("text".into(), serde_json::json!(""));
                    if let Some(serde_json::Value::Array(ticks)) = o.get_mut("history") {
                        for t in ticks.iter_mut() {
                            if let Some(t) = t.as_object_mut() {
                                t.insert("words".into(), serde_json::json!(""));
                            }
                        }
                    }
                }
            }
        }
        obj.insert("hidden".into(), serde_json::json!(true));
    }
    list
}

/// One habit's answer with its words and every tick's words taken out.
pub(crate) fn redact_habit(mut one: serde_json::Value) -> serde_json::Value {
    if let Some(obj) = one.as_object_mut() {
        if let Some(serde_json::Value::Object(h)) = obj.get_mut("habit") {
            h.insert("text".into(), serde_json::json!(""));
            if let Some(serde_json::Value::Array(ticks)) = h.get_mut("history") {
                for t in ticks.iter_mut() {
                    if let Some(t) = t.as_object_mut() {
                        t.insert("words".into(), serde_json::json!(""));
                    }
                }
            }
        }
        obj.insert("hidden".into(), serde_json::json!(true));
    }
    one
}

/// The mood history with every entry's own words taken out. Numbers and days
/// stay.
pub(crate) fn redact_mood(mut list: serde_json::Value) -> serde_json::Value {
    if let Some(obj) = list.as_object_mut() {
        if let Some(serde_json::Value::Array(rows)) = obj.get_mut("history") {
            for r in rows.iter_mut() {
                if let Some(r) = r.as_object_mut() {
                    r.insert("words".into(), serde_json::json!(""));
                }
            }
        }
        if let Some(serde_json::Value::Object(latest)) = obj.get_mut("latest") {
            latest.insert("words".into(), serde_json::json!(""));
        }
        obj.insert("hidden".into(), serde_json::json!(true));
    }
    list
}

async fn get(
    app: &AppHandle,
    path: &str,
    key: &str,
    missing: &str,
) -> Result<serde_json::Value, String> {
    let base = commands::jarvis_base(app);
    let response = commands::jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{path}"))
        .headers(commands::jarvis_headers(app)?)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    read_answer(status, &body, key, missing)
}

async fn post(
    app: &AppHandle,
    path: &str,
    body: serde_json::Value,
    too_old: &str,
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
    write_answer(status, &text, too_old)
}

/// The habit list, plus the PC's own limits and sentences. A read.
#[tauri::command]
pub async fn brain_habits(app: AppHandle) -> Result<serde_json::Value, String> {
    let answer = get(&app, "/api/habits", "habits", HABITS_MISSING).await?;
    Ok(
        if crate::lock::private_hidden(&app) && answer.get("available") != Some(&false.into()) {
            redact_habits(answer)
        } else {
            answer
        },
    )
}

/// The habit list for the always-on widget: the same answer and the same redaction as
/// [`brain_habits`] (2026-12-11, Streak step 2). A read.
#[tauri::command]
pub async fn widget_habits(app: AppHandle) -> Result<serde_json::Value, String> {
    brain_habits(app).await
}

/// One tap on the widget's Done button: today's tick for one habit - the same call, the same
/// checks and the same hold on a stale link as [`brain_habits_tick`]. No card.
#[tauri::command]
pub async fn widget_habit_done(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    brain_habits_tick(app, id).await
}

/// One habit with a year of ticks (`GET /api/habits/<id>?days=365`), for its
/// year grid and month calendar. A read: never held. The habit's words come
/// back blanked while private lists are hidden, like the list's.
#[tauri::command]
pub async fn brain_habit_days(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    if !valid_habit_id(&id) {
        return Err(NO_SUCH_HABIT.to_string());
    }
    let answer = get(
        &app,
        &format!("/api/habits/{id}?days={HABIT_CALENDAR_DAYS}"),
        "habit",
        HABITS_MISSING,
    )
    .await?;
    Ok(
        if crate::lock::private_hidden(&app) && answer.get("available") != Some(&false.into()) {
            redact_habit(answer)
        } else {
            answer
        },
    )
}

/// A new habit, in the owner's own words. No card. Held on a stale link.
#[tauri::command]
pub async fn brain_habits_create(
    app: AppHandle,
    text: String,
) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    post(
        &app,
        "/api/habits",
        serde_json::json!({ "text": text }),
        HABITS_TOO_OLD,
    )
    .await
}

/// Today's tick for one habit. The PC chooses the day. No card. Held on a
/// stale link.
#[tauri::command]
pub async fn brain_habits_tick(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    if !valid_habit_id(&id) {
        return Err(NO_SUCH_HABIT.to_string());
    }
    post(
        &app,
        &format!("/api/habits/{id}/tick"),
        serde_json::json!({ "source": "app" }),
        HABITS_TOO_OLD,
    )
    .await
}

/// Takes back today's tick (a mistaken tap). No card. Held on a stale link.
#[tauri::command]
pub async fn brain_habits_untick(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    if !valid_habit_id(&id) {
        return Err(NO_SUCH_HABIT.to_string());
    }
    post(
        &app,
        &format!("/api/habits/{id}/untick"),
        serde_json::json!({}),
        HABITS_TOO_OLD,
    )
    .await
}

/// Stops tracking a habit; every tick stays. No card, immediate. Held on a
/// stale link.
#[tauri::command]
pub async fn brain_habits_stop(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    if !valid_habit_id(&id) {
        return Err(NO_SUCH_HABIT.to_string());
    }
    post(
        &app,
        &format!("/api/habits/{id}/stop"),
        serde_json::json!({}),
        HABITS_TOO_OLD,
    )
    .await
}

/// The mood history (last 30 days, newest first), the latest entry and the
/// PC's own limits. A read.
#[tauri::command]
pub async fn brain_mood(app: AppHandle) -> Result<serde_json::Value, String> {
    let answer = get(&app, "/api/mood", "history", MOOD_MISSING).await?;
    Ok(
        if crate::lock::private_hidden(&app) && answer.get("available") != Some(&false.into()) {
            redact_mood(answer)
        } else {
            answer
        },
    )
}

/// Today's mood, a whole number from 1 to 5, with optional words. A second
/// entry the same day replaces the first. No card. Held on a stale link.
#[tauri::command]
pub async fn brain_mood_set(
    app: AppHandle,
    value: i64,
    words: Option<String>,
) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    if !valid_mood(value) {
        return Err("A mood entry is a whole number from 1 to 5.".to_string());
    }
    let mut body = serde_json::json!({ "value": value });
    if let Some(w) = words.filter(|w| !w.trim().is_empty()) {
        body["words"] = serde_json::json!(w);
    }
    post(&app, "/api/mood", body, MOOD_TOO_OLD).await
}

/// Removes today's entry. No card, immediate. Held on a stale link.
#[tauri::command]
pub async fn brain_mood_clear(app: AppHandle) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    post(
        &app,
        "/api/mood",
        serde_json::json!({ "clear": true }),
        MOOD_TOO_OLD,
    )
    .await
}

/// A PC whose backend has no trackers screen yet (chat may still have them).
pub(crate) const TRACKERS_MISSING: &str =
    "Your PC's Atlas does not show trackers here yet - update the backend on the PC. \
     You can still use them in chat.";
const TRACKERS_TOO_OLD: &str = "Not changed: your PC's Atlas does not show trackers here yet.";

/// The longest tracker name and entry note the PC keeps
/// (`jarvis_trackers.MAX_NAME` / `MAX_NOTE`).
pub(crate) const MAX_TRACKER_NAME: usize = 30;
pub(crate) const MAX_TRACKER_NOTE: usize = 300;

/// ONE tracker change as the page sends it. `deny_unknown_fields`, so the page
/// cannot add a field the PC never takes.
#[derive(Debug, Default, serde::Deserialize)]
#[serde(deny_unknown_fields)]
pub struct TrackerAct {
    pub r#do: String,
    pub name: Option<String>,
    pub value: Option<f64>,
    pub unit: Option<String>,
    pub note: Option<String>,
    pub id: Option<i64>,
    pub to: Option<String>,
}

fn tracker_name(raw: Option<&str>) -> Result<String, String> {
    let t = raw
        .unwrap_or("")
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ");
    if t.is_empty() {
        return Err("Give the tracker a short name, like gas or sleep.".to_string());
    }
    if t.chars().count() > MAX_TRACKER_NAME {
        return Err(format!(
            "A tracker name is at most {MAX_TRACKER_NAME} characters."
        ));
    }
    Ok(t)
}

/// The body of ONE tracker change, or the sentence that says why not. The PC
/// checks everything again; this only keeps a malformed change from leaving.
pub(crate) fn tracker_body(change: &TrackerAct) -> Result<serde_json::Value, String> {
    match change.r#do.as_str() {
        "create" => {
            let mut body = serde_json::json!({
                "do": "create", "name": tracker_name(change.name.as_deref())?
            });
            if let Some(u) = change
                .unit
                .as_deref()
                .map(str::trim)
                .filter(|u| !u.is_empty())
            {
                body["unit"] = serde_json::json!(u);
            }
            Ok(body)
        }
        "log" => {
            let value = change
                .value
                .filter(|v| v.is_finite())
                .ok_or_else(|| "Type the number to log.".to_string())?;
            let mut body = serde_json::json!({
                "do": "log", "name": tracker_name(change.name.as_deref())?, "value": value
            });
            if let Some(n) = change
                .note
                .as_deref()
                .map(str::trim)
                .filter(|n| !n.is_empty())
            {
                if n.chars().count() > MAX_TRACKER_NOTE {
                    return Err(format!(
                        "That note is longer than {MAX_TRACKER_NOTE} characters - say it more briefly."
                    ));
                }
                body["note"] = serde_json::json!(n);
            }
            Ok(body)
        }
        "remove" => {
            let id = change
                .id
                .filter(|id| *id > 0)
                .ok_or_else(|| "That entry is not there any more.".to_string())?;
            Ok(serde_json::json!({ "do": "remove", "id": id }))
        }
        "rename" => Ok(serde_json::json!({
            "do": "rename",
            "name": tracker_name(change.name.as_deref())?,
            "to": tracker_name(change.to.as_deref())?,
        })),
        "delete" => Ok(serde_json::json!({
            "do": "delete", "name": tracker_name(change.name.as_deref())?
        })),
        _ => Err("That is not something a tracker can do.".to_string()),
    }
}

/// The trackers with every entry's note taken out. Names, numbers and days
/// stay, so the card can still be used while private lists are hidden.
pub(crate) fn redact_trackers(mut answer: serde_json::Value) -> serde_json::Value {
    if let Some(obj) = answer.as_object_mut() {
        if let Some(serde_json::Value::Array(list)) = obj.get_mut("trackers") {
            for t in list.iter_mut() {
                if let Some(serde_json::Value::Array(rows)) = t.get_mut("recent") {
                    for r in rows.iter_mut() {
                        if let Some(r) = r.as_object_mut() {
                            r.insert("note".into(), serde_json::json!(""));
                        }
                    }
                }
            }
        }
        obj.insert("hidden".into(), serde_json::json!(true));
    }
    answer
}

/// Every tracker, its newest entries and this month's plain total. A read.
#[tauri::command]
pub async fn brain_trackers(app: AppHandle) -> Result<serde_json::Value, String> {
    let answer = get(&app, "/api/trackers", "trackers", TRACKERS_MISSING).await?;
    Ok(
        if crate::lock::private_hidden(&app) && answer.get("available") != Some(&false.into()) {
            redact_trackers(answer)
        } else {
            answer
        },
    )
}

/// ONE tracker change. No card - it is the owner's own log - but held on a
/// stale link. Deleting a whole tracker is asked about on the page first.
#[tauri::command]
pub async fn brain_trackers_act(
    app: AppHandle,
    change: TrackerAct,
) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    let body = tracker_body(&change)?;
    post(&app, "/api/trackers", body, TRACKERS_TOO_OLD).await
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn habit_ids_are_h_and_ten_lowercase_hex() {
        assert!(valid_habit_id("h0123456789"));
        assert!(valid_habit_id("habcdef0123"));
        assert!(!valid_habit_id("week"));
        assert!(!valid_habit_id("g0123456789"));
        assert!(!valid_habit_id("hABCDEF0123"));
        assert!(!valid_habit_id("h01234567890"));
        assert!(!valid_habit_id("../../x"));
    }

    #[test]
    fn mood_is_one_to_five() {
        assert!(valid_mood(1) && valid_mood(5));
        assert!(!valid_mood(0) && !valid_mood(6) && !valid_mood(-3));
    }

    #[test]
    fn a_missing_route_reads_as_unavailable_not_as_an_error() {
        let a = read_answer(404, "", "habits", HABITS_MISSING).unwrap();
        assert_eq!(a["available"], serde_json::json!(false));
        assert_eq!(a["why"], serde_json::json!(HABITS_MISSING));
        assert!(read_answer(200, "not json", "habits", HABITS_MISSING).is_err());
        assert!(read_answer(200, "{\"habits\":[]}", "habits", HABITS_MISSING).is_ok());
    }

    #[test]
    fn the_pcs_own_refusal_sentence_is_passed_on_unchanged() {
        let e = write_answer(
            409,
            "{\"ok\":false,\"error\":\"there are already 20 habits - stop one before adding another\"}",
            HABITS_TOO_OLD,
        )
        .unwrap_err();
        assert_eq!(
            e,
            "there are already 20 habits - stop one before adding another"
        );
        let old = write_answer(404, "<html>", HABITS_TOO_OLD).unwrap_err();
        assert_eq!(old, HABITS_TOO_OLD);
    }

    #[test]
    fn hiding_blanks_the_words_and_keeps_the_rows() {
        let h = redact_habits(serde_json::json!({
            "habits": [{"id": "h0123456789", "text": "stretch", "active": true,
                        "history": [{"day": "2026-12-09", "words": "felt good", "status": "done"}]}]
        }));
        assert_eq!(h["habits"][0]["text"], serde_json::json!(""));
        assert_eq!(h["habits"][0]["history"][0]["words"], serde_json::json!(""));
        assert_eq!(
            h["habits"][0]["history"][0]["day"],
            serde_json::json!("2026-12-09")
        );
        let m = redact_mood(serde_json::json!({
            "history": [{"day": "2026-12-09", "value": 4, "words": "tired"}],
            "latest": {"day": "2026-12-09", "value": 4, "words": "tired"}
        }));
        assert_eq!(m["history"][0]["words"], serde_json::json!(""));
        assert_eq!(m["history"][0]["value"], serde_json::json!(4));
        assert_eq!(m["latest"]["words"], serde_json::json!(""));
    }
    #[test]
    fn a_tracker_change_is_one_checked_body() {
        let act = |v: serde_json::Value| serde_json::from_value::<TrackerAct>(v).unwrap();
        assert_eq!(
            tracker_body(&act(
                serde_json::json!({"do": "log", "name": " gas ", "value": 40.0,
                "note": "  road trip "})
            ))
            .unwrap(),
            serde_json::json!({"do": "log", "name": "gas", "value": 40.0, "note": "road trip"})
        );
        assert_eq!(
            tracker_body(&act(
                serde_json::json!({"do": "create", "name": "sleep", "unit": "hours"})
            ))
            .unwrap(),
            serde_json::json!({"do": "create", "name": "sleep", "unit": "hours"})
        );
        assert_eq!(
            tracker_body(&act(serde_json::json!({"do": "remove", "id": 7}))).unwrap(),
            serde_json::json!({"do": "remove", "id": 7})
        );
        assert!(tracker_body(&act(serde_json::json!({"do": "log", "name": "gas"}))).is_err());
        assert!(tracker_body(&act(serde_json::json!({"do": "create", "name": "  "}))).is_err());
        assert!(tracker_body(&act(serde_json::json!({"do": "remove", "id": 0}))).is_err());
        assert!(tracker_body(&act(serde_json::json!({"do": "wipe_all"}))).is_err());
        assert!(
            serde_json::from_value::<TrackerAct>(serde_json::json!({"do": "log", "x": 1})).is_err()
        );
        let hidden = redact_trackers(serde_json::json!({"trackers": [
            {"key": "gas", "recent": [{"id": 1, "value": 40.0, "note": "road trip"}]}
        ]}));
        assert_eq!(hidden["trackers"][0]["recent"][0]["note"], "");
        assert_eq!(hidden["trackers"][0]["recent"][0]["value"], 40.0);
        assert_eq!(hidden["hidden"], true);
    }
}
