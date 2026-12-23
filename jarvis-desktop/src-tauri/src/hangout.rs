//! "Hang out on my screen" (the owner, 2026-12-22): the floating face stays
//! with them while nothing is running, in a corner they chose, and may take a
//! slow walk now and then.
//!
//! The switches are the PC's (`animal.extras.v`, backend
//! `jarvis_face_extras.py`); this file only acts on the copy the appearance
//! document already brings. One small loop:
//!
//! - opens the floating window while `hang` is on, and hides it again while
//!   the owner said "go away for a bit" (`away_until`), or while a full-screen
//!   app, a game or a presentation is in front;
//! - keeps it out of every screenshot, recording and screen share, so a shared
//!   screen never shows it (lock.rs `set_affinity`);
//! - puts it in its corner, and walks it along the edges or somewhere else
//!   when asked to (`hang_where`). Never during an approval, an error, a
//!   serious moment or a lost link, never under the pointer, and never when
//!   the owner keeps the face still or turned Windows' animations off;
//! - leaves it where the owner drags it.
//!
//! Closing it by hand (the tray, the hotkey, Settings) keeps it closed until
//! it is asked for again. Nothing here takes focus, clicks or keys.

use crate::windows::{self as win, FloatingState};
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};
use tauri::{AppHandle, Manager, PhysicalPosition, WebviewWindow};

/// How often it looks: quick enough to get out of a game's way.
const TICK: Duration = Duration::from_millis(700);
/// One step of a walk, and how far it goes a second (logical pixels).
const STEP: Duration = Duration::from_millis(30);
const SPEED: f64 = 70.0;
/// After the owner moves it, it stays put this long.
const LEFT_ALONE: Duration = Duration::from_secs(300);
/// The gap it keeps from the edges of the screen (logical pixels).
const MARGIN: f64 = 12.0;
/// A serious moment is over by itself after this (JARVIS-API section 38.1).
const SERIOUS_NET: u64 = 900;

static CLOSED_BY_HAND: AtomicBool = AtomicBool::new(false);
static HANGING: AtomicBool = AtomicBool::new(false);
static SERIOUS_AT: AtomicU64 = AtomicU64::new(0);

fn unix() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_secs())
        .unwrap_or(0)
}

/// The owner opened or closed the floating face themselves.
pub fn by_hand(open: bool) {
    CLOSED_BY_HAND.store(!open, Ordering::Relaxed);
}

/// True while it hangs out: `lock::sweep` then keeps it out of captures.
pub fn hidden_from_captures() -> bool {
    HANGING.load(Ordering::Relaxed)
}

/// One event from the PC: only "a serious moment started or ended" matters.
pub fn note_event(kind: &str, data: &serde_json::Value) {
    if kind == "wellbeing" {
        if let Some(serious) = data["serious"].as_bool() {
            SERIOUS_AT.store(if serious { unix() } else { 0 }, Ordering::Relaxed);
        }
    }
}

/// What the owner chose, as the appearance document carries it.
#[derive(Debug, Clone, Default, PartialEq)]
struct Wish {
    hang: bool,
    place: String,
    corner: String,
    still: bool,
}

fn wish(animal: &serde_json::Value, now: u64) -> Wish {
    let v = &animal["extras"]["v"];
    let word = |key: &str| v[key].as_str().unwrap_or("").to_string();
    let away = animal["extras"]["away_until"].as_f64().unwrap_or(0.0);
    Wish {
        hang: v["hang"].as_bool() == Some(true) && away <= now as f64,
        place: word("hang_where"),
        corner: word("hang_corner"),
        still: animal["still"].as_bool() == Some(true),
    }
}

/// Where the window's top left corner may be: `(left, top, right, bottom)`.
type Room = (f64, f64, f64, f64);

fn corner_spot(corner: &str, room: Room) -> (f64, f64) {
    let (l, t, r, b) = room;
    match corner {
        "bl" => (l, b),
        "tr" => (r, t),
        "tl" => (l, t),
        _ => (r, b),
    }
}

/// The next walk, as the points it goes through. Along the edges it keeps to
/// the sides and the bottom - the top is where windows have their buttons -
/// and turns the corners; wandering goes straight there. `dice` are 0..1.
fn walk(place: &str, here: (f64, f64), room: Room, dice: (f64, f64)) -> Vec<(f64, f64)> {
    let (l, t, r, b) = room;
    let (w, h) = ((r - l).max(0.0), (b - t).max(0.0));
    match place {
        "wander" => vec![(l + w * dice.0, t + h * (0.25 + 0.75 * dice.1))],
        "edges" => {
            // How far along "down the left, across, up the right" it is.
            let along = |x: f64, y: f64| {
                let (dl, dr, db) = (x - l, r - x, b - y);
                if dl <= dr && dl <= db {
                    y - t
                } else if dr <= db {
                    h + w + (b - y)
                } else {
                    h + (x - l)
                }
            };
            let whole = (2.0 * h + w).max(1.0);
            let from = along(here.0, here.1).clamp(0.0, whole);
            // Up to a third of the way, either way; the top third is left out.
            let to = (from + (dice.0 - 0.5) * whole * 0.66).clamp(h * 0.33, whole - h * 0.33);
            let at = |p: f64| {
                if p < h {
                    (l, t + p)
                } else if p < h + w {
                    (l + p - h, b)
                } else {
                    (r, b - (p - h - w))
                }
            };
            let mut path = vec![at(from)];
            let mut corners = [h, h + w];
            if to < from {
                corners.reverse();
            }
            path.extend(
                corners
                    .into_iter()
                    .filter(|c| (from < *c && *c < to) || (to < *c && *c < from))
                    .map(at),
            );
            path.push(at(to));
            path
        }
        _ => Vec::new(),
    }
}

