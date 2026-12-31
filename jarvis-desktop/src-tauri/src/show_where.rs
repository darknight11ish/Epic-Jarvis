//! "Show me where to click" (2026-12-13; backend jarvis_show_where.py;
//! JARVIS-API.md "Show me where to click").
//!
//! Two halves:
//!
//! * **The outline.** "Show me where to click to save" in chat or Atlas Live
//!   makes the PC find that control in the program the owner was just using and
//!   send ONE `show_where` event: `{"state": "show", "x", "y", "w", "h",
//!   "seconds"}` - four screen pixels and a count, never a word from the screen
//!   (stream.rs hands it here). This file draws a coloured frame there in a
//!   window that clicks go straight THROUGH (`set_ignore_cursor_events`), that
//!   never takes the keyboard, that screen captures do not see, and that goes
//!   away by itself after `seconds` (or at once on `{"state": "clear"}`). It
//!   presses nothing: the owner presses the button himself.
//! * **The switch**, Settings window only (permissions/surfaces.toml):
//!   [`get_show_where`] reads `GET /api/show-where`, [`set_show_where`] sends
//!   `POST /api/show-where {"enabled": bool}`. Neither is held on a stale link
//!   and neither raises a card: OFF only stops a read the owner asks for
//!   himself, and nothing is ever clicked either way.

use std::sync::atomic::{AtomicU64, Ordering};
use std::time::Duration;

use tauri::{AppHandle, Manager, PhysicalPosition, PhysicalSize};

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const SHOW_WHERE_PATH: &str = "/api/show-where";
pub const OUTLINE_LABEL: &str = "show-where";

/// What a backend without `jarvis_show_where.py` is told. The page holds the
/// same words (`show-where-settings.js`, `MISSING`).
pub(crate) const SHOW_WHERE_MISSING: &str =
    "Your PC's Atlas cannot show where to click yet - run apply-patches.ps1 on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const READ_TIMEOUT: Duration = Duration::from_secs(15);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

/// The longest an outline stays, whatever the PC asks.
const MAX_SECONDS: u64 = 30;
/// The largest outline drawn, in pixels either way (several 4K screens).
const MAX_SIDE: i64 = 16_000;

/// The read of the marks and notes, and the window they are drawn in.
pub(crate) const SCREEN_NOTES_PATH: &str = "/api/screen-notes";
pub const NOTES_LABEL: &str = "screen-notes";
/// Room kept round the marks for their notes, in screen pixels.
const NOTE_ROOM: i64 = 320;
/// Which marks are up, so an older one's timer never closes newer ones.
static NOTED: AtomicU64 = AtomicU64::new(0);

/// Which outline is up, so an older one's timer never hides a newer one.
static SHOWN: AtomicU64 = AtomicU64::new(0);

/// Where to draw, in the screen's own pixels, and for how long.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) struct Outline {
    pub x: i32,
    pub y: i32,
    pub w: u32,
    pub h: u32,
    pub seconds: u64,
}

/// What one `show_where` event asks for.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum Ask {
    Show(Outline),
    Clear,
}

/// The event's reading: `Show` only for four whole numbers of a sane size and
/// a count of seconds (cut to [`MAX_SECONDS`]); `Clear` for `"clear"`; None for
/// anything else, which draws nothing.
pub(crate) fn ask_of(data: &serde_json::Value) -> Option<Ask> {
    match data.get("state").and_then(|s| s.as_str()) {
        Some("clear") => Some(Ask::Clear),
        Some("show") => {
            let n = |k: &str| data.get(k).and_then(|v| v.as_i64());
            let (x, y, w, h) = (n("x")?, n("y")?, n("w")?, n("h")?);
            if !(4..=MAX_SIDE).contains(&w) || !(4..=MAX_SIDE).contains(&h) {
                return None;
            }
            if x.abs() > MAX_SIDE * 4 || y.abs() > MAX_SIDE * 4 {
                return None;
            }
            let seconds = n("seconds").unwrap_or(8).clamp(1, MAX_SECONDS as i64) as u64;
            Some(Ask::Show(Outline {
                x: x as i32,
                y: y as i32,
                w: w as u32,
                h: h as u32,
                seconds,
            }))
        }
        _ => None,
    }
}

/// stream.rs's door: one `show_where` event. Never blocks the stream.
pub fn on_event(app: &AppHandle, data: &serde_json::Value) {
    match ask_of(data) {
        Some(Ask::Show(outline)) => {
            let app = app.clone();
            let mine = SHOWN.fetch_add(1, Ordering::SeqCst) + 1;
            tauri::async_runtime::spawn(async move {
                if let Err(why) = show(&app, outline) {
                    eprintln!("[show-where] {why}");
                    return;
                }
                tokio::time::sleep(Duration::from_secs(outline.seconds)).await;
                if SHOWN.load(Ordering::SeqCst) == mine {
                    hide(&app);
                }
            });
        }
        Some(Ask::Clear) => {
            SHOWN.fetch_add(1, Ordering::SeqCst);
            hide(app);
        }
        None => {}
    }
}

fn hide(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(OUTLINE_LABEL) {
        let _ = window.hide();
    }
}

/// Opens (once) and places the frame. Clicks go through it to the program
/// underneath, it never takes the keyboard, and captures do not see it.
fn show(app: &AppHandle, at: Outline) -> Result<(), String> {
    let Some(_opening) = crate::windows::claim_open(OUTLINE_LABEL) else {
        return Ok(());
    };
    let window = match app.get_webview_window(OUTLINE_LABEL) {
        Some(window) => window,
        None => tauri::WebviewWindowBuilder::new(
            app,
            OUTLINE_LABEL,
            tauri::WebviewUrl::App("show-where.html".into()),
        )
        .title("Atlas outline")
        .resizable(false)
        .maximizable(false)
        .minimizable(false)
        .decorations(false)
        .transparent(true)
        .always_on_top(true)
        .skip_taskbar(true)
        .shadow(false)
        .content_protected(true)
        .focused(false)
        .visible(false)
        .build()
        .map_err(|e| format!("unable to open the outline: {e}"))?,
    };
    let _ = window.set_ignore_cursor_events(true);
    window
        .set_size(PhysicalSize::new(at.w, at.h))
        .map_err(|e| e.to_string())?;
    window
        .set_position(PhysicalPosition::new(at.x, at.y))
        .map_err(|e| e.to_string())?;
    window.show().map_err(|e| e.to_string())?;
    // Showing a window can reset it on some Windows builds; ask again.
    let _ = window.set_ignore_cursor_events(true);
    Ok(())
}

/// The window that holds every mark and its note, and the marks moved into its
/// own coordinates. None for anything that is not one to four sane marks.
pub(crate) fn notes_frame(body: &serde_json::Value) -> Option<(Outline, serde_json::Value)> {
    let marks = body.get("marks")?.as_array()?;
    if marks.is_empty() || marks.len() > 4 {
        return None;
    }
    let mut boxes = Vec::new();
    for m in marks {
        let n = |k: &str| m.get(k).and_then(|v| v.as_i64());
        let (x, y, w, h) = (n("x")?, n("y")?, n("w")?, n("h")?);
        if !(4..=MAX_SIDE).contains(&w) || !(4..=MAX_SIDE).contains(&h) {
            return None;
        }
        if x.abs() > MAX_SIDE * 4 || y.abs() > MAX_SIDE * 4 {
            return None;
        }
        boxes.push((x, y, w, h));
    }
    let left = boxes.iter().map(|b| b.0).min()? - NOTE_ROOM;
    let top = boxes.iter().map(|b| b.1).min()? - NOTE_ROOM;
    let right = boxes.iter().map(|b| b.0 + b.2).max()? + NOTE_ROOM;
    let bottom = boxes.iter().map(|b| b.1 + b.3).max()? + NOTE_ROOM;
    if right - left > MAX_SIDE || bottom - top > MAX_SIDE {
        return None;
    }
    let moved: Vec<serde_json::Value> = marks
        .iter()
        .zip(&boxes)
        .map(|(m, b)| {
            serde_json::json!({
                "n": m.get("n").and_then(|v| v.as_i64()).unwrap_or(0),
                "x": b.0 - left, "y": b.1 - top, "w": b.2, "h": b.3,
                "shape": m.get("shape").and_then(|v| v.as_str()).unwrap_or("box"),
                "note": m.get("note").and_then(|v| v.as_str()).unwrap_or(""),
            })
        })
        .collect();
    let seconds = body
        .get("seconds")
        .and_then(|v| v.as_i64())
        .unwrap_or(20)
        .clamp(1, MAX_SECONDS as i64) as u64;
    Some((
        Outline {
            x: left as i32,
            y: top as i32,
            w: (right - left) as u32,
            h: (bottom - top) as u32,
            seconds,
        },
        serde_json::json!({ "marks": moved }),
    ))
}