/// Something is in front that must not be covered: a full-screen app, a game,
/// a presentation (Windows' own answer), or nobody is at the desk.
#[cfg(windows)]
fn busy() -> bool {
    use ::windows::Win32::UI::Shell::{
        SHQueryUserNotificationState, QUNS_BUSY, QUNS_PRESENTATION_MODE,
        QUNS_RUNNING_D3D_FULL_SCREEN,
    };
    // SAFETY: takes nothing and answers a plain number.
    match unsafe { SHQueryUserNotificationState() } {
        Ok(state) => {
            state == QUNS_BUSY
                || state == QUNS_RUNNING_D3D_FULL_SCREEN
                || state == QUNS_PRESENTATION_MODE
        }
        Err(_) => false,
    }
}

#[cfg(not(windows))]
fn busy() -> bool {
    false
}

/// Windows' "Animation effects" switch: off means no walks.
#[cfg(windows)]
fn animations_on() -> bool {
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        SystemParametersInfoW, SPI_GETCLIENTAREAANIMATION,
    };
    let mut on: i32 = 1;
    // SAFETY: writes one BOOL into `on`, which outlives the call.
    unsafe {
        SystemParametersInfoW(
            SPI_GETCLIENTAREAANIMATION,
            0,
            (&mut on as *mut i32).cast(),
            0,
        );
    }
    on != 0
}

#[cfg(not(windows))]
fn animations_on() -> bool {
    true
}

/// The screen it is on, less the taskbar, and how big a logical pixel is.
fn room(window: &WebviewWindow) -> Option<(Room, f64)> {
    let monitor = window
        .current_monitor()
        .ok()
        .flatten()
        .or_else(|| window.primary_monitor().ok().flatten())?;
    let area = monitor.work_area();
    let size = window.outer_size().ok()?;
    let gap = MARGIN * monitor.scale_factor();
    let (l, t) = (area.position.x as f64 + gap, area.position.y as f64 + gap);
    let r = (area.position.x as f64 + area.size.width as f64 - size.width as f64 - gap).max(l);
    let b = (area.position.y as f64 + area.size.height as f64 - size.height as f64 - gap).max(t);
    Some(((l, t, r, b), monitor.scale_factor()))
}

/// Moves it without the move being taken for the owner's own.
fn put(app: &AppHandle, window: &WebviewWindow, at: (f64, f64)) {
    let (x, y) = (at.0.round() as i32, at.1.round() as i32);
    app.state::<FloatingState>().walked_to(x, y);
    let _ = window.set_position(PhysicalPosition::new(x, y));
}

fn under_pointer(window: &WebviewWindow) -> bool {
    let (Ok(c), Ok(p), Ok(s)) = (
        window.cursor_position(),
        window.outer_position(),
        window.outer_size(),
    ) else {
        return true;
    };
    let (dx, dy) = (c.x - p.x as f64, c.y - p.y as f64);
    dx >= -8.0 && dy >= -8.0 && dx <= s.width as f64 + 8.0 && dy <= s.height as f64 + 8.0
}

/// Whether anything is going on that it must keep still for.
fn grave(app: &AppHandle) -> bool {
    let stream = app.state::<crate::stream::StreamState>();
    let since = unix().saturating_sub(SERIOUS_AT.load(Ordering::Relaxed));
    since < SERIOUS_NET || !stream.pending().is_empty() || !stream.link().connected
}

/// A cheap dice throw: this decides where a cartoon walks, nothing else.
fn dice() -> f64 {
    let n = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.subsec_nanos())
        .unwrap_or(0);
    f64::from(n.wrapping_mul(2_654_435_761) >> 8) / f64::from(u32::MAX >> 8)
}

/// Starts the loop, once, as the app starts.
pub fn start(app: &AppHandle) {
    let app = app.clone();
    std::thread::spawn(move || {
        let mut was = Wish::default();
        // It was this loop that put the window on screen.
        let mut mine = false;
        let mut path: Vec<(f64, f64)> = Vec::new();
        let mut next = Instant::now() + Duration::from_secs(40);
        loop {
            std::thread::sleep(if path.is_empty() { TICK } else { STEP });
            let animal = app
                .state::<crate::appearance::AppearanceState>()
                .snapshot()
                .animal
                .map(serde_json::Value::Object)
                .unwrap_or_default();
            let now = wish(&animal, unix());
            if now.hang && !was.hang {
                CLOSED_BY_HAND.store(false, Ordering::Relaxed);
            }
            let want = now.hang && !CLOSED_BY_HAND.load(Ordering::Relaxed) && !busy();
            let open = win::floating_is_open(&app);
            if HANGING.swap(want, Ordering::Relaxed) != want {
                if let Some(window) = app.get_webview_window(win::FLOATING_LABEL) {
                    crate::lock::set_affinity(&window, want || crate::lock::capture_blocked(&app));
                }
            }
            if !want {
                // Hidden again if this put it there, or something is in front.
                // One the owner switched on by hand comes back afterwards.
                let kept = app.state::<FloatingState>().snapshot().enabled;
                if open && (now.hang || (mine && !kept)) {
                    let _ = win::hide_floating(&app);
                }
                let closed = CLOSED_BY_HAND.load(Ordering::Relaxed);
                if !open && kept && was.hang && !now.hang && !closed {
                    let _ = win::show_floating(&app);
                }
                mine = false;
                path.clear();
                was = now;
                continue;
            }
            if !open {
                if let Err(err) = win::show_floating(&app) {
                    eprintln!("[jarvis] the face could not come out to hang about: {err}");
                    std::thread::sleep(Duration::from_secs(30));
                    continue;
                }
                mine = true;
            }
            let Some(window) = app.get_webview_window(win::FLOATING_LABEL) else {
                continue;
            };
            let Some((space, scale)) = room(&window) else {
                was = now;
                continue;
            };
            if !open || now.corner != was.corner || now.place != was.place {
                put(&app, &window, corner_spot(&now.corner, space));
                path.clear();
                next = Instant::now() + Duration::from_secs(40);
            }
            was = now.clone();
            let may = !now.still && !grave(&app) && !under_pointer(&window) && animations_on();
            if app
                .state::<FloatingState>()
                .moved_by_owner_within(LEFT_ALONE)
                || !may
            {
                path.clear();
                continue;
            }
            let Ok(p) = window.outer_position() else {
                continue;
            };
            let here = (f64::from(p.x), f64::from(p.y));
            if path.is_empty() {
                if Instant::now() < next {
                    continue;
                }
                path = walk(&now.place, here, space, (dice(), dice()));
                let quiet = if now.place == "wander" { 110.0 } else { 55.0 };
                next = Instant::now() + Duration::from_secs_f64(quiet * (1.0 + dice()));
                continue;
            }
            let to = path[0];
            let (dx, dy) = (to.0 - here.0, to.1 - here.1);
            let far = dx.hypot(dy);
            let pace = (SPEED * scale * STEP.as_secs_f64()).max(1.5);
            if far <= pace {
                put(&app, &window, to);
                path.remove(0);
                next = next.max(Instant::now() + Duration::from_secs(30));
            } else {
                put(
                    &app,
                    &window,
                    (here.0 + dx / far * pace, here.1 + dy / far * pace),
                );
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    const ROOM: Room = (0.0, 0.0, 1000.0, 600.0);

    #[test]
    fn it_only_comes_out_when_asked_and_not_while_sent_away() {
        let doc = |hang: bool, away: f64| serde_json::json!({"still": false, "extras": {"v": {"hang": hang, "hang_where": "edges", "hang_corner": "bl"}, "away_until": away}});
        assert!(wish(&doc(true, 0.0), 100).hang);
        assert!(!wish(&doc(true, 200.0), 100).hang);
        assert!(!wish(&doc(false, 0.0), 100).hang);
        // An older PC says nothing about it: it stays in.
        assert!(!wish(&serde_json::json!({"still": true}), 100).hang);
    }

    #[test]
    fn each_corner_is_its_corner() {
        assert_eq!(corner_spot("br", ROOM), (1000.0, 600.0));
        assert_eq!(corner_spot("tl", ROOM), (0.0, 0.0));
        assert_eq!(corner_spot("bl", ROOM), (0.0, 600.0));
        assert_eq!(corner_spot("tr", ROOM), (1000.0, 0.0));
        assert_eq!(corner_spot("nonsense", ROOM), (1000.0, 600.0));
    }

    #[test]
    fn a_walk_stays_in_the_room_and_edges_keep_to_the_edges() {
        for i in 0..=20 {
            for j in 0..=20 {
                let d = (f64::from(i) / 20.0, f64::from(j) / 20.0);
                for place in ["edges", "wander"] {
                    let start = corner_spot(["br", "bl"][(i % 2) as usize], ROOM);
                    for (x, y) in walk(place, start, ROOM, d) {
                        assert!((0.0..=1000.0).contains(&x) && (0.0..=600.0).contains(&y));
                        if place == "edges" {
                            assert!(x < 0.5 || x > 999.5 || y > 599.5, "{x} {y} is not an edge");
                        }
                    }
                }
            }
        }
        assert!(walk("corner", (0.0, 0.0), ROOM, (0.5, 0.5)).is_empty());
    }

    #[test]
    fn a_walk_round_a_corner_goes_through_it() {
        // From the middle of the bottom, a long way right: by the corner.
        let path = walk("edges", (900.0, 600.0), ROOM, (0.9, 0.0));
        assert!(path.contains(&(1000.0, 600.0)), "{path:?}");
    }
}