fn close_notes(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(NOTES_LABEL) {
        let _ = window.destroy();
    }
}

/// The `screen_notes` event (stream.rs): `show` reads the marks from the PC and
/// draws them, `clear` closes them. The event itself carries no words.
pub fn on_notes_event(app: &AppHandle, data: &serde_json::Value) {
    let mine = NOTED.fetch_add(1, Ordering::SeqCst) + 1;
    close_notes(app);
    if data.get("state").and_then(|s| s.as_str()) != Some("show") {
        return;
    }
    let app = app.clone();
    tauri::async_runtime::spawn(async move {
        let Some((at, marks)) = read_notes(&app).await.as_ref().and_then(notes_frame) else {
            return;
        };
        if NOTED.load(Ordering::SeqCst) != mine {
            return;
        }
        if let Err(e) = show_notes(&app, at, &marks) {
            eprintln!("atlas: could not draw the screen notes: {e}");
            return;
        }
        tokio::time::sleep(Duration::from_secs(at.seconds)).await;
        if NOTED.load(Ordering::SeqCst) == mine {
            close_notes(&app);
        }
    });
}

async fn read_notes(app: &AppHandle) -> Option<serde_json::Value> {
    let base = jarvis_base(app);
    let response = jarvis_client(Some(READ_TIMEOUT))
        .ok()?
        .get(format!("{base}{SCREEN_NOTES_PATH}"))
        .headers(jarvis_headers(app).ok()?)
        .send()
        .await
        .ok()?;
    if !response.status().is_success() {
        return None;
    }
    response.json().await.ok()
}

fn show_notes(app: &AppHandle, at: Outline, marks: &serde_json::Value) -> Result<(), String> {
    // A new window each time: the page draws once, from what it is given here.
    let window = tauri::WebviewWindowBuilder::new(
        app,
        NOTES_LABEL,
        tauri::WebviewUrl::App("screen-notes.html".into()),
    )
    .initialization_script(format!("window.__ATLAS_NOTES__ = {marks};"))
    .title("Atlas notes")
    .resizable(false)
    .maximizable(false)
    .minimizable(false)
    .decorations(false)
    .transparent(true)
    .always_on_top(true)
    .skip_taskbar(true)
    .shadow(false)
    .content_protected(true)
    .focused(false)
    .visible(false)
    .build()
    .map_err(|e| format!("unable to open the notes: {e}"))?;
    let _ = window.set_ignore_cursor_events(true);
    window
        .set_position(PhysicalPosition::new(at.x, at.y))
        .map_err(|e| e.to_string())?;
    window
        .set_size(PhysicalSize::new(at.w, at.h))
        .map_err(|e| e.to_string())?;
    window.show().map_err(|e| e.to_string())?;
    let _ = window.set_ignore_cursor_events(true);
    Ok(())
}

fn readable(v: &serde_json::Value) -> bool {
    v.get("enabled").is_some_and(|e| e.is_boolean())
}

/// [`get_show_where`]'s reading: the PC's own body once it carries `enabled`;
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
        return Ok(serde_json::json!({ "available": false, "why": SHOW_WHERE_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// The switch's answer: the same body as the read with `said`,
/// [`SHOW_WHERE_MISSING`] from an older PC, the PC's own sentence otherwise.
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(readable)
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Err(SHOW_WHERE_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// The body of one change: exactly one of the card's two switches.
pub(crate) fn change_body(
    enabled: Option<bool>,
    point: Option<bool>,
    targets: Option<bool>,
) -> Result<serde_json::Value, String> {
    match (enabled, point, targets) {
        (Some(on), None, None) => Ok(serde_json::json!({ "enabled": on })),
        (None, Some(on), None) => Ok(serde_json::json!({ "point": on })),
        (None, None, Some(on)) => Ok(serde_json::json!({ "targets": on })),
        _ => Err("Say which one switch to change.".to_string()),
    }
}

/// One change from the page, as ONE nested object (prompt_coach.rs's lesson).
#[derive(serde::Deserialize, Default, Debug)]
#[serde(default)]
pub struct ShowWhereChange {
    pub enabled: Option<bool>,
    pub point: Option<bool>,
    pub targets: Option<bool>,
}

/// The switch: `GET /api/show-where`.
#[tauri::command]
pub async fn get_show_where(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{SHOW_WHERE_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_answer(status, &body)
}

/// The switch: `POST /api/show-where`, sent by the page as
/// `{change: {enabled}}`. At once, no card.
#[tauri::command]
pub async fn set_show_where(
    app: AppHandle,
    change: ShowWhereChange,
) -> Result<serde_json::Value, String> {
    let body = change_body(change.enabled, change.point, change.targets)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{SHOW_WHERE_PATH}"))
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
        ask_of, change_answer, change_body, notes_frame, view_answer, Ask, Outline,
        SHOW_WHERE_MISSING, SHOW_WHERE_PATH,
    };

    #[test]
    fn notes_are_framed_round_the_marks() {
        let body = serde_json::json!({"seconds": 600, "marks": [
            {"n": 1, "x": 500, "y": 400, "w": 60, "h": 30, "shape": "circle", "note": "first"},
            {"n": 2, "x": 700, "y": 500, "w": 40, "h": 20}]});
        let (at, moved) = notes_frame(&body).unwrap();
        assert_eq!(
            (at.x, at.y, at.w, at.h, at.seconds),
            (180, 80, 880, 760, 30)
        );
        assert_eq!(moved["marks"][0]["x"], 320);
        assert_eq!(moved["marks"][1]["shape"], "box");
        assert!(notes_frame(&serde_json::json!({"marks": []})).is_none());
        assert!(
            notes_frame(&serde_json::json!({"marks": [{"x": 1, "y": 1, "w": 1, "h": 9}]}))
                .is_none()
        );
    }

    #[test]
    fn an_event_is_four_numbers_or_a_clear() {
        let show = serde_json::json!({"state": "show", "x": 96, "y": 46, "w": 68, "h": 38,
                                      "seconds": 8});
        assert_eq!(
            ask_of(&show),
            Some(Ask::Show(Outline {
                x: 96,
                y: 46,
                w: 68,
                h: 38,
                seconds: 8
            }))
        );
        assert_eq!(
            ask_of(&serde_json::json!({"state": "clear"})),
            Some(Ask::Clear)
        );
        // A word where a number belongs, a missing side, a silly size: nothing drawn.
        assert_eq!(
            ask_of(&serde_json::json!({"state": "show", "x": "a", "y": 1, "w": 9, "h": 9})),
            None
        );
        assert_eq!(
            ask_of(&serde_json::json!({"state": "show", "x": 1, "y": 1, "w": 9})),
            None
        );
        assert_eq!(
            ask_of(&serde_json::json!({"state": "show", "x": 1, "y": 1, "w": 1, "h": 9})),
            None
        );
        assert_eq!(
            ask_of(&serde_json::json!({"state": "show", "x": 1, "y": 1, "w": 99999, "h": 9})),
            None
        );
        assert_eq!(ask_of(&serde_json::json!({"state": "other"})), None);
        // The time is cut to thirty seconds, and a missing one is eight.
        let long = serde_json::json!({"state": "show", "x": -5, "y": 0, "w": 10, "h": 10,
                                      "seconds": 600});
        assert!(matches!(ask_of(&long), Some(Ask::Show(o)) if o.seconds == 30 && o.x == -5));
        let none = serde_json::json!({"state": "show", "x": 0, "y": 0, "w": 10, "h": 10});
        assert!(matches!(ask_of(&none), Some(Ask::Show(o)) if o.seconds == 8));
    }

    #[test]
    fn the_switch_is_read_and_changed() {
        const VIEW: &str = r#"{"ok": true, "enabled": true, "seconds": 8}"#;
        assert_eq!(SHOW_WHERE_PATH, "/api/show-where");
        assert_eq!(view_answer(200, VIEW).unwrap()["enabled"], true);
        assert!(view_answer(200, r#"{"ok": true}"#).is_err());
        let old = view_answer(404, "").unwrap();
        assert_eq!(old["available"], false);
        assert_eq!(old["why"], SHOW_WHERE_MISSING);
        assert_eq!(
            change_body(Some(false), None, None).unwrap(),
            serde_json::json!({"enabled": false})
        );
        assert!(change_body(None, None, None).is_err());
        assert_eq!(
            change_body(None, Some(true), None).unwrap(),
            serde_json::json!({"point": true})
        );
        assert_eq!(change_answer(200, VIEW).unwrap()["enabled"], true);
        assert_eq!(change_answer(404, "").unwrap_err(), SHOW_WHERE_MISSING);
    }
}
