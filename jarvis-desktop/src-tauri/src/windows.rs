//! Window effects and behaviour.
//!
//! Two responsibilities live here:
//!
//! 1. **Vibrancy** — Windows 11 Acrylic behind the frameless quickbar and Mica
//!    behind the HUD, applied through `window-vibrancy`.
//! 2. **Spotlight behaviour** — showing, centring, resizing and auto-hiding the
//!    quickbar, including the focus-loss listener that dismisses the bar when
//!    the user clicks away (unless it has been pinned open).

use std::path::PathBuf;
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::Mutex;
use std::time::Duration;

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, LogicalSize, Manager, PhysicalPosition, WebviewWindow, WindowEvent};

use crate::{events, HUD_LABEL, QUICKBAR_LABEL};
use std::time::Instant;

/// Label of the always-on-desktop widget.
pub const WIDGET_LABEL: &str = "widget";

/// When set, losing focus does not dismiss the quickbar. The frontend raises it
/// while an answer is streaming or while the user is interacting with the card.
static QUICKBAR_PINNED: AtomicBool = AtomicBool::new(false);
/// Whether this app asked for the bar to be on screen (the empty white bar
/// after a restart, 2026-12-25).
static QUICKBAR_ASKED: AtomicBool = AtomicBool::new(false);
/// Whether the bar has had the keyboard since it was last shown.
static QUICKBAR_HAD_FOCUS: AtomicBool = AtomicBool::new(false);
/// When the bar was last shown.
static QUICKBAR_SHOWN_AT: Mutex<Option<Instant>> = Mutex::new(None);

/// How long an empty bar that never got the keyboard may stay.
const UNTOUCHED_BAR_LIMIT: Duration = Duration::from_secs(30);
/// Logical height up to which the bar holds only its input row: no answer and
/// no card. The page asks for 107 when idle.
const EMPTY_BAR_HEIGHT: f64 = 120.0;

/// Collapsed height of the quickbar — just the input row.
const QUICKBAR_BASE_HEIGHT: f64 = 80.0;
/// Tallest the quickbar is allowed to grow once the answer card is open.
const QUICKBAR_MAX_HEIGHT: f64 = 720.0;
/// Fixed logical width, matching `tauri.conf.json`.
const QUICKBAR_WIDTH: f64 = 750.0;
/// Vertical placement of the bar as a fraction of the work area. Sitting a
/// little above the true centre is the classic spotlight position and keeps the
/// expanding answer card from running off the bottom of the screen.
const QUICKBAR_VERTICAL_ANCHOR: f64 = 0.24;

/// Fixed logical width of the desktop widget.
const WIDGET_WIDTH: f64 = 320.0;
/// Height of the collapsed mini-pill.
const WIDGET_COLLAPSED_HEIGHT: f64 = 44.0;
/// Height of the expanded card when the frontend does not measure itself.
const WIDGET_EXPANDED_HEIGHT: f64 = 220.0;
/// Ceiling, matching `maxHeight` in `tauri.conf.json`.
///
/// 240 fits the telemetry panel and the capture row, but an approval card adds
/// roughly another 110px, and clipping the Approve button would be a
/// correctness bug, not a cosmetic one — so the ceiling is set where the
/// tallest legitimate layout ends rather than where the common one does.
///
/// Raised from 320 when the `raised` block landed: a gate that carries one
/// gains a chip and a quote, and the old budget was measured before that
/// existed. The quote is line-clamped in `widget.css` for the same reason —
/// the string is attacker-authored and arbitrarily long, so the ceiling alone
/// is not a guarantee.
const WIDGET_MAX_HEIGHT: f64 = 400.0;

// ---------------------------------------------------------------------------
// Setup
// ---------------------------------------------------------------------------

/// Applies window effects and attaches behaviour listeners to both windows.
///
/// Errors are collected rather than propagated one at a time: a machine that
/// refuses Acrylic (an older Windows 10 build, a remote session, a policy that
/// disables transparency) should still get a fully working application.
pub fn setup_windows(app: &AppHandle) -> Result<(), String> {
    let mut problems: Vec<String> = Vec::new();

    if let Some(quickbar) = app.get_webview_window(QUICKBAR_LABEL) {
        // No Acrylic here: the bar is created hidden (`visible: false` in
        // tauri.conf.json) and gets its material the moment it is shown, in
        // `reveal_quickbar`. A backdrop on a window that is not on screen is
        // the grey rectangle that function documents.
        attach_quickbar_listeners(app, &quickbar);
        // The bar is created hidden; park it off screen (see `park_quickbar`).
        // Every way of showing it centres it first.
        if let Err(err) = park_quickbar(&quickbar) {
            problems.push(err);
        }
    } else {
        problems.push(format!("window `{QUICKBAR_LABEL}` was not found"));
    }

    if let Some(hud) = app.get_webview_window(HUD_LABEL) {
        if let Err(err) = apply_hud_effects(&hud) {
            problems.push(err);
        }
        // The HUD is the only window built with `decorations(true)`, so it is
        // the only one with a real X button - and it was the only one with no
        // CloseRequested handler. Clicking that X DESTROYED it, and
        // `build_hud_window` is called once, from `setup`. After that:
        // `show_hud` and `toggle_hud` both fail with "window `hud` was not
        // found", the tray's "Show the HUD window" only raises a toast, and a
        // second launch of the app does nothing visible at all, because
        // single-instance folds it into this process and the callback focuses
        // a window that no longer exists. Release builds have no console, so
        // none of that is reported anywhere.
        //
        // Hide, like the quickbar and the widget. The window survives, every
        // route back to it keeps working, and closing still does what the
        // owner meant.
        let handle = app.clone();
        hud.on_window_event(move |event| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                if let Some(hud) = handle.get_webview_window(HUD_LABEL) {
                    let _ = hud.hide();
                }
            }
        });
    } else {
        problems.push(format!("window `{HUD_LABEL}` was not found"));
    }

    if problems.is_empty() {
        Ok(())
    } else {
        Err(problems.join("; "))
    }
}

// ---------------------------------------------------------------------------
// Vibrancy
// ---------------------------------------------------------------------------

/// Acrylic behind the spotlight bar.
///
/// Acrylic rather than Mica is deliberate, on three grounds:
///
/// * Fluent guidance puts Mica on long-lived base layers of app windows and
///   Acrylic on transient, light-dismiss surfaces — a command palette is the
///   canonical Acrylic case, and this bar is exactly that.
/// * Mica tints from the *desktop wallpaper*; it does not blur what sits behind
///   the window. On a 750×80 pane floating over other applications that throws
///   away the floating-glass effect the design is built on.
/// * Mica needs Windows 11 22000+. On Windows 10 it fails outright, and a
///   transparent window with no backdrop is worse than a blurred one.
///
/// The DWM stutter sometimes blamed on Acrylic comes from resizing the window
/// at token rate, not from the material; the frontend throttles resizes to
/// ~7 Hz (`RESIZE_INTERVAL_MS` in `main.js`), which is the actual fix. To trade
/// the blur for a wallpaper tint anyway, swap this call for the `apply_mica`
/// used by [`apply_hud_effects`].
#[cfg(target_os = "windows")]
pub fn apply_quickbar_effects(window: &WebviewWindow) -> Result<(), String> {
    use window_vibrancy::apply_acrylic;

    // The tint argument is honoured only on Windows 10 v1809..=22H1 and
    // Windows 11 builds below 22523. Above that — which is every currently
    // shipping Windows 11 — window-vibrancy 0.6 takes the DWM path,
    // `DwmSetWindowAttribute(DWMWA_SYSTEMBACKDROP_TYPE, DWMSBT_TRANSIENTWINDOW)`,
    // and never passes `color` at all. It is kept because it still applies on
    // Windows 10, and it is documented here because a colour that silently does
    // nothing on the main target is worth knowing about.
    //
    // Text contrast does NOT depend on it. `--surface` in style.css is
    // rgba(8,9,12,0.86), which composites to rgb(43,43,46) against a pure white
    // desktop with no DWM tint whatsoever — 10.7:1 against the body colour,
    // comfortably AAA. The tint was belt to the CSS braces, not the other way
    // round.
    //
    // Note also that this returns `Ok(())` on the DWM path without checking the
    // HRESULT, so a failure here is not reportable. Do not read a success as
    // proof the effect applied.
    apply_acrylic(window, Some((10, 10, 14, 200)))
        .map_err(|e| format!("Acrylic unavailable on the quickbar: {e}"))
}

/// Mica behind the HUD: cheaper than Acrylic for a large, mostly static window
/// and the material Windows 11 expects for app backdrops.
#[cfg(target_os = "windows")]
pub fn apply_hud_effects(window: &WebviewWindow) -> Result<(), String> {
    use window_vibrancy::{apply_acrylic, apply_mica};

    // Mica needs Windows 11 (build 22000+). On Windows 10 it fails, so fall
    // back to Acrylic rather than leaving the HUD fully transparent.
    match apply_mica(window, Some(true)) {
        Ok(()) => Ok(()),
        Err(mica_err) => apply_acrylic(window, Some((10, 10, 14, 190))).map_err(|acrylic_err| {
            format!("Mica ({mica_err}) and Acrylic ({acrylic_err}) both unavailable on the HUD")
        }),
    }
}

/// Acrylic behind the desktop widget, a shade darker and denser than the
/// quickbar's: the widget sits on the desktop for hours rather than seconds, so
/// it reads better as a solid pane of smoked glass than as a floating one.
#[cfg(target_os = "windows")]
pub fn apply_widget_effects(window: &WebviewWindow) -> Result<(), String> {
    use window_vibrancy::apply_acrylic;

    apply_acrylic(window, Some((8, 12, 16, 210)))
        .map_err(|e| format!("Acrylic unavailable on the widget: {e}"))
}

#[cfg(not(target_os = "windows"))]
pub fn apply_widget_effects(_window: &WebviewWindow) -> Result<(), String> {
    Ok(())
}

#[cfg(not(target_os = "windows"))]
pub fn apply_quickbar_effects(_window: &WebviewWindow) -> Result<(), String> {
    Ok(())
}

#[cfg(not(target_os = "windows"))]
pub fn apply_hud_effects(_window: &WebviewWindow) -> Result<(), String> {
    Ok(())
}

/// Takes the quickbar's Acrylic off. The pair to [`apply_quickbar_effects`],
/// and the other half of the rule [`reveal_quickbar`] states.
#[cfg(target_os = "windows")]
pub fn clear_quickbar_effects(window: &WebviewWindow) -> Result<(), String> {
    use window_vibrancy::clear_acrylic;

    clear_acrylic(window).map_err(|e| format!("unable to clear the quickbar's Acrylic: {e}"))
}

#[cfg(not(target_os = "windows"))]
pub fn clear_quickbar_effects(_window: &WebviewWindow) -> Result<(), String> {
    Ok(())
}

/// Takes the widget's Acrylic off. The pair to [`apply_widget_effects`].
#[cfg(target_os = "windows")]
pub fn clear_widget_effects(window: &WebviewWindow) -> Result<(), String> {
    use window_vibrancy::clear_acrylic;

    clear_acrylic(window).map_err(|e| format!("unable to clear the widget's Acrylic: {e}"))
}

#[cfg(not(target_os = "windows"))]
pub fn clear_widget_effects(_window: &WebviewWindow) -> Result<(), String> {
    Ok(())
}

// ---------------------------------------------------------------------------
// Show and hide: a window that is not on screen carries no backdrop
// ---------------------------------------------------------------------------

/// Shows the quickbar, putting its Acrylic on at that moment and never before.
///
/// A HIDDEN WINDOW MUST NOT HOLD A DWM BACKDROP (2026-10-13).
///
/// The owner's desktop carried two flat `rgb(84,84,84)` rectangles that vanish
/// when Atlas exits and return when it starts. They are these two windows: the
/// bar, 1125x120 at (398,259), and the widget, 472x66 at (1440,480), both
/// `transparent(true)`, both `alwaysOnTop(true)`, both carrying an Acrylic
/// backdrop, and both reported not visible. The floating face - the one window
/// here with NO backdrop - leaves nothing behind, and the HUD's page paints
/// over its own (its window is not transparent either).
///
/// Two things that are NOT the cause, both read in the sources this build
/// compiles rather than guessed:
///
/// * `backgroundColor` in `tauri.conf.json` is not being ignored. It reaches
///   the window AND the webview (`tauri-runtime-wry-2.11.4/src/lib.rs:969`,
///   `tauri-runtime-2.11.3/src/webview.rs:447-494`), which is exactly what
///   `WebviewWindowBuilder::background_color` sets
///   (`tauri-2.11.6/src/webview/webview_window.rs:1183-1185`). Both windows
///   already carry `[0, 0, 0, 0]`, so adding the floating face's Rust call
///   would change nothing. #324 already made that edit to the config, and the
///   owner's 0.2.150 build has it.
/// * It could not make them transparent if it did anything: on Windows tao
///   turns `background_color` into an OPAQUE erase brush - `WM_ERASEBKGND`
///   fills the client rect with `CreateSolidBrush(RGB(r, g, b))` and the alpha
///   is dropped (`tao-0.35.3/src/platform_impl/windows/event_loop.rs:1104-1114`).
///   `tauri-utils`' own field doc says the same: "Windows: alpha channel is
///   ignored for the window layer".
///
/// What is left is the material. It is put on when the window goes on screen
/// and taken off when it leaves, so a window that is not on screen has no
/// backdrop for Windows to composite. Nothing else changes: same size, same
/// place, same transparency, same always-on-top, and still nothing opaque.
fn reveal_quickbar(window: &WebviewWindow) -> Result<(), String> {
    // The material's own error is not this function's to report: a machine that
    // refuses Acrylic - an older Windows 10 build, a remote session, a policy
    // that disables transparency - must still get a fully working bar, which is
    // the rule `setup_windows` states for itself. `show` is the part that can
    // fail meaningfully.
    let _ = apply_quickbar_effects(window);
    QUICKBAR_ASKED.store(true, Ordering::Relaxed);
    if !window.is_visible().unwrap_or(false) {
        QUICKBAR_HAD_FOCUS.store(false, Ordering::Relaxed);
        if let Ok(mut at) = QUICKBAR_SHOWN_AT.lock() {
            *at = Some(Instant::now());
        }
        crate::logfile::log("[jarvis] the Atlas bar was put on screen");
    }
    window
        .show()
        .map_err(|e| format!("unable to show the quickbar: {e}"))?;
    crate::draw_sleep::wake(window);
    Ok(())
}

/// Hides the quickbar, taking its Acrylic off first.
///
/// The order matters: Windows must never composite a frame of a window that is
/// leaving the screen with a backdrop still on it. That is the whole point of
/// this pair - see [`reveal_quickbar`].
fn conceal_quickbar(window: &WebviewWindow) -> Result<(), String> {
    let _ = clear_quickbar_effects(window);
    QUICKBAR_ASKED.store(false, Ordering::Relaxed);
    window
        .hide()
        .map_err(|e| format!("unable to hide the quickbar: {e}"))?;
    // Not the hide's failure to report: the bar is hidden either way.
    let _ = park_quickbar(window);
    Ok(())
}

/// Where a hidden bar waits: far outside any screen.
const PARKED_AT: i32 = -32000;

/// The middle of the bar when it was last parked, so it comes back on the
/// screen it left.
static QUICKBAR_LEFT_FROM: Mutex<Option<(f64, f64)>> = Mutex::new(None);

/// Whether a window at this left edge is parked. Pure.
fn is_parked(x: i32) -> bool {
    x <= PARKED_AT / 2
}

/// Moves a hidden bar off screen (2026-12-30).
///
/// HIDDEN IS NOT ENOUGH ON THE OWNER'S PC: a flat white 750px bar sat over
/// every program while Windows reported the quickbar as not visible. On
/// 0.2.1106 and 0.2.1113, both from a fresh start, the white was at the bar's
/// place, went when that window was moved away and came back when it was
/// moved back. So a hidden bar is also kept where no screen is.
fn park_quickbar(window: &WebviewWindow) -> Result<(), String> {
    if let (Ok(at), Ok(size)) = (window.outer_position(), window.outer_size()) {
        if !is_parked(at.x) {
            if let Ok(mut from) = QUICKBAR_LEFT_FROM.lock() {
                *from = Some((
                    f64::from(at.x) + f64::from(size.width) / 2.0,
                    f64::from(at.y) + f64::from(size.height) / 2.0,
                ));
            }
        }
    }
    window
        .set_position(PhysicalPosition::new(PARKED_AT, PARKED_AT))
        .map_err(|e| format!("unable to move the hidden quickbar away: {e}"))
}

/// Shows the desktop widget, putting its Acrylic on at that moment. The widget
/// half of the rule [`reveal_quickbar`] states and explains.
fn reveal_widget(window: &WebviewWindow) -> Result<(), String> {
    let _ = apply_widget_effects(window);
    window
        .show()
        .map_err(|e| format!("unable to show the widget: {e}"))?;
    crate::draw_sleep::wake(window);
    Ok(())
}

/// Hides the desktop widget, taking its Acrylic off first. `pub(crate)` because
/// `commands.rs`'s `hide_widget` is the page's own way out (Escape).
pub(crate) fn conceal_widget(window: &WebviewWindow) -> Result<(), String> {
    let _ = clear_widget_effects(window);
    window
        .hide()
        .map_err(|e| format!("unable to hide the widget: {e}"))
}

// ---------------------------------------------------------------------------
// Listeners
// ---------------------------------------------------------------------------

/// Wires the spotlight's dismissal behaviour:
///
/// * losing focus hides the bar, unless it is pinned;
/// * a close request hides it instead of destroying it, so the next Alt+Space
///   is instant and the process keeps living in the tray.
fn attach_quickbar_listeners(app: &AppHandle, window: &WebviewWindow) {
    let handle = app.clone();

    window.on_window_event(move |event| match event {
        WindowEvent::Focused(true) => QUICKBAR_HAD_FOCUS.store(true, Ordering::Relaxed),
        WindowEvent::Focused(false) => {
            if QUICKBAR_PINNED.load(Ordering::Relaxed) {
                return;
            }
            if let Some(quickbar) = handle.get_webview_window(QUICKBAR_LABEL) {
                let _ = conceal_quickbar(&quickbar);
                // The bar closed: a look held for follow-ups is thrown away.
                crate::look::bar_closed(&handle);
            }
        }
        WindowEvent::CloseRequested { api, .. } => {
            api.prevent_close();
            if let Some(quickbar) = handle.get_webview_window(QUICKBAR_LABEL) {
                let _ = conceal_quickbar(&quickbar);
                crate::look::bar_closed(&handle);
            }
        }
        _ => {}
    });
}

// ---------------------------------------------------------------------------
// The stray bar
// ---------------------------------------------------------------------------

/// Why a bar on screen should be taken off it, or `None` to leave it. Pure.
///
/// The bar normally leaves when it loses the keyboard. One that never had it -
/// Windows refuses focus to a program in the background, as at sign-in - gets
/// no such moment and would stay until the app is quit.
fn stray_bar(
    asked: bool,
    pinned: bool,
    had_focus: bool,
    height: f64,
    age: Duration,
) -> Option<&'static str> {
    if !asked {
        return Some("it was on screen without the app asking for it");
    }
    if !pinned && !had_focus && height <= EMPTY_BAR_HEIGHT && age >= UNTOUCHED_BAR_LIMIT {
        return Some("it was empty and never got the keyboard");
    }
    None
}

/// Takes a stray bar off the screen. Called by draw_sleep.rs's window watch.
pub(crate) fn tidy_quickbar(app: &AppHandle) {
    let Some(window) = app.get_webview_window(QUICKBAR_LABEL) else {
        return;
    };
    if !window.is_visible().unwrap_or(false) {
        return;
    }
    let height = match (window.inner_size(), window.scale_factor()) {
        (Ok(size), Ok(scale)) => f64::from(size.height) / scale,
        _ => return,
    };
    let age = QUICKBAR_SHOWN_AT
        .lock()
        .ok()
        .and_then(|at| at.map(|at| at.elapsed()))
        .unwrap_or_default();
    let had_focus =
        QUICKBAR_HAD_FOCUS.load(Ordering::Relaxed) || window.is_focused().unwrap_or(false);
    if let Some(why) = stray_bar(
        QUICKBAR_ASKED.load(Ordering::Relaxed),
        QUICKBAR_PINNED.load(Ordering::Relaxed),
        had_focus,
        height,
        age,
    ) {
        crate::logfile::log(&format!("[jarvis] the Atlas bar was hidden: {why}"));
        let _ = hide_quickbar(app);
    }
}

// ---------------------------------------------------------------------------
// Quickbar control
// ---------------------------------------------------------------------------

/// Places the quickbar horizontally centred on the monitor that currently hosts
/// it, at the spotlight anchor height.
pub fn center_quickbar(window: &WebviewWindow) -> Result<(), String> {
    // A parked bar is on no screen: Windows would answer with whichever is
    // nearest, so ask for the one it left instead.
    let parked = window.outer_position().is_ok_and(|at| is_parked(at.x));
    let current = if parked {
        let from = QUICKBAR_LEFT_FROM.lock().ok().and_then(|from| *from);
        from.and_then(|(x, y)| window.monitor_from_point(x, y).ok().flatten())
    } else {
        window
            .current_monitor()
            .map_err(|e| format!("unable to query the current monitor: {e}"))?
    };
    let monitor = current.or(window
        .primary_monitor()
        .map_err(|e| format!("unable to query the primary monitor: {e}"))?);

    let Some(monitor) = monitor else {
        // No monitor information (headless or a very unusual session): fall
        // back to Tauri's own centring.
        return window
            .center()
            .map_err(|e| format!("unable to centre the quickbar: {e}"));
    };

    // Physical throughout, for the reason `position_is_visible` below already
    // spells out: Windows has exactly one coordinate space for the virtual
    // screen and it is physical. This used to divide `monitor.position()` -
    // which is physical, in that single space - by *that monitor's* scale,
    // inventing a per-monitor logical space that does not exist, and then hand
    // the result to `set_position(Logical)`, which multiplies by the scale of
    // whichever monitor the window is on *now*. On a 150% primary beside a
    // 100% secondary those two disagree and the bar lands off-centre or off
    // the monitor entirely.
    let scale = monitor.scale_factor();
    let size = monitor.size(); // physical
    let origin = monitor.position(); // physical, virtual-screen space

    let width_px = QUICKBAR_WIDTH.min(monitor.work_area().size.width as f64 / scale) * scale;
    let x = origin.x as f64 + (size.width as f64 - width_px) / 2.0;
    let y = origin.y as f64 + size.height as f64 * QUICKBAR_VERTICAL_ANCHOR;

    window
        .set_position(PhysicalPosition::new(x, y))
        .map_err(|e| format!("unable to position the quickbar: {e}"))
}

/// Shows, centres and focuses the quickbar - or, while the app lock is on
/// and the owner has been away, asks Windows Hello first and shows it once
/// they confirm (lock.rs). `Ok` either way: every caller's next step (focus
/// the input, hand over the clipboard) lands in the bar, which the owner sees
/// when they have unlocked it.
pub fn show_quickbar(app: &AppHandle) -> Result<(), String> {
    if !crate::lock::may_open(app, crate::lock::Covered::Quickbar) {
        return Ok(());
    }
    show_quickbar_unlocked(app)
}

/// [`show_quickbar`] without the app lock. Only lock.rs calls this, after
/// Windows Hello confirmed it is the owner.
pub(crate) fn show_quickbar_unlocked(app: &AppHandle) -> Result<(), String> {
    let window = app
        .get_webview_window(QUICKBAR_LABEL)
        .ok_or_else(|| format!("window `{QUICKBAR_LABEL}` was not found"))?;

    // Collapse back to the input row and recentre - but only when summoning
    // it from hidden: a stale tall window would otherwise flash the previous
    // answer for a frame before the frontend resets it. Skipped when it is
    // already on screen: "open a chat" (2026-09-27) calls this to bring an
    // ALREADY-OPEN bar forward mid-stream, and collapsing it here raced the
    // page's own height tracking (main.js only grows the window during a
    // stream, never shrinks it, so the answer stayed visibly clipped until
    // the next height change) and undid a drag the owner had just made (bug
    // audit 2026-09-27, desktop-rust "possible, not verified" #1).
    if !window.is_visible().unwrap_or(false) {
        let _ = window.set_size(LogicalSize::new(QUICKBAR_WIDTH, QUICKBAR_BASE_HEIGHT));
        center_quickbar(&window)?;
    }

    reveal_quickbar(&window)?;
    window
        .set_always_on_top(true)
        .map_err(|e| format!("unable to raise the quickbar: {e}"))?;
    window
        .set_focus()
        .map_err(|e| format!("unable to focus the quickbar: {e}"))?;

    // The HUD's own button is labelled from this.
    publish_bar_state(app);

    Ok(())
}

/// Atlas Live: puts the quickbar on screen, if it is hidden, WITHOUT taking
/// the keyboard from the program in front - a Live answer arrives in it
/// (the Live review of 2026-09-28, #10: answers streamed into a hidden bar).
/// Never while App lock would ask (Live has ended then anyway), and never
/// moves a bar already on screen. Whether Windows keeps the focus where it
/// was when a window is shown is Windows' call: `show` without `set_focus`
/// is the gentlest this API offers - checked on the owner's PC, not here.
pub(crate) fn show_quickbar_quietly(app: &AppHandle) -> Result<(), String> {
    if crate::lock::app_locked(app) {
        return Ok(());
    }
    let window = app
        .get_webview_window(QUICKBAR_LABEL)
        .ok_or_else(|| format!("window `{QUICKBAR_LABEL}` was not found"))?;
    if window.is_visible().unwrap_or(false) {
        return Ok(());
    }
    let _ = window.set_size(LogicalSize::new(QUICKBAR_WIDTH, QUICKBAR_BASE_HEIGHT));
    center_quickbar(&window)?;
    reveal_quickbar(&window)?;
    window
        .set_always_on_top(true)
        .map_err(|e| format!("unable to raise the quickbar: {e}"))?;
    // The HUD's own button is labelled from this.
    publish_bar_state(app);
    Ok(())
}

/// Whether the Atlas bar is on screen, as the HUD's own button needs it.
///
/// `false` when the window has gone: a bar that does not exist is not showing.
pub fn is_quickbar_visible(app: &AppHandle) -> bool {
    app.get_webview_window(QUICKBAR_LABEL)
        .and_then(|window| window.is_visible().ok())
        .unwrap_or(false)
}

/// Tells the HUD whether the Atlas bar is on screen, on the feed's own "bar"
/// channel (`hud_bootstrap.js` section 2's `barStateChanged`).
///
/// THE OWNER'S ASK (2026-10-09, with a screenshot): the button beside the big
/// window's chat box said "Open the Atlas bar" whether the bar was open or
/// not. Its label follows this, and it is the only thing that does - the bar
/// can also leave the screen without that button being touched at all (losing
/// focus, its X, Escape, another window's "open a chat"), and a label that
/// watched only the button's own clicks would go on offering to hide a bar
/// that is already gone.
///
/// Pushed rather than asked for: everything the HUD may call is granted to it
/// by hand in `permissions/surfaces.toml` and `capabilities/hud.json`, because
/// it loads a page vendored from the backend - so a command added for a label
/// would be new surface that page could reach. A push costs it nothing, and
/// `push_to_hud` already carries the link and the appearance document there
/// the same way.
///
/// Cosmetic and one boolean: it starts nothing, decides nothing, and carries
/// no words of the owner's. Called after every quickbar show and hide, and on
/// every HUD page load.
pub fn publish_bar_state(app: &AppHandle) {
    crate::push_to_hud(app, "bar", &is_quickbar_visible(app));
}

/// The bar is on screen: put the caret in its input.
///
/// Split out of [`show_quickbar_unlocked`] so [`toggle_quickbar`] can do the
/// same thing on the way *up* without duplicating it - the tray icon's left
/// click toggles (2026-10-10) and needs the identical "ready to type" the
/// hotkey gives. Harmless on the way down: nothing is emitted unless the bar
/// really is visible, so a hide never leaves a stray focus request behind.
pub fn focus_quickbar_input(app: &AppHandle) -> bool {
    let visible = app
        .get_webview_window(QUICKBAR_LABEL)
        .and_then(|w| w.is_visible().ok())
        .unwrap_or(false);
    if visible {
        crate::emit_quickbar(app, crate::events::FOCUS_INPUT, ());
    }
    visible
}

/// Hides the quickbar and drops any pin, so the next summon starts clean.
pub fn hide_quickbar(app: &AppHandle) -> Result<(), String> {
    QUICKBAR_PINNED.store(false, Ordering::Relaxed);

    let window = app
        .get_webview_window(QUICKBAR_LABEL)
        .ok_or_else(|| format!("window `{QUICKBAR_LABEL}` was not found"))?;

    // Clears the Acrylic before hiding: a window on its way off the screen must
    // not carry a backdrop. See `reveal_quickbar`.
    let hidden = conceal_quickbar(&window);
    // The HUD's own button is labelled from this (windows.rs
    // `publish_bar_state`): it said "Open the Atlas bar" whether the bar was
    // on screen or not.
    publish_bar_state(app);
    // The bar closed: a look held for follow-ups is thrown away (look.rs).
    crate::look::bar_closed(app);
    hidden
}

/// Toggles the quickbar. Returns its new visibility.
///
/// `Ok(false)` also covers the one case where the bar was hidden and is still
/// hidden: App lock asked Windows Hello first (lock.rs shows it once the owner
/// confirms), so this is "not on screen yet", never an error.
///
/// On the way up it puts the caret in the input, the same as
/// [`show_quickbar_unlocked`] does for the hotkey. Before 2026-10-10 only the
/// hotkey path did that (lib.rs emitted `FOCUS_INPUT` itself after this
/// returned `true`); the tray icon's left click calls this function directly
/// and never did, so a bar summoned from the notification area was on screen
/// and not ready to type in.
pub fn toggle_quickbar(app: &AppHandle) -> Result<bool, String> {
    let window = app
        .get_webview_window(QUICKBAR_LABEL)
        .ok_or_else(|| format!("window `{QUICKBAR_LABEL}` was not found"))?;

    let visible = window
        .is_visible()
        .map_err(|e| format!("unable to query quickbar visibility: {e}"))?;

    if visible {
        hide_quickbar(app)?;
        return Ok(false);
    }
    // Pillar 24-B: read the selection BEFORE the bar takes focus. Windows UI
    // Automation reports the FOCUSED control, so the moment the bar is shown
    // the owner's selection is already "nothing" - the read has to happen on
    // this path, while the previous window still has it, and the answer is
    // handed to the page as `selection-read`. The bar is revealed when the
    // answer is in (a loopback GET of a few milliseconds; 3 s at worst on a
    // backend that is not answering), so nothing steals the focus first.
    // S-3: the lock is read HERE and again when the read answers (pure
    // decision in selection::bar_read, so both cases are tested without a
    // window). Locked before: no read at all, and the page is told so a chip
    // drawn before the lock is cleared - then the show path raises the lock's
    // own card.
    let locked_before = crate::lock::app_locked(app);
    if locked_before {
        crate::emit_quickbar(
            app,
            crate::events::SELECTION_READ,
            crate::selection::locked_answer(),
        );
        show_quickbar(app)?;
        return Ok(focus_quickbar_input(app));
    }
    // S-5: one read at a time. A second press while one is in flight does not
    // start another (the first will show the bar with its own answer).
    if !crate::selection::begin_bar_read() {
        return Ok(true);
    }
    let target = app.clone();
    tauri::async_runtime::spawn(async move {
        let got = crate::selection::read_selection_quiet(&target).await;
        // S-3 again: the lock may have engaged while the read was in flight.
        // Then none of what was read is handed over, a chip from before the
        // lock is cleared, and the show path still runs so the lock card can
        // be raised.
        let answer = match crate::selection::bar_read(false, crate::lock::app_locked(&target)) {
            crate::selection::BarRead::ReadThenClear => crate::selection::locked_answer(),
            _ => got,
        };
        match show_quickbar(&target) {
            Ok(()) => {
                if focus_quickbar_input(&target) {
                    crate::emit_quickbar(&target, crate::events::SELECTION_READ, answer);
                }
            }
            Err(err) => eprintln!("[jarvis] quickbar show failed: {err}"),
        }
        crate::selection::end_bar_read();
    });
    Ok(true)
}

/// Resizes the quickbar to fit its answer card, clamped to sane bounds.
/// Answers with the screen's usable height in logical pixels, when known.
pub fn resize_quickbar(app: &AppHandle, height: f64) -> Result<Option<f64>, String> {
    let window = app
        .get_webview_window(QUICKBAR_LABEL)
        .ok_or_else(|| format!("window `{QUICKBAR_LABEL}` was not found"))?;

    let height = if height.is_finite() {
        height.clamp(QUICKBAR_BASE_HEIGHT, QUICKBAR_MAX_HEIGHT)
    } else {
        QUICKBAR_BASE_HEIGHT
    };

    // A zoomed or small screen has less room than the bar's usual size: fit
    // inside its work area, moving the bar up if growing would push it off.
    let (Ok(Some(monitor)), Ok(position)) = (window.current_monitor(), window.outer_position())
    else {
        return window
            .set_size(LogicalSize::new(QUICKBAR_WIDTH, height))
            .map(|()| None)
            .map_err(|e| format!("unable to resize the quickbar: {e}"));
    };
    let scale = monitor.scale_factor();
    let work = monitor.work_area();
    let (width, height, y) = fit_quickbar(
        height,
        f64::from(position.y),
        (f64::from(work.position.y), f64::from(work.size.height)),
        f64::from(work.size.width),
        scale,
    );
    window
        .set_size(LogicalSize::new(width, height))
        .map_err(|e| format!("unable to resize the quickbar: {e}"))?;
    if y != f64::from(position.y) {
        let _ = window.set_position(PhysicalPosition::new(f64::from(position.x), y));
    }
    Ok(Some(f64::from(work.size.height) / scale))
}

/// The quickbar's size in logical pixels and its top edge in physical ones,
/// made to fit a work area given in physical pixels: `work` is its top and
/// height. Pure.
fn fit_quickbar(
    height: f64,
    y: f64,
    work: (f64, f64),
    work_width: f64,
    scale: f64,
) -> (f64, f64, f64) {
    let (top, room) = work;
    let width = QUICKBAR_WIDTH.min(work_width / scale);
    let height = height.min(room / scale);
    let y = y.min(top + room - height * scale).max(top);
    (width, height, y)
}

/// Sets the persistent flag that keeps the bar open through focus loss.
pub fn set_quickbar_pinned(app: &AppHandle, pinned: bool) -> bool {
    QUICKBAR_PINNED.store(pinned, Ordering::Relaxed);
    crate::emit_quickbar(app, events::PIN_CHANGED, pinned);
    pinned
}

/// Reads the persistent flag.
pub fn is_quickbar_pinned() -> bool {
    QUICKBAR_PINNED.load(Ordering::Relaxed)
}

// ---------------------------------------------------------------------------
// HUD control
// ---------------------------------------------------------------------------

/// Label of the settings window, created on demand.
pub const SETTINGS_LABEL: &str = "settings";

/// Shows a window that was just built hidden, back where the owner left it.
///
/// The restore, the show and the focus all run as ONE closure on the main
/// thread, and nothing here waits for it.
///
/// Why this is not three calls in a row, from the command's own thread
/// (finding, 2026-10-11 - the owner's "I pressed Settings and Atlas froze"):
/// [`crate::window_memory::restore`] calls `tauri-plugin-window-state`'s
/// `restore_state`, which holds the plugin's global window-state cache lock
/// while it asks Tauri for the window's geometry. Every one of those getters
/// (`available_monitors`, `inner_size`, `outer_position`, `is_maximized`) posts
/// a task to the main thread and BLOCKS the calling thread until it answers
/// (tauri-runtime-wry `send_user_message` -> `run_threaded` -> `rx.recv()`).
/// The main thread, meanwhile, is finishing the window creation `build()` had
/// just posted, and the plugin's own window-ready hook takes that SAME cache
/// lock (tauri-plugin-window-state `lib.rs:431`). Two threads, one
/// `std::sync::Mutex`, each waiting on the other - so the Settings window was
/// created and left invisible on `about:blank`, and the whole app stopped
/// answering (Windows Application Hang 1002 and WER `AppHangB1`, 2026-10-10
/// 22:27:08; reproduced on demand twice on 2026-10-11). Posted as a task, this
/// runs AFTER the creation it is queued behind, and on the main thread those
/// getters are answered inline - there is no second thread left to wait for.
///
/// `what` names the window in the log, which is where a failure lands: a
/// window that cannot be shown has no page to say so in.
fn show_restored(window: WebviewWindow, what: &'static str) -> Result<(), String> {
    let app = window.app_handle().clone();
    app.run_on_main_thread(move || {
        crate::window_memory::restore(&window, true);
        match window.show() {
            Ok(()) => {
                let _ = window.set_focus();
                crate::logfile::log(&format!("[jarvis] {what} shown"));
            }
            Err(err) => crate::logfile::log(&format!(
                "[jarvis] {what} was built but could not be shown: {err}"
            )),
        }
    })
    .map_err(|e| format!("unable to reach the main thread to open {what}: {e}"))
}

/// Opens the settings window, or brings it forward if it is already open.
///
/// Built on demand rather than declared in `tauri.conf.json` because it is a
/// window most sessions never open, and a hidden one costs a WebView2 process
/// for as long as the app runs.
///
/// While the app lock is on and the owner has been away, Windows Hello is
/// asked first and the window opens once they confirm (lock.rs).
pub fn show_settings(app: &AppHandle) -> Result<(), String> {
    if !crate::lock::may_open(app, crate::lock::Covered::Settings) {
        return Ok(());
    }
    show_settings_unlocked(app)
}

/// Places in Settings another surface may name - the Settings twin of
/// [`BRAIN_PLACES`], added for the owner's report of 2026-10-27: the tray's
/// update row "only opens the settings page", leaving him to find the card
/// himself. That row stopped naming this place on 2026-11-03 (it installs on
/// press now); the closed mapping stays for every other surface that can ask
/// for the Updates card by name.
///
/// `"personalize-jarvis"` (2026-11-03, Wave B) is the "Personalize Atlas"
/// card's own id, so the HUD's "Finish now" and the tray's "Setup unfinished"
/// row can open Settings straight at the quiz. It is a place, not a control:
/// nothing here answers a question, and applying still needs the card's own
/// two presses.
///
/// `"updates"` is `settings.html`'s own card id, so a NEW window is opened at
/// `settings.html#updates`, and an open one hears [`SETTINGS_PLACE_EVENT`].
/// Navigation only: nothing here checks, downloads or installs, and App lock
/// still applies exactly as it does for [`show_settings`].
pub(crate) const SETTINGS_PLACES: [&str; 3] = ["updates", "personalize-jarvis", "first-run"];

/// The event an open Settings hears a place by. The page's own copy of this
/// spelling is `settings-place.js`; the test
/// `the_settings_place_event_is_one_name_in_both_languages` below holds the
/// two together.
pub(crate) const SETTINGS_PLACE_EVENT: &str = "settings-place";

/// The place asked for, kept until Settings is really shown - App lock may ask
/// Windows Hello first (lock.rs), and the window is built only then.
static PENDING_SETTINGS_PLACE: std::sync::Mutex<Option<&'static str>> = std::sync::Mutex::new(None);

/// One of [`SETTINGS_PLACES`], or an error naming nothing that exists.
///
/// Pure on purpose: the tray's destination is decided by a value this small,
/// and a value this small is the part that can be tested without a window.
fn settings_place(place: &str) -> Result<&'static str, String> {
    SETTINGS_PLACES
        .iter()
        .copied()
        .find(|p| *p == place)
        .ok_or_else(|| "That is not a place in Settings.".to_string())
}

fn take_pending_settings_place() -> Option<&'static str> {
    PENDING_SETTINGS_PLACE
        .lock()
        .ok()
        .and_then(|mut pending| pending.take())
}

/// Forgets any place a window was asked to open at but never really showed -
/// App lock refused, or the owner cancelled Windows Hello.
///
/// WHY THIS EXISTS (Batch C audit, 2026-10-28). The place is stored before
/// `show_settings`/`show_brain` run, and `take_pending*` is the only thing
/// that clears it - but those two take it only when the window is really
/// opened. A prompt the owner dismissed left the place set, so a LATER plain
/// "Settings and help..." (or a tray "Chat history...") opened straight into
/// that card. One call from `lock.rs`'s failure arms clears both.
pub(crate) fn forget_pending_places() {
    if let Ok(mut pending) = PENDING_SETTINGS_PLACE.lock() {
        *pending = None;
    }
    if let Ok(mut pending) = PENDING_PLACE.lock() {
        *pending = None;
    }
}

/// Opens Settings at one of [`SETTINGS_PLACES`] - the tray's "Update
/// available — v…" row is the caller (the owner, 2026-10-27). Navigation only;
/// App lock still applies, as for [`show_settings`].
pub fn show_settings_at(app: &AppHandle, place: &str) -> Result<(), String> {
    let place = settings_place(place)?;
    if let Ok(mut pending) = PENDING_SETTINGS_PLACE.lock() {
        *pending = Some(place);
    }
    show_settings(app)
}

/// One open means one window (field test 2026-12-30: two Story desks). Two
/// callers could both see "no window yet" while the first was still building.
/// Not a held lock, so it cannot deadlock the main thread: the second caller is
/// told to leave it to the first.
pub(crate) struct Opening(&'static str);

static OPENING: Mutex<Vec<&'static str>> = Mutex::new(Vec::new());

pub(crate) fn claim_open(label: &'static str) -> Option<Opening> {
    let mut held = OPENING.lock().unwrap_or_else(|e| e.into_inner());
    if held.contains(&label) {
        return None;
    }
    held.push(label);
    Some(Opening(label))
}

impl Drop for Opening {
    fn drop(&mut self) {
        let mut held = OPENING.lock().unwrap_or_else(|e| e.into_inner());
        held.retain(|one| *one != self.0);
    }
}

#[cfg(test)]
mod opening_tests {
    use super::*;

    #[test]
    fn a_second_open_waits_for_the_first() {
        let first = claim_open("test-window");
        assert!(first.is_some());
        assert!(claim_open("test-window").is_none());
        assert!(claim_open("test-other").is_some());
        drop(first);
        assert!(claim_open("test-window").is_some());
    }

    /// Every fixed-name window claims its name before it looks for itself.
    #[test]
    fn every_opener_claims_first() {
        for (source, labels) in [
            (
                include_str!("windows.rs"),
                &[
                    "SETTINGS_LABEL",
                    "BRAIN_LABEL",
                    "FACES_LABEL",
                    "STORIES_LABEL",
                    "FEATURES_LABEL",
                    "ONBOARDING_LABEL",
                    "WHATS_NEW_LABEL",
                    "FLOATING_LABEL",
                ][..],
            ),
            (include_str!("live.rs"), &["BADGE_LABEL"][..]),
            (include_str!("look.rs"), &["BADGE_LABEL"][..]),
            (include_str!("progress_box.rs"), &["BOX_LABEL"][..]),
            (include_str!("show_where.rs"), &["OUTLINE_LABEL"][..]),
        ] {
            for label in labels {
                assert!(source.contains(&format!("claim_open({label})")), "{label}");
            }
        }
    }
}

/// [`show_settings`] without the app lock. Only lock.rs calls this.
pub(crate) fn show_settings_unlocked(app: &AppHandle) -> Result<(), String> {
    let Some(_opening) = claim_open(SETTINGS_LABEL) else {
        return Ok(());
    };
    let place = take_pending_settings_place();
    if let Some(window) = app.get_webview_window(SETTINGS_LABEL) {
        window
            .show()
            .map_err(|e| format!("unable to show settings: {e}"))?;
        let _ = window.unminimize();
        // The page is already loaded, so the place travels as an event rather
        // than as a fragment: a window shown from the tray must not reload.
        if let Some(place) = place {
            let _ = tauri::Emitter::emit_to(app, SETTINGS_LABEL, SETTINGS_PLACE_EVENT, place);
        }
        return window
            .set_focus()
            .map_err(|e| format!("unable to focus settings: {e}"));
    }

    // The place changes only the fragment. Both spellings are LITERALS right
    // here, the way `show_brain_unlocked` writes `brain.html`: the audit's
    // `tools/check_invoke_grants.py` reads the page literal above a
    // `WebviewWindowBuilder` to know which page a window loads, and a helper
    // that hid it made that check refuse to judge Settings at all - the check
    // whose whole job is to catch a button calling a command its window was
    // never granted. Keep the literals beside the builder.
    let page = match place {
        Some(p) => format!("settings.html#{p}"),
        None => "settings.html".to_string(),
    };
    let window =
        tauri::WebviewWindowBuilder::new(app, SETTINGS_LABEL, tauri::WebviewUrl::App(page.into()))
            .title("Atlas Desktop — Settings")
            .inner_size(680.0, 760.0)
            .min_inner_size(520.0, 480.0)
            .center()
            .resizable(true)
            // Hidden until it is back where the owner left it (window_memory.rs),
            // so it does not flash up centred first and then jump.
            .visible(false)
            .theme(Some(tauri::Theme::Dark))
            // No capture guard is set here. The settings window's guard is part of the
            // lock's rule now: a pairing code is a reason `lock::capture_blocked` says
            // yes, recorded by devices.rs through `lock::set_pairing_code_shown` and
            // applied to every window by `lock::sweep` - on while a code is on screen,
            // off when the session ends or the panel closes (PAIRING-DESIGN 7.1).
            //
            // It is deliberately NOT Tauri's content-protection builder setting, here
            // or later: on Windows that reaches `SetWindowDisplayAffinity`, which tao
            // applies by RECREATING the window - so toggling it closed Settings the
            // moment pairing succeeded (the owner, 2026-10-07). The one Win32 call
            // lives in lock.rs and sets the attribute on the window this app already
            // owns. See its comment for the whole story.
            .build()
            .map_err(|e| format!("unable to open settings: {e}"))?;
    show_restored(window, "Settings")
}

pub const BRAIN_LABEL: &str = "brain";

/// Opens the Brain — the memory graph, the live trace and every faculty the
/// backend exposes.
///
/// Built on demand for the same reason as settings: most sessions never open
/// it, and a hidden window costs a WebView2 process for as long as the app
/// runs. This one costs more than most — the graph canvas holds every node the
/// memory store knows about — so it is emphatically not declared in
/// `tauri.conf.json`.
///
/// Larger minimum than settings because the galaxy is the point: a force-
/// directed graph in a 520px column is a hairball, and shrinking it below this
/// makes the window look broken rather than cramped.
///
/// While the app lock is on and the owner has been away, Windows Hello is
/// asked first and the window opens once they confirm (lock.rs).
pub fn show_brain(app: &AppHandle) -> Result<(), String> {
    if !crate::lock::may_open(app, crate::lock::Covered::Brain) {
        return Ok(());
    }
    show_brain_unlocked(app)
}

/// The Brain places a tray item or the Atlas bar may open it at. The page
/// is told the name alone (`#history` on a new window, the
/// [`BRAIN_PLACE_EVENT`] event on an open one), never anything else.
///
/// `"tutorials"` is the second one (2026-10-10): the "Set up Atlas" card's own
/// "Read the FAQ" button, which used to scroll to a card this app no longer has.
/// It is the view's own key in `brain.js`'s `VIEWS`, and the same destination the
/// palette's Help row already opens - so the first-run card now points at help
/// that really exists. Navigation only: `open_fix_place` still changes no
/// setting and approves nothing.
///
/// `"work"` is the third (2026-11-16): "Open Work" on a background job's
/// finished toast, and the body click on the same toast. It is `VIEWS.work` in
/// `brain.js` - the tab that already reads `GET /api/jobs` - so the answer a
/// job produced is where the owner lands, and the toast that told him it ended
/// never carried a word of it. Navigation only, and App lock is asked by
/// [`show_brain`] exactly as for the other two.
///
/// `"projects"` is the fourth (2026-12-11): "open my projects" / "show the Atlas
/// project" said in chat. It is `VIEWS.projects` in `brain.js`, so the page
/// needs nothing new. Navigation only.
///
/// `"tasks"` and `"coming-up"` (2026-12-27): a finished job's toast opens
/// `"tasks"` (the Tasks page), and the HUD's "Coming up" card, when its panel
/// is hidden, opens `"coming-up"` - the card on the My day page.
/// `"modes"` (2026-12-27): the mode label on the Atlas bar.
pub(crate) const BRAIN_PLACES: [&str; 8] = [
    "myday",
    "history",
    "tutorials",
    "work",
    "projects",
    "tasks",
    "coming-up",
    "modes",
];

/// The event an open Brain hears a place by.
pub(crate) const BRAIN_PLACE_EVENT: &str = "brain-place";

/// The place asked for, kept until the Brain is really shown - App lock may
/// ask Windows Hello first (lock.rs), and the window is built only then.
static PENDING_PLACE: std::sync::Mutex<Option<&'static str>> = std::sync::Mutex::new(None);

/// Opens the Brain at one of [`BRAIN_PLACES`] - "Chat history…" in the tray
/// and "Earlier chats" in the Atlas bar (the chat audit, 2026-09-28).
/// Navigation only; App lock still applies, as for [`show_brain`].
pub fn show_brain_at(app: &AppHandle, place: &str) -> Result<(), String> {
    let place = BRAIN_PLACES
        .iter()
        .copied()
        .find(|p| *p == place)
        .ok_or_else(|| "That is not a place in the Brain.".to_string())?;
    if let Ok(mut pending) = PENDING_PLACE.lock() {
        *pending = Some(place);
    }
    show_brain(app)
}

fn take_pending_place() -> Option<&'static str> {
    PENDING_PLACE.lock().ok().and_then(|mut p| p.take())
}

/// [`show_brain`] without the app lock. Only lock.rs calls this.
pub(crate) fn show_brain_unlocked(app: &AppHandle) -> Result<(), String> {
    let Some(_opening) = claim_open(BRAIN_LABEL) else {
        return Ok(());
    };
    let place = take_pending_place();
    if let Some(window) = app.get_webview_window(BRAIN_LABEL) {
        window
            .show()
            .map_err(|e| format!("unable to show the Brain: {e}"))?;
        let _ = window.unminimize();
        if let Some(place) = place {
            let _ = tauri::Emitter::emit_to(app, BRAIN_LABEL, BRAIN_PLACE_EVENT, place);
        }
        return window
            .set_focus()
            .map_err(|e| format!("unable to focus the Brain: {e}"));
    }

    let page = match place {
        Some(p) => format!("brain.html#{p}"),
        None => "brain.html".to_string(),
    };
    let window =
        tauri::WebviewWindowBuilder::new(app, BRAIN_LABEL, tauri::WebviewUrl::App(page.into()))
            .title("Atlas — Brain")
            .inner_size(1180.0, 820.0)
            .min_inner_size(880.0, 600.0)
            .center()
            .resizable(true)
            // Hidden until it is back where the owner left it (window_memory.rs),
            // so it does not flash up centred first and then jump.
            .visible(false)
            .theme(Some(tauri::Theme::Dark))
            .build()
            .map_err(|e| format!("unable to open the Brain: {e}"))?;
    show_restored(window, "the Brain")
}

/// Label of the faces window.
pub const FACES_LABEL: &str = "faces";

/// Opens Faces — every face the spec defines, drawn live, and the bindings
/// that decide which one Atlas wears in each state.
///
/// Built on demand, and the heaviest window in the app by a distance: twenty
/// procedural canvases animating at once, several of them integrating a
/// physics step per frame. Declaring it in `tauri.conf.json` would pay that
/// cost in every session, including the overwhelming majority that never open
/// it.
///
/// The minimum is wide rather than tall on purpose. The grid is five across
/// and the editor above it is one row of twelve pattern chips; below about
/// 900px the chips wrap to three lines and the controls stop reading as one
/// bar.
pub fn show_faces(app: &AppHandle) -> Result<(), String> {
    let Some(_opening) = claim_open(FACES_LABEL) else {
        return Ok(());
    };
    if let Some(window) = app.get_webview_window(FACES_LABEL) {
        window
            .show()
            .map_err(|e| format!("unable to show Faces: {e}"))?;
        let _ = window.unminimize();
        return window
            .set_focus()
            .map_err(|e| format!("unable to focus Faces: {e}"));
    }

    let window = tauri::WebviewWindowBuilder::new(
        app,
        FACES_LABEL,
        tauri::WebviewUrl::App("faces.html".into()),
    )
    .title("Atlas — Faces")
    .inner_size(1280.0, 900.0)
    .min_inner_size(900.0, 620.0)
    .center()
    .resizable(true)
    // Hidden until it is back where the owner left it (window_memory.rs),
    // so it does not flash up centred first and then jump.
    .visible(false)
    .theme(Some(tauri::Theme::Dark))
    .build()
    .map_err(|e| format!("unable to open Faces: {e}"))?;
    show_restored(window, "Faces")
}

/// Label of the Story desk.
pub const STORIES_LABEL: &str = "stories";

/// Opens the Story desk (`stories.html`). Built on demand, like Faces.
///
/// Behind the app lock: it holds a family's recordings and pages. The page may
/// use the microphone (every text box can be talked into), and only that.
pub fn show_stories(app: &AppHandle) -> Result<(), String> {
    if !crate::lock::may_open(app, crate::lock::Covered::Stories) {
        return Ok(());
    }
    show_stories_unlocked(app)
}

/// [`show_stories`] without the app lock. Only lock.rs and it call this.
/// Asks the Story desk page to save before it goes; a page with no answer just closes.
const BEFORE_CLOSE: &str = "window.Stories && window.Stories.beforeClose \
    ? window.Stories.beforeClose() : window.__TAURI__.core.invoke('stories_close')";

/// Ask on the first press; a second press within a minute closes.
fn close_should_ask(asked: Option<std::time::Instant>, now: std::time::Instant) -> bool {
    asked.is_none_or(|at| now.saturating_duration_since(at) > std::time::Duration::from_secs(60))
}

#[cfg(test)]
mod story_close_tests {
    use super::*;

    #[test]
    fn the_second_press_closes() {
        let start = std::time::Instant::now();
        assert!(close_should_ask(None, start));
        let soon = start + std::time::Duration::from_secs(5);
        assert!(!close_should_ask(Some(start), soon));
        let later = start + std::time::Duration::from_secs(90);
        assert!(close_should_ask(Some(start), later));
    }

    #[test]
    fn the_page_may_close_its_own_window() {
        let caps = include_str!("../capabilities/stories.json");
        assert!(!caps.contains("core:window:allow-destroy"));
        assert!(BEFORE_CLOSE.contains("stories_close"));
        assert!(BEFORE_CLOSE.contains("beforeClose"));
    }
}

pub(crate) fn show_stories_unlocked(app: &AppHandle) -> Result<(), String> {
    let Some(_opening) = claim_open(STORIES_LABEL) else {
        return Ok(());
    };
    if let Some(window) = app.get_webview_window(STORIES_LABEL) {
        window
            .show()
            .map_err(|e| format!("unable to show the Story desk: {e}"))?;
        let _ = window.unminimize();
        return window
            .set_focus()
            .map_err(|e| format!("unable to focus the Story desk: {e}"));
    }

    let window = tauri::WebviewWindowBuilder::new(
        app,
        STORIES_LABEL,
        tauri::WebviewUrl::App("stories.html".into()),
    )
    .title("Story desk")
    .inner_size(1440.0, 900.0)
    .min_inner_size(900.0, 640.0)
    .center()
    .resizable(true)
    // Board cards, page order and dropping a file in are the page's own HTML
    // drag and drop. On Windows Tauri's file-drop handler swallows those.
    .disable_drag_drop_handler()
    // Without an answer here WebView2 asks in its own box, and one wrong "no"
    // is remembered. The page is bundled, and records only when the person
    // presses a talk button. Everything else is left to the default.
    .on_permission_request(|_, kind| match kind {
        tauri::webview::PermissionKind::Microphone => tauri::webview::PermissionResponse::Allow,
        _ => tauri::webview::PermissionResponse::Default,
    })
    // Hidden until it is back where the owner left it (window_memory.rs).
    .visible(false)
    .theme(Some(tauri::Theme::Dark))
    .build()
    .map_err(|e| format!("unable to open the Story desk: {e}"))?;

    let handle = app.clone();
    let desk = window.clone();
    let asked = std::sync::Mutex::new(None::<std::time::Instant>);
    window.on_window_event(move |event| match event {
        // So the next opening does not come back at the size of the screen.
        tauri::WindowEvent::CloseRequested { api, .. } => {
            if desk.is_fullscreen().unwrap_or(false) {
                let _ = desk.set_fullscreen(false);
            }
            // The page saves what was typed, then closes itself (stories-write.js).
            // A second press closes anyway, so a stuck page can never trap the window.
            let mut asked = asked
                .lock()
                .unwrap_or_else(std::sync::PoisonError::into_inner);
            if close_should_ask(*asked, std::time::Instant::now()) {
                *asked = Some(std::time::Instant::now());
                if desk.eval(BEFORE_CLOSE).is_ok() {
                    api.prevent_close();
                }
            } else {
                *asked = None;
            }
        }
        tauri::WindowEvent::Destroyed => crate::stories::end_family(&handle),
        _ => {}
    });
    show_restored(window, "the Story desk")
}

/// Label of "Everything Atlas can do".
pub const FEATURES_LABEL: &str = "features";

/// Opens "Everything Atlas can do" (`features.html`): the whole feature set,
/// in plain words, in nine groups, each row extending to what it does, how to
/// reach it, whether it asks first, and one real limit - the owner's request of
/// 2026-10-08, designed in docs/FEATURES-LIST-DESIGN.md.
///
/// Built on demand, like Faces: most sessions never open it. It reads one
/// bundled JSON file (`src/features.json`, held byte-identical to the phone's
/// copy by tools/check_feature_list.py) and draws it. The same window shows
/// "Make your own" (`make.html`), whose one command, `make_in_chat`, only puts
/// a sentence in the chat box. It listens to no event and reaches no network,
/// so `capabilities/features.json` grants it the core window calls and that one
/// set, and nothing else. Its size is not remembered: `window_memory.rs` tracks the
/// four windows that place themselves, and this one centres like the
/// walkthrough, so a stray entry in that store cannot move a window that has no
/// business being there.
pub fn show_features(app: &AppHandle) -> Result<(), String> {
    let Some(_opening) = claim_open(FEATURES_LABEL) else {
        return Ok(());
    };
    if let Some(window) = app.get_webview_window(FEATURES_LABEL) {
        window
            .show()
            .map_err(|e| format!("unable to show the feature list: {e}"))?;
        let _ = window.unminimize();
        return window
            .set_focus()
            .map_err(|e| format!("unable to focus the feature list: {e}"));
    }

    tauri::WebviewWindowBuilder::new(
        app,
        FEATURES_LABEL,
        tauri::WebviewUrl::App("features.html".into()),
    )
    .title("Atlas — Everything Atlas can do")
    .inner_size(760.0, 900.0)
    .min_inner_size(420.0, 480.0)
    .resizable(true)
    .center()
    .theme(Some(tauri::Theme::Dark))
    .build()
    .map(|_| ())
    .map_err(|e| format!("unable to open the feature list: {e}"))
}

/// Label of the first-run walkthrough.
pub const ONBOARDING_LABEL: &str = "onboarding";
/// Opens the first-run walkthrough: plain-language screens covering what
/// Atlas is and that it runs on this PC, the tray icon, an approval, memory,
/// how to talk to it and where the settings live - the things DESKTOP-BUILD's
/// own support notes and the 2026-10-05 UI audit said a new owner asks about
/// first (`docs/UI-AUDIT-2026-10-05.md` section 5 and its "what I would
/// change" row 3).
///
/// Called at most once per install BY ITSELF, from the end of `setup()` in
/// `lib.rs`, gated on `commands::onboarding_seen`. Since 2026-10-10 it is also
/// called on demand by `commands::replay_onboarding` (Settings' "Show the
/// intro again"); that path neither reads nor writes the marker, so which of
/// the two called it is invisible to the next start, and the walkthrough
/// appears by itself exactly as often as it did before. Fixed size and not
/// resizable: five short screens of plain text do not need a resize handle,
/// and giving it one invites a half-width window that wraps mid-sentence.
pub fn show_onboarding(app: &AppHandle) -> Result<(), String> {
    let Some(_opening) = claim_open(ONBOARDING_LABEL) else {
        return Ok(());
    };
    if app.get_webview_window(ONBOARDING_LABEL).is_some() {
        // Already open — a second setup pass, or a replay pressed while the
        // walkthrough is up, must not open two.
        return Ok(());
    }

    tauri::WebviewWindowBuilder::new(
        app,
        ONBOARDING_LABEL,
        tauri::WebviewUrl::App("onboarding.html".into()),
    )
    .title("Atlas — Welcome")
    .inner_size(480.0, 560.0)
    .resizable(false)
    .maximizable(false)
    .minimizable(false)
    .center()
    .focused(true)
    .theme(Some(tauri::Theme::Dark))
    .build()
    .map(|_| ())
    .map_err(|e| format!("unable to open the walkthrough: {e}"))
}

pub const SPLASH_LABEL: &str = "splash";

/// Puts a window on screen without giving it the keyboard. Tauri's `show()`
/// activates a window that was built hidden, whatever `focused(false)` said
/// (tao drops the flag once the window is made).
fn show_without_focus(window: &tauri::WebviewWindow) {
    #[cfg(windows)]
    {
        use windows_sys::Win32::UI::WindowsAndMessaging::{ShowWindow, SW_SHOWNOACTIVATE};
        if let Ok(hwnd) = window.hwnd() {
            // SAFETY: `hwnd` is this app's own window, read from Tauri just now.
            unsafe { ShowWindow(hwnd.0 as _, SW_SHOWNOACTIVATE) };
        }
    }
    #[cfg(not(windows))]
    let _ = window.show();
}

/// The start-up animation (the owner, 2026-12-31). Made HIDDEN and never
/// focused: `splash.js` asks for it to be shown (by its title) only if it has
/// something to play, and closes it when it ends (3 s at its usual speed, 3.6 s at the slowest). Nothing else
/// waits for it: this returns as soon as the window is made, and the page loads
/// on its own. The thread is the net for a page that never runs: the window
/// cannot be left behind.
pub fn show_splash(app: &AppHandle) -> Result<(), String> {
    let window = tauri::WebviewWindowBuilder::new(
        app,
        SPLASH_LABEL,
        tauri::WebviewUrl::App("splash.html".into()),
    )
    .title("Atlas")
    .inner_size(320.0, 320.0)
    .center()
    .resizable(false)
    .maximizable(false)
    .minimizable(false)
    .decorations(false)
    .transparent(true)
    .always_on_top(true)
    .skip_taskbar(true)
    .shadow(false)
    .focused(false)
    .visible(false)
    // Known before the page runs: the watcher that tells the other windows
    // starts later (music.rs).
    .initialization_script(crate::music::energy_script(crate::music::battery_saver()))
    .on_document_title_changed(|window, title| {
        if title == "atlas-splash-show" {
            show_without_focus(&window);
        }
    })
    .build()
    .map_err(|e| format!("unable to open the start-up animation: {e}"))?;
    std::thread::spawn(move || {
        std::thread::sleep(std::time::Duration::from_secs(10));
        let _ = window.close();
    });
    Ok(())
}

pub const WHATS_NEW_LABEL: &str = "whats-new";

/// The "What's new" pop-up after an update (the owner, 2026-12-27). Made
/// HIDDEN: `whats-new-popup.js` asks the PC what changed and shows the window
/// only when there is something it has not shown before, otherwise it closes
/// it again. Nothing here reads or decides anything.
pub fn show_whats_new(app: &AppHandle) -> Result<(), String> {
    let Some(_opening) = claim_open(WHATS_NEW_LABEL) else {
        return Ok(());
    };
    if app.get_webview_window(WHATS_NEW_LABEL).is_some() {
        return Ok(());
    }
    tauri::WebviewWindowBuilder::new(
        app,
        WHATS_NEW_LABEL,
        tauri::WebviewUrl::App("whats-new.html".into()),
    )
    .title("What's new in Atlas")
    .inner_size(460.0, 560.0)
    .min_inner_size(380.0, 400.0)
    .center()
    .visible(false)
    .theme(Some(tauri::Theme::Dark))
    .build()
    .map(|_| ())
    .map_err(|e| format!("unable to open what's new: {e}"))
}

/// Shows the HUD and brings it forward, whatever state it was in.
///
/// Separate from [`toggle_hud`] because the tray's "Show HUD Window" and its
/// approvals row both mean *show it* — a toggle there would hide the window for
/// anyone who clicked while it was already open behind something else.
pub fn show_hud(app: &AppHandle) -> Result<(), String> {
    // Behind the app lock, like the Atlas bar, the Brain and Settings (apps
    // security audit M3). `Ok` while Windows Hello is asked: lock.rs shows
    // the HUD once the owner confirms.
    if !crate::lock::may_open(app, crate::lock::Covered::Hud) {
        return Ok(());
    }
    show_hud_unlocked(app)
}

/// [`show_hud`] without the app lock. Only lock.rs calls this, after Windows
/// Hello confirmed it is the owner.
pub(crate) fn show_hud_unlocked(app: &AppHandle) -> Result<(), String> {
    let window = app
        .get_webview_window(HUD_LABEL)
        .ok_or_else(|| format!("window `{HUD_LABEL}` was not found"))?;
    window
        .show()
        .map_err(|e| format!("unable to show the HUD: {e}"))?;
    // Maximised last time but built hidden: maximised now that it is on
    // screen, never before (window_memory.rs).
    crate::window_memory::finish_showing(&window);
    // A window that was minimised stays minimised on `show`.
    let _ = window.unminimize();
    window
        .set_focus()
        .map_err(|e| format!("unable to focus the HUD: {e}"))
}

/// Brings the HUD on screen **without taking the keyboard**, for an approval
/// that arrived while it was hidden: the owner's ask of 2026-10-17, *"i want
/// an approval card to pull up fully with the option to click approve instead
/// of the jarvis bar appearing"*.
///
/// The gentle shape [`show_quickbar_quietly`] has used for Live answers since
/// 2026-09-28: `show` and no `set_focus`. Whether Windows keeps the focus where
/// it was when a hidden window is shown is Windows' call - that function's own
/// words are "`show` without `set_focus` is the gentlest this API offers" - so
/// this cannot PROMISE the caret stays where it was. It is the gentlest
/// available, and that is said here rather than discovered by the owner
/// mid-sentence.
///
/// Never while App lock is on: the HUD is a covered window then, and raising
/// Windows Hello over an arriving card would interrupt the owner far more than
/// the card is worth. Never moves a HUD that is already on screen.
pub(crate) fn show_hud_quietly(app: &AppHandle) -> Result<(), String> {
    if crate::lock::app_locked(app) {
        return Ok(());
    }
    let window = app
        .get_webview_window(HUD_LABEL)
        .ok_or_else(|| format!("window `{HUD_LABEL}` was not found"))?;
    if window.is_visible().unwrap_or(false) {
        return Ok(());
    }
    window
        .show()
        .map_err(|e| format!("unable to show the HUD: {e}"))?;
    // Maximised last time but built hidden: maximised now that it is on
    // screen, never before (window_memory.rs).
    crate::window_memory::finish_showing(&window);
    // A window that was minimised stays minimised on `show`.
    let _ = window.unminimize();
    Ok(())
}

/// Toggles the HUD window, returning its new visibility.
pub fn toggle_hud(app: &AppHandle) -> Result<bool, String> {
    let window = app
        .get_webview_window(HUD_LABEL)
        .ok_or_else(|| format!("window `{HUD_LABEL}` was not found"))?;

    let visible = window
        .is_visible()
        .map_err(|e| format!("unable to query HUD visibility: {e}"))?;

    if visible {
        window
            .hide()
            .map_err(|e| format!("unable to hide the HUD: {e}"))?;
        Ok(false)
    } else {
        // Through the app lock (apps security audit M3). While Windows Hello
        // is asked the HUD is not shown yet, so this reports it hidden.
        if !crate::lock::may_open(app, crate::lock::Covered::Hud) {
            return Ok(false);
        }
        show_hud_unlocked(app)?;
        Ok(true)
    }
}

// ---------------------------------------------------------------------------
// Desktop widget
// ---------------------------------------------------------------------------

/// Widget geometry and mode, persisted between runs.
///
/// A small JSON file rather than a store plugin: the widget needs four scalars,
/// and everything here is written from Rust, so a plugin would add a dependency
/// and a capability grant to buy nothing.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct WidgetPrefs {
    pub x: Option<f64>,
    pub y: Option<f64>,
    pub expanded: bool,
    /// `true` floats above everything; `false` lets active windows cover it.
    pub always_on_top: bool,
    pub visible: bool,
}

impl Default for WidgetPrefs {
    fn default() -> Self {
        Self {
            x: None,
            y: None,
            expanded: false,
            always_on_top: true,
            visible: true,
        }
    }
}

/// In-memory copy of [`WidgetPrefs`], flushed to disk by the telemetry tick.
///
/// Dragging emits a `Moved` event per mouse move; writing the file on each one
/// would hammer the disk for a value only the next launch reads.
#[derive(Default)]
pub struct WidgetState {
    prefs: Mutex<WidgetPrefs>,
    dirty: AtomicBool,
}

impl WidgetState {
    pub fn snapshot(&self) -> WidgetPrefs {
        self.prefs
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
            .clone()
    }

    /// Applies `edit` to the stored prefs and marks them for the next flush.
    pub fn update(&self, edit: impl FnOnce(&mut WidgetPrefs)) {
        let mut prefs = self
            .prefs
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        edit(&mut prefs);
        self.dirty.store(true, Ordering::Relaxed);
    }

    /// Writes the prefs out if anything changed since the last flush.
    pub fn flush(&self, app: &AppHandle) {
        if !self.dirty.swap(false, Ordering::Relaxed) {
            return;
        }
        let prefs = self.snapshot();
        if let Err(err) = write_widget_prefs(app, &prefs) {
            eprintln!("[jarvis] unable to persist widget prefs: {err}");
        }
    }
}

fn widget_prefs_path(app: &AppHandle) -> Result<PathBuf, String> {
    let dir = app
        .path()
        .app_config_dir()
        .map_err(|e| format!("unable to resolve the app config dir: {e}"))?;
    Ok(dir.join("widget.json"))
}

fn write_widget_prefs(app: &AppHandle, prefs: &WidgetPrefs) -> Result<(), String> {
    let path = widget_prefs_path(app)?;
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| format!("unable to create {}: {e}", parent.display()))?;
    }
    let json = serde_json::to_string_pretty(prefs)
        .map_err(|e| format!("unable to serialize widget prefs: {e}"))?;
    std::fs::write(&path, json).map_err(|e| format!("unable to write {}: {e}", path.display()))
}

/// Loads persisted prefs, falling back to defaults for a missing or corrupt
/// file — a bad `widget.json` must never stop the app from starting.
pub fn load_widget_prefs(app: &AppHandle) -> WidgetPrefs {
    widget_prefs_path(app)
        .ok()
        .and_then(|path| std::fs::read_to_string(path).ok())
        .and_then(|raw| serde_json::from_str::<WidgetPrefs>(&raw).ok())
        .unwrap_or_default()
}

/// True when the point lies inside some monitor's bounds.
///
/// Guards against restoring the widget onto a monitor that has since been
/// unplugged, which would park it somewhere the user cannot reach.
fn position_is_visible(window: &WebviewWindow, x: f64, y: f64) -> bool {
    let Ok(monitors) = window.available_monitors() else {
        return false;
    };
    monitors.iter().any(|monitor| {
        // Physical, on both sides. This used to divide each monitor's physical
        // origin by that monitor's OWN scale factor and compare the results —
        // but Windows has exactly one coordinate space for the virtual screen
        // and it is physical. Dividing per-monitor invents a set of "logical"
        // spaces that overlap or leave gaps on a mixed-DPI desktop, so the
        // guard both rejected positions that were fine and accepted ones that
        // were off-screen.
        let origin = monitor.position();
        let size = monitor.size();
        let (mx, my) = (origin.x as f64, origin.y as f64);
        let (mw, mh) = (size.width as f64, size.height as f64);
        let scale = monitor.scale_factor();
        // The margins are in logical pixels because that is how the widget is
        // sized; scale them to compare against physical bounds.
        x >= mx - 8.0 * scale
            && y >= my - 8.0 * scale
            && x + 48.0 * scale <= mx + mw
            && y + 24.0 * scale <= my + mh
    })
}

/// Restores geometry and mode, and wires the listener that tracks dragging.
pub fn setup_widget(app: &AppHandle, prefs: &WidgetPrefs) -> Result<(), String> {
    let window = app
        .get_webview_window(WIDGET_LABEL)
        .ok_or_else(|| format!("window `{WIDGET_LABEL}` was not found"))?;

    // No Acrylic here: the widget may be starting hidden (and is, unless the
    // owner left it on screen), and the material goes on only with the window -
    // `reveal_widget` below, and `reveal_quickbar` for why a hidden window must
    // not hold one.

    if let (Some(x), Some(y)) = (prefs.x, prefs.y) {
        if position_is_visible(&window, x, y) {
            // Physical, matching what `Moved` reported and what was stored.
            // Restoring through `LogicalPosition` multiplied by whichever
            // monitor the window happened to start on, so a widget parked at
            // physical x=2500 on a 100% secondary display reappeared at x=3750
            // when the app started on a 150% primary.
            let _ = window.set_position(PhysicalPosition::new(x, y));
        } else {
            eprintln!("[jarvis] saved widget position is off-screen; using the default corner");
        }
    }

    let height = if prefs.expanded {
        WIDGET_EXPANDED_HEIGHT
    } else {
        WIDGET_COLLAPSED_HEIGHT
    };
    let _ = window.set_size(LogicalSize::new(WIDGET_WIDTH, height));
    let _ = window.set_always_on_top(prefs.always_on_top);
    if prefs.visible {
        let _ = reveal_widget(&window);
    } else {
        let _ = conceal_widget(&window);
    }

    // Track drags in memory; the telemetry tick flushes them to disk.
    let handle = app.clone();
    window.on_window_event(move |event| match event {
        WindowEvent::Moved(position) => {
            // Stored as physical, which is what this event reports and what the
            // virtual screen is measured in. Converting to "logical" here using
            // the window's current scale factor and converting back on restore
            // using whatever scale factor applied then was a round trip through
            // two different numbers.
            handle.state::<WidgetState>().update(|prefs| {
                prefs.x = Some(position.x as f64);
                prefs.y = Some(position.y as f64);
            });
        }
        WindowEvent::CloseRequested { api, .. } => {
            // The widget is a desktop fixture: closing it hides it, and the
            // choice is remembered.
            api.prevent_close();
            if let Some(widget) = handle.get_webview_window(WIDGET_LABEL) {
                let _ = conceal_widget(&widget);
            }
            handle
                .state::<WidgetState>()
                .update(|prefs| prefs.visible = false);
        }
        _ => {}
    });

    Ok(())
}

/// Grows or collapses the widget.
///
/// `height` lets the frontend pass its own measured content height; without it
/// the two canonical heights are used. Always clamped to the window's declared
/// bounds so a bad measurement cannot produce a 4000px pill.
pub fn resize_widget(app: &AppHandle, expanded: bool, height: Option<f64>) -> Result<(), String> {
    let window = app
        .get_webview_window(WIDGET_LABEL)
        .ok_or_else(|| format!("window `{WIDGET_LABEL}` was not found"))?;

    let target = match height {
        Some(value) if value.is_finite() => value,
        _ if expanded => WIDGET_EXPANDED_HEIGHT,
        _ => WIDGET_COLLAPSED_HEIGHT,
    }
    .clamp(WIDGET_COLLAPSED_HEIGHT, WIDGET_MAX_HEIGHT);

    app.state::<WidgetState>()
        .update(|prefs| prefs.expanded = expanded);

    window
        .set_size(LogicalSize::new(WIDGET_WIDTH, target))
        .map_err(|e| format!("unable to resize the widget: {e}"))?;

    keep_widget_on_screen(&window)
}

/// Pulls the widget back inside the screen after it grows.
///
/// The widget is parked near the right edge, and an approval card makes it
/// taller — and, on a scaled display, physically wider than its logical width
/// suggests. Nothing re-clamped it after the grow, so on the owner's screen
/// (1920x1080 at 150%) a 480x507 physical window at x=1509 ran 69px past the
/// right edge, and `Approve` — the right-most button — was the part clipped off
/// it. The owner reported exactly that, twice, as "there's only a deny button",
/// and both times the pairing card behind it expired unanswered (measured
/// 2026-10-10; docs/ANDROID-PAIRED-AUDIT-2026-10-10.md).
///
/// Physical throughout, for the reason `center_quickbar` above spells out at
/// length: Windows has one coordinate space for the virtual screen and it is
/// physical.
fn keep_widget_on_screen(window: &WebviewWindow) -> Result<(), String> {
    let Some(monitor) = window
        .current_monitor()
        .map_err(|e| format!("unable to query the current monitor: {e}"))?
        .or(window
            .primary_monitor()
            .map_err(|e| format!("unable to query the primary monitor: {e}"))?)
    else {
        return Ok(());
    };

    let size = window
        .outer_size()
        .map_err(|e| format!("unable to read the widget's size: {e}"))?;
    let position = window
        .outer_position()
        .map_err(|e| format!("unable to read the widget's position: {e}"))?;

    let (x, y) = clamp_into(
        (position.x, position.y),
        (size.width, size.height),
        (
            monitor.position().x,
            monitor.position().y,
            monitor.size().width,
            monitor.size().height,
        ),
    );

    if (x, y) != (position.x, position.y) {
        window
            .set_position(PhysicalPosition::new(x, y))
            .map_err(|e| format!("unable to move the widget back on screen: {e}"))?;
    }
    Ok(())
}

/// The arithmetic `keep_widget_on_screen` applies, on its own so it can be
/// tested without a window: a `win`-sized window at `pos` inside `area`
/// (x, y, width, height), moved the smallest distance that puts all of it
/// inside. A window larger than the area is pinned to the area's origin rather
/// than pushed off the far edge.
fn clamp_into(pos: (i32, i32), win: (u32, u32), area: (i32, i32, u32, u32)) -> (i32, i32) {
    let (ax, ay, aw, ah) = area;
    let max_x = (ax + aw as i32 - win.0 as i32).max(ax);
    let max_y = (ay + ah as i32 - win.1 as i32).max(ay);
    (pos.0.clamp(ax, max_x), pos.1.clamp(ay, max_y))
}

/// Switches between floating above everything and sitting behind active windows.
///
/// `false` is the "pin to desktop" mode: the widget stops being topmost, so any
/// focused application covers it. It is not re-parented to the desktop's
/// `WorkerW` — that needs raw Win32 and breaks Acrylic on several builds — so it
/// still surfaces when clicked or Alt+Tabbed past.
pub fn set_widget_always_on_top(app: &AppHandle, always_on_top: bool) -> Result<(), String> {
    let window = app
        .get_webview_window(WIDGET_LABEL)
        .ok_or_else(|| format!("window `{WIDGET_LABEL}` was not found"))?;

    window
        .set_always_on_top(always_on_top)
        .map_err(|e| format!("unable to change the widget's stacking: {e}"))?;
    app.state::<WidgetState>()
        .update(|prefs| prefs.always_on_top = always_on_top);
    Ok(())
}

/// Shows or hides the widget. Returns its new visibility.
pub fn toggle_widget(app: &AppHandle) -> Result<bool, String> {
    let window = app
        .get_webview_window(WIDGET_LABEL)
        .ok_or_else(|| format!("window `{WIDGET_LABEL}` was not found"))?;

    let visible = window
        .is_visible()
        .map_err(|e| format!("unable to query widget visibility: {e}"))?;

    if visible {
        conceal_widget(&window)?;
    } else {
        reveal_widget(&window)?;
        // The widget is configured `focus: false` and `skipTaskbar: true`, so
        // it is not in the Alt+Tab order and nothing ever gave it the keyboard.
        // Every control in it — pin, expand, the two note buttons, Approve and
        // Deny — was mouse-only, including a gate. Focusing it on show makes
        // Alt+Shift+W the way in, and Escape inside the page is the way out.
        //
        // Only on SHOW. Focus-stealing is the reason `focus: false` is there in
        // the first place: a widget that grabbed the caret every time it
        // repainted would be unusable.
        let _ = window.set_focus();
    }

    app.state::<WidgetState>()
        .update(|prefs| prefs.visible = !visible);
    Ok(!visible)
}

/// True when the widget is on screen — the telemetry loop uses this to stay
/// quiet while nobody can see the numbers.
pub fn widget_is_visible(app: &AppHandle) -> bool {
    app.get_webview_window(WIDGET_LABEL)
        .and_then(|w| w.is_visible().ok())
        .unwrap_or(false)
}

// ---------------------------------------------------------------------------
// Floating face ("picture-in-picture" mode)
// ---------------------------------------------------------------------------

/// Label of the minimalist floating face window.
pub const FLOATING_LABEL: &str = "floating";

/// The face sizes this mode offers, in logical pixels, smallest first: a
/// "picture-in-picture" face the owner can make bigger when he is leaning
/// back and smaller when it is in the way. The tray's two "Floating face:
/// bigger / smaller" rows step through them and wrap; the choice is
/// remembered in [`FloatingPrefs::size`].
///
/// All four are square, because the round face never letterboxes inside a
/// rectangular window, and all four keep the face's own picture filling the
/// window (the page is 100% wide), so no measurement or hit-grid constant
/// changes with the size.
pub const FLOATING_SIZES: [f64; 4] = [160.0, 200.0, 240.0, 300.0];

/// Default size, both directions — the round face never letterboxes inside a
/// rectangular window.
///
/// The Widget's own embedded face is 120 CSS px (widget.css `#face-frame`),
/// but it sits inside a 320px card whose header and status row already say
/// what Atlas is doing; here the face is the ONLY thing on screen, so it
/// gets more room — 200 is inside the 160–220 range this feature was scoped
/// to (CLAUDE.md), big enough that the face's own expressions read at a
/// glance from across a desk, small enough that it does not cover whatever
/// the owner is doing behind it.
const FLOATING_SIZE: f64 = 200.0;

/// A stored or requested size snapped to one of [`FLOATING_SIZES`]; anything
/// else (an older `floating.json`, a hand-edited file, `NaN`) falls back to
/// the default. Keeping the prefs file to four known sizes is what makes the
/// tray's cycle predictable and the window stay square.
fn sanitize_floating_size(size: f64) -> f64 {
    FLOATING_SIZES
        .iter()
        .copied()
        .find(|allowed| (size - allowed).abs() < 0.5)
        .unwrap_or(FLOATING_SIZE)
}

/// The next size in the tray's cycle, wrapping at both ends.
fn stepped_floating_size(current: f64, bigger: bool) -> f64 {
    let current = sanitize_floating_size(current);
    let at = FLOATING_SIZES
        .iter()
        .position(|allowed| (current - allowed).abs() < 0.5)
        .unwrap_or(1); // the default, 200, sits at index 1
    let len = FLOATING_SIZES.len();
    let next = if bigger {
        (at + 1) % len
    } else {
        (at + len - 1) % len
    };
    FLOATING_SIZES[next]
}

/// Geometry, size and on/off state, persisted between runs — the same shape
/// as [`WidgetPrefs`] and the same reason: a few scalars, written from Rust,
/// so a plugin would add a dependency and a capability grant to buy nothing.
///
/// `Default` is written out by hand rather than derived: `size` must default
/// to the middle of [`FLOATING_SIZES`], and a derived `f64::default()` is
/// `0.0` — a zero-pixel window on a first run, which is exactly the kind of
/// "looks like it never opened" bug a default exists to prevent.
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct FloatingPrefs {
    pub x: Option<f64>,
    pub y: Option<f64>,
    /// Off by default (this app's house style for anything new). Settings,
    /// the tray and its hotkey all flip this; a restart reopens the window
    /// only if the owner had turned it on and never turned it off.
    pub enabled: bool,
    /// "Click through to what is behind", off by default (2026-10-10, the
    /// integration evaluation): every click on this window goes to whatever
    /// is behind it EXCEPT where the face's own picture is drawn, so the
    /// animal can still be grabbed and moved. Cosmetic, so it applies at
    /// once and asks for no approval card.
    pub click_through: bool,
    /// The face's size in logical pixels; one of [`FLOATING_SIZES`]. A size
    /// is cosmetic like the two switches above, so choosing one asks for no
    /// approval card; it is applied live and remembered.
    pub size: f64,
}

impl Default for FloatingPrefs {
    fn default() -> Self {
        Self {
            x: None,
            y: None,
            enabled: false,
            click_through: false,
            size: FLOATING_SIZE,
        }
    }
}

/// In-memory copy of [`FloatingPrefs`], flushed to disk by the telemetry
/// tick — see [`WidgetState`], which this mirrors exactly.
#[derive(Default)]
pub struct FloatingState {
    prefs: Mutex<FloatingPrefs>,
    dirty: AtomicBool,
    /// Where the floating face's own page last said its picture is drawn
    /// (see [`note_floating_hit_mask`]). `None` until it has said once, and
    /// `None` again if it ever says it cannot — both keep every click on the
    /// window, which is the safe way round.
    hit_mask: Mutex<Option<Vec<bool>>>,
    /// The last few spots hangout.rs walked it to, and when the owner last
    /// moved it themselves: a move to any other spot is theirs.
    walked: Mutex<std::collections::VecDeque<(i32, i32)>>,
    owner_moved: Mutex<Option<std::time::Instant>>,
}

impl FloatingState {
    /// hangout.rs is about to move it here.
    pub fn walked_to(&self, x: i32, y: i32) {
        let mut spots = self.walked.lock().unwrap_or_else(|p| p.into_inner());
        spots.push_back((x, y));
        while spots.len() > 40 {
            spots.pop_front();
        }
    }

    fn was_walked_to(&self, x: i32, y: i32) -> bool {
        self.walked
            .lock()
            .unwrap_or_else(|p| p.into_inner())
            .contains(&(x, y))
    }

    pub fn moved_by_owner_within(&self, time: Duration) -> bool {
        self.owner_moved
            .lock()
            .unwrap_or_else(|p| p.into_inner())
            .is_some_and(|at| at.elapsed() < time)
    }

    pub fn snapshot(&self) -> FloatingPrefs {
        self.prefs
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
            .clone()
    }

    pub fn update(&self, edit: impl FnOnce(&mut FloatingPrefs)) {
        let mut prefs = self
            .prefs
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        edit(&mut prefs);
        self.dirty.store(true, Ordering::Relaxed);
    }

    pub fn flush(&self, app: &AppHandle) {
        if !self.dirty.swap(false, Ordering::Relaxed) {
            return;
        }
        let prefs = self.snapshot();
        if let Err(err) = write_floating_prefs(app, &prefs) {
            eprintln!("[jarvis] unable to persist floating face prefs: {err}");
        }
    }

    /// The face's own picture, as last measured, or `None` when there is not
    /// one to go on.
    fn hit_mask(&self) -> Option<Vec<bool>> {
        self.hit_mask
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
            .clone()
    }

    fn set_hit_mask(&self, cells: Option<Vec<bool>>) {
        *self
            .hit_mask
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner()) = cells;
    }
}

fn floating_prefs_path(app: &AppHandle) -> Result<PathBuf, String> {
    let dir = app
        .path()
        .app_config_dir()
        .map_err(|e| format!("unable to resolve the app config dir: {e}"))?;
    Ok(dir.join("floating.json"))
}

fn write_floating_prefs(app: &AppHandle, prefs: &FloatingPrefs) -> Result<(), String> {
    let path = floating_prefs_path(app)?;
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent)
            .map_err(|e| format!("unable to create {}: {e}", parent.display()))?;
    }
    let json = serde_json::to_string_pretty(prefs)
        .map_err(|e| format!("unable to serialize floating face prefs: {e}"))?;
    std::fs::write(&path, json).map_err(|e| format!("unable to write {}: {e}", path.display()))
}

/// Loads persisted prefs, falling back to defaults (off, no position) for a
/// missing or corrupt file — a bad `floating.json` must never stop the app
/// from starting.
pub fn load_floating_prefs(app: &AppHandle) -> FloatingPrefs {
    floating_prefs_path(app)
        .ok()
        .and_then(|path| std::fs::read_to_string(path).ok())
        .and_then(|raw| serde_json::from_str::<FloatingPrefs>(&raw).ok())
        .unwrap_or_default()
}

/// Picks the monitor a floating window belongs on: the one it overlaps most,
/// or — when it overlaps none — the one whose centre is nearest.
///
/// The floating face can be placed from a SAVED spot that no monitor contains
/// any more (a monitor was unplugged, or the saved x/y came from a mixed-DPI
/// desktop), and `current_monitor()` on a hidden window answers whichever
/// monitor it happened to be built on rather than the owner's. This is the
/// arithmetic that replaces both guesses.
fn monitor_for_rect(monitors: &[(i32, i32, u32, u32)], win: (i32, i32, u32, u32)) -> Option<usize> {
    let (wx, wy, ww, wh) = win;
    let mut best: Option<(usize, i64, i64)> = None; // index, overlap, centre distance
    for (index, &(mx, my, mw, mh)) in monitors.iter().enumerate() {
        let left = wx.max(mx);
        let top = wy.max(my);
        let right = (wx + ww as i32).min(mx + mw as i32);
        let bottom = (wy + wh as i32).min(my + mh as i32);
        let overlap = (right - left).max(0) as i64 * (bottom - top).max(0) as i64;
        let dx = (wx + (ww as i32) / 2) - (mx + (mw as i32) / 2);
        let dy = (wy + (wh as i32) / 2) - (my + (mh as i32) / 2);
        let distance = (dx as i64).abs().pow(2) + (dy as i64).abs().pow(2);
        let better = match best {
            None => true,
            Some((_, best_overlap, best_distance)) => {
                overlap > best_overlap || (overlap == best_overlap && distance < best_distance)
            }
        };
        if better {
            best = Some((index, overlap, distance));
        }
    }
    best.map(|(index, _, _)| index)
}

/// Puts the floating face where the owner will see it, and never where he
/// cannot reach it.
///
/// With a saved spot: the window is clamped fully inside the monitor it
/// overlaps most, so a monitor that has been unplugged — or a saved physical
/// position from a mixed-DPI desktop — cannot leave part of the face
/// off-screen (the same class of defect `keep_widget_on_screen` fixed for the
/// Widget on 2026-10-10). With no saved spot: the face opens centred on the
/// monitor under the CURSOR, the one the owner is looking at, rather than
/// always on the primary display, which is the wrong screen the moment a
/// second monitor is in use. Physical throughout, the one coordinate space
/// Windows has (see `center_quickbar`'s note).
fn place_floating(window: &WebviewWindow, saved: Option<(f64, f64)>) -> Result<(), String> {
    let monitors: Vec<(i32, i32, u32, u32)> = window
        .available_monitors()
        .map_err(|e| format!("unable to list the monitors: {e}"))?
        .iter()
        .map(|m| {
            (
                m.position().x,
                m.position().y,
                m.size().width,
                m.size().height,
            )
        })
        .collect();
    if monitors.is_empty() {
        // Headless or a very unusual session: leave the builder's own centre.
        return Ok(());
    }
    let size = window
        .outer_size()
        .map(|s| (s.width, s.height))
        .unwrap_or((FLOATING_SIZE as u32, FLOATING_SIZE as u32));
    let (x, y) = match saved {
        Some((sx, sy)) => (sx.round() as i32, sy.round() as i32),
        None => {
            let monitor = window
                .cursor_position()
                .ok()
                .and_then(|c| window.monitor_from_point(c.x, c.y).ok().flatten())
                .or_else(|| window.current_monitor().ok().flatten())
                .or_else(|| window.primary_monitor().ok().flatten());
            let (mx, my, mw, mh) = monitor
                .map(|m| {
                    (
                        m.position().x,
                        m.position().y,
                        m.size().width,
                        m.size().height,
                    )
                })
                .unwrap_or(monitors[0]);
            (
                mx + (mw.saturating_sub(size.0) / 2) as i32,
                my + (mh.saturating_sub(size.1) / 2) as i32,
            )
        }
    };
    let area = monitor_for_rect(&monitors, (x, y, size.0, size.1))
        .map(|index| monitors[index])
        .unwrap_or(monitors[0]);
    let (cx, cy) = clamp_into((x, y), size, area);
    window
        .set_position(PhysicalPosition::new(cx, cy))
        .map_err(|e| format!("unable to place the floating face: {e}"))
}

/// Sets the floating face's size (one of [`FLOATING_SIZES`]), remembers it,
/// and resizes the window if it is open — then pulls it back on screen,
/// because a bigger face near an edge is how a window gets clipped. The
/// choice is cosmetic like the click-through switch, so it applies at once
/// and asks for no approval card.
pub fn set_floating_size(app: &AppHandle, size: f64) -> Result<f64, String> {
    let size = sanitize_floating_size(size);
    app.state::<FloatingState>()
        .update(|prefs| prefs.size = size);
    if let Some(window) = app.get_webview_window(FLOATING_LABEL) {
        if window.is_visible().unwrap_or(false) {
            window
                .set_size(LogicalSize::new(size, size))
                .map_err(|e| format!("unable to resize the floating face: {e}"))?;
            let before = window
                .outer_position()
                .ok()
                .map(|p| (p.x as f64, p.y as f64));
            place_floating(&window, before)?;
        }
    }
    Ok(size)
}

/// Steps the floating face one size bigger (`true`) or smaller (`false`)
/// through [`FLOATING_SIZES`], wrapping at both ends. Returns the new size.
pub fn step_floating_size(app: &AppHandle, bigger: bool) -> Result<f64, String> {
    let current = app.state::<FloatingState>().snapshot().size;
    set_floating_size(app, stepped_floating_size(current, bigger))
}

/// Opens the floating face — the picture-in-picture-style mode: just
/// Atlas's animated face, voice-only, no title bar, no resize handles, no
/// text box — or brings it forward if it is already open. Built on demand,
/// like Faces, Settings and the Brain: most sessions never turn this on, so
/// a hidden webview living for the run of the app would be pure cost.
///
/// NOT behind the app lock (contrast [`show_quickbar`], [`show_brain`],
/// [`show_settings`], [`show_hud`]): it shows nothing the tray icon does
/// not already show to anyone at the keyboard — which of the states in
/// `jarvis-visual-spec.json` Atlas is in — never a word of text, a memory
/// or a chat. lock.rs's own reasoning for leaving the widget uncovered
/// ("the widget stays on the desktop... Deny still works from the widget")
/// applies here even more directly: this window carries strictly less
/// information than the widget's status row.
///
/// The URL is `floating.html` — a small new page, not `faces.html` itself.
/// It embeds the SAME `faces.html?mode=display&feed=parent` frame the
/// Widget's tray already runs, driven by postMessage exactly the way
/// `widget.js`'s `postFace` drives it (`floating.js` mirrors that
/// function). `faces.html` is deliberately NOT loaded as this window's own
/// page: its own capability (`capabilities/faces.json`) holds no event or
/// approval-queue permission at all — "it is the largest body of
/// third-party-shaped drawing code in the app" — and loading it directly
/// here would mean either leaving this window's face frozen (no
/// permission to read live state) or handing that permission to the one
/// file this app keeps free of it. `floating.html` holds the read-only
/// permission instead (`capabilities/floating.json`) and hands the frame
/// only a state id and the appearance document, never the queue itself.
pub fn show_floating(app: &AppHandle) -> Result<(), String> {
    let Some(_opening) = claim_open(FLOATING_LABEL) else {
        return Ok(());
    };
    if let Some(window) = app.get_webview_window(FLOATING_LABEL) {
        return window
            .show()
            .map_err(|e| format!("unable to show the floating face: {e}"));
    }

    let prefs = load_floating_prefs(app);

    // Built hidden at the remembered size and centred first, then placed on
    // the monitor it belongs to (a saved spot, clamped; else under the
    // cursor), then shown — the same order `setup_widget` uses, so there is
    // never a visible flash-then-jump on a mixed-DPI desktop.
    let window = tauri::WebviewWindowBuilder::new(
        app,
        FLOATING_LABEL,
        tauri::WebviewUrl::App("floating.html".into()),
    )
    .title("Atlas")
    .inner_size(prefs.size, prefs.size)
    .resizable(false)
    .maximizable(false)
    .minimizable(false)
    .decorations(false)
    .transparent(true)
    // A TRANSPARENT WINDOW MUST SAY SO IN ITS BACKGROUND, OR THE PLATFORM SAYS
    // IT IN GREY (2026-10-11).
    //
    // The owner reported two flat grey boxes that vanish when Atlas exits and
    // return when it starts. `rgb(84,84,84)` appears NOWHERE in this repository
    // - the only hit is the comment in `tools/find-flat-regions.ps1` about this
    // very defect - so it is a platform/WebView2 default, not a colour anybody
    // chose. This window is `transparent(true)` and, until now, set no
    // background at all, so a frame that had not painted showed that default.
    //
    // `Color(0,0,0,0)` is the only value that keeps this window's own promise:
    // the desktop shows THROUGH it. An opaque value - the theme colour
    // included - would trade a grey rectangle for a solid one, which is worse
    // than the bug.
    //
    // This is also the surface `WindowFromPoint` cannot see: the click-through
    // loop below calls `set_ignore_cursor_events(true)` whenever the pointer is
    // away, which puts `WS_EX_TRANSPARENT` on it, and that API skips such
    // windows by design. That is why the colour tool named whatever was
    // underneath it.
    .background_color(tauri::window::Color(0, 0, 0, 0))
    .always_on_top(true)
    .skip_taskbar(true)
    .shadow(false)
    // Voice-only, no controls: this window must never take the keyboard,
    // the way the widget only ever does on an explicit show (see
    // `toggle_widget`'s own comment) — here it never does, because there is
    // nothing in it to type into or click a button on.
    .focused(false)
    .visible(false)
    .center()
    .theme(Some(tauri::Theme::Dark))
    .build()
    .map_err(|e| format!("unable to open the floating face: {e}"))?;

    if let Err(err) = place_floating(&window, prefs.x.zip(prefs.y)) {
        eprintln!("[jarvis] unable to place the floating face: {err}");
    }

    attach_floating_listeners(app, &window);

    // The floating face is off by default but can be switched on from the tray
    // or Settings at any moment - including while the app is locked, when it
    // stays visible (it is the face, not Atlas's words). It must therefore
    // never be exposed for even the few seconds before the watch's next look
    // (`lock::sweep`, which knows which windows a capture must not show).
    crate::lock::sweep(app);

    // Clicks pass through this window except over the animal, if the owner
    // has asked for that (windows.rs's own note above explains the hit test).
    // Started here rather than in `setup` so the watcher exists exactly while
    // the window does; it does nothing at all until the setting is on.
    start_floating_hit_watch(app);

    window
        .show()
        .map_err(|e| format!("unable to show the floating face: {e}"))
}

/// Tracks dragging (persisted by the telemetry tick, same as the widget) and
/// turns a close request into a hide — there is no titlebar and so no close
/// button, but a future script calling `window.close()` must still leave
/// the process exactly as every other window in this app does.
fn attach_floating_listeners(app: &AppHandle, window: &WebviewWindow) {
    let handle = app.clone();
    window.on_window_event(move |event| match event {
        // A walk of its own (hangout.rs) is not a spot to remember.
        WindowEvent::Moved(position)
            if handle
                .state::<FloatingState>()
                .was_walked_to(position.x, position.y) => {}
        WindowEvent::Moved(position) => {
            *handle
                .state::<FloatingState>()
                .owner_moved
                .lock()
                .unwrap_or_else(|p| p.into_inner()) = Some(std::time::Instant::now());
            handle.state::<FloatingState>().update(|prefs| {
                prefs.x = Some(position.x as f64);
                prefs.y = Some(position.y as f64);
            });
        }
        WindowEvent::CloseRequested { api, .. } => {
            api.prevent_close();
            if let Some(floating) = handle.get_webview_window(FLOATING_LABEL) {
                let _ = floating.hide();
            }
            handle
                .state::<FloatingState>()
                .update(|prefs| prefs.enabled = false);
            crate::hangout::by_hand(false);
            // So Settings' own checkbox repaints (bug audit 2026-09-27,
            // finding #5) - this path turns the face off without going
            // through `set_floating` or `toggle_floating` at all.
            crate::emit_all(&handle, crate::events::FLOATING_CHANGED, false);
        }
        _ => {}
    });
}

/// Hides the floating face.
pub fn hide_floating(app: &AppHandle) -> Result<(), String> {
    let window = app
        .get_webview_window(FLOATING_LABEL)
        .ok_or_else(|| format!("window `{FLOATING_LABEL}` was not found"))?;
    window
        .hide()
        .map_err(|e| format!("unable to hide the floating face: {e}"))
}

/// Toggles the floating face and persists the new on/off state. Returns its
/// new visibility.
pub fn toggle_floating(app: &AppHandle) -> Result<bool, String> {
    let visible = floating_is_open(app);
    if visible {
        hide_floating(app)?;
    } else {
        show_floating(app)?;
    }
    app.state::<FloatingState>()
        .update(|prefs| prefs.enabled = !visible);
    crate::hangout::by_hand(!visible);
    // So Settings' own checkbox repaints (bug audit 2026-09-27, finding #5).
    crate::emit_all(app, crate::events::FLOATING_CHANGED, !visible);
    Ok(!visible)
}

/// True when the floating face is on screen.
pub fn floating_is_open(app: &AppHandle) -> bool {
    app.get_webview_window(FLOATING_LABEL)
        .and_then(|w| w.is_visible().ok())
        .unwrap_or(false)
}

// ---------------------------------------------------------------------------
// Click-through ("pass my clicks on, except over the animal")
// ---------------------------------------------------------------------------

// WHICH TAURI CALL, AND WHY.
//
// Tauri 2.11.6 offers one thing that makes a whole window transparent to the
// pointer and nothing finer: `WebviewWindow::set_ignore_cursor_events(bool)`
// (its own `window/mod.rs:2224`, and the same method on `WebviewWindow`,
// `webview/webview_window.rs:2132`). On Windows it puts `WS_EX_TRANSPARENT`
// on the window, so the click goes to whatever is behind - all of it or none
// of it. There is no per-pixel form of it in this version, and no
// `hit_test`-shaped method beside it.
//
// So the finer question - "is the pointer on the animal?" - is answered HERE,
// by watching the pointer and flipping that one switch. The pointer's screen
// position comes from `WebviewWindow::cursor_position()`
// (`webview/webview_window.rs:1906`), which is a plain "where is the mouse
// now" query: it keeps answering while this window is ignoring the cursor,
// which is the whole reason it can be used to decide when to stop ignoring
// it. `inner_position()` and `inner_size()` give the window's own rectangle
// in the same physical pixels, so the pointer can be turned into a fraction
// of the window with no DPI arithmetic of our own.
//
// WHERE THE ANIMAL IS comes from the face's own page, not from geometry
// guessed at here: `floating.js` has the picture in front of it, so it
// samples its own drawing into a [`FLOATING_HIT_GRID`]-square grid of
// "something is drawn in this cell" and hands it over through the one command
// `commands::note_floating_hit_mask` (a command, not an event:
// `core:event:allow-emit` is forbidden to every window, apps security audit
// M1). Guessing instead - a circle round the middle - would be wrong for a
// real animal: measured with the real shader on 2026-10-10, every one of the
// five faces reaches the very edge of its square in some pose (the panda's
// tail, the monkey's vine, the owl's branch), so any circle small enough to
// let clicks past the animal would also have cut a limb off.

/// Cells a side in the grid the floating face measures its own picture on.
///
/// 32 is a compromise, not a measurement: at 200 px a side each cell is
/// about 6 px, fine enough that the outline of an animal reads and coarse
/// enough that the whole grid is 1,024 characters on the wire. The page
/// dilates the grid by one cell before sending it (see `floating.js`), so an
/// edge that falls between two cells still counts as the animal.
pub const FLOATING_HIT_GRID: usize = 32;

/// How often the pointer is looked at while click-through is on. 16 ms is
/// about a 60 Hz display's frame: a click that lands on the animal is one
/// frame from being treated as one.
const FLOATING_HIT_POLL: Duration = Duration::from_millis(16);

/// How often it is looked at the rest of the time. Nothing needs doing then
/// (the window takes every click), but the switch can be turned on from
/// Settings at any moment and must take effect at once - so this is short
/// enough to feel immediate and long enough not to spin a core for a
/// window the owner may never turn the setting on for.
const FLOATING_HIT_IDLE: Duration = Duration::from_millis(40);

/// Starts the pointer watcher for the floating face, once per run.
///
/// Called from [`show_floating`], so it exists exactly while the window does.
/// The thread ends by itself the moment the window is gone.
fn start_floating_hit_watch(app: &AppHandle) {
    static STARTED: AtomicBool = AtomicBool::new(false);
    if STARTED.swap(true, Ordering::SeqCst) {
        return;
    }
    let handle = app.clone();
    std::thread::spawn(move || {
        // What this thread last told the window. Kept so a pointer resting
        // still does not call into the window sixty times a second, and so a
        // failing call is logged once rather than on every tick.
        let mut applied: Option<bool> = None;
        let mut complained = false;
        loop {
            let Some(window) = handle.get_webview_window(FLOATING_LABEL) else {
                // Closed for good: nothing left to watch, and never a second
                // watcher (STARTED is one-way), so simply stop.
                return;
            };
            let visible = window.is_visible().unwrap_or(false);
            let click_through = visible && handle.state::<FloatingState>().snapshot().click_through;
            // TRUE means "ignore the cursor", i.e. clicks pass through.
            let ignore = if click_through {
                // `None` - the face has not said where it is drawn, or the
                // pointer or the window's own rectangle could not be read -
                // leaves the window taking every click. The house rule for
                // this feature is that the animal must never become
                // unclickable, so every doubt goes that way.
                pointer_over_face(&window, &handle)
                    .map(|over| !over)
                    .unwrap_or(false)
            } else {
                false
            };
            if applied != Some(ignore) {
                match window.set_ignore_cursor_events(ignore) {
                    Ok(()) => {
                        applied = Some(ignore);
                        complained = false;
                    }
                    Err(err) => {
                        if !complained {
                            eprintln!(
                                "[jarvis] the floating face could not change its click-through: {err}"
                            );
                            complained = true;
                        }
                    }
                }
            }
            std::thread::sleep(if click_through {
                FLOATING_HIT_POLL
            } else {
                FLOATING_HIT_IDLE
            });
        }
    });
}

/// Whether the pointer is over the face's own drawing, or `None` when that
/// cannot be decided (no grid yet, a pointer or a window rectangle that
/// could not be read) - which the caller treats as "let the window have the
/// click", never as "pass it on".
fn pointer_over_face(window: &WebviewWindow, app: &AppHandle) -> Option<bool> {
    let mask = app.state::<FloatingState>().hit_mask()?;
    if mask.len() != FLOATING_HIT_GRID * FLOATING_HIT_GRID {
        return None;
    }
    let cursor = window.cursor_position().ok()?;
    let origin = window.inner_position().ok()?;
    let size = window.inner_size().ok()?;
    if size.width == 0 || size.height == 0 {
        return None;
    }
    let fx = (cursor.x - origin.x as f64) / size.width as f64;
    let fy = (cursor.y - origin.y as f64) / size.height as f64;
    if !(0.0..1.0).contains(&fx) || !(0.0..1.0).contains(&fy) {
        // Off the window's own rectangle: nothing to hit. This is decided
        // from the pointer's real position rather than from the window
        // receiving a move event, which it never does while it is ignoring
        // the cursor - so there is no way for the pointer to be "stuck" on
        // the animal and leave the window swallowing clicks beside it.
        return Some(false);
    }
    let gx = ((fx * FLOATING_HIT_GRID as f64) as usize).min(FLOATING_HIT_GRID - 1);
    let gy = ((fy * FLOATING_HIT_GRID as f64) as usize).min(FLOATING_HIT_GRID - 1);
    Some(mask[gy * FLOATING_HIT_GRID + gx])
}

/// The floating face's own page reporting where its picture is drawn.
///
/// `grid` is one character per cell, left to right and top to bottom, `1` for
/// a cell the face is drawn in. Anything else - a grid of the wrong length, or
/// the empty string the page sends when it cannot measure itself - clears the
/// grid, and a window with no grid takes every click (see
/// [`start_floating_hit_watch`]).
pub fn note_floating_hit_mask(app: &AppHandle, grid: &str) {
    app.state::<FloatingState>()
        .set_hit_mask(parse_hit_mask(grid));
}

/// The command's own argument, read into cells - or `None` for anything that
/// is not exactly one grid.
fn parse_hit_mask(grid: &str) -> Option<Vec<bool>> {
    (grid.len() == FLOATING_HIT_GRID * FLOATING_HIT_GRID)
        .then(|| grid.bytes().map(|b| b == b'1').collect())
}

// One test module for the whole file, which is also why it is not called
// `floating_hit_tests` any more: it holds `clamp_into`'s tests too. A file may
// have only one `mod tests` - two of them is E0428, `the name is defined
// multiple times`, and that broke every test target on 2026-10-10 twice in one
// afternoon: first when two changes each added a module, then again when the two
// separate fixes for it were merged and kept both copies of these four tests.
#[cfg(test)]
mod stray_bar_tests {
    use super::*;

    #[test]
    fn a_bar_nobody_asked_for_or_could_dismiss_is_hidden() {
        let old = UNTOUCHED_BAR_LIMIT;
        let new = Duration::from_secs(1);
        // Not asked for: at once, whatever else is true.
        assert!(stray_bar(false, true, true, 500.0, new).is_some());
        // Asked for, but Windows never gave it the keyboard.
        assert!(stray_bar(true, false, false, 107.0, old).is_some());
        assert!(stray_bar(true, false, false, 107.0, new).is_none());
        // In use, pinned, or holding an answer or a card: left alone.
        assert!(stray_bar(true, false, true, 107.0, old).is_none());
        assert!(stray_bar(true, true, false, 107.0, old).is_none());
        assert!(stray_bar(true, false, false, 300.0, old).is_none());
    }
}

#[cfg(test)]
mod tests {
    #[test]
    fn a_parked_bar_is_told_from_one_on_a_screen() {
        assert!(super::is_parked(super::PARKED_AT));
        // A screen to the left of or above the main one has negative numbers.
        assert!(!super::is_parked(-7680));
        assert!(!super::is_parked(0));
    }

    #[test]
    fn the_quickbar_fits_a_small_zoomed_screen() {
        // 1366x768 at 200%: 683 wide and 364 tall in logical pixels.
        let (w, h, y) = super::fit_quickbar(720.0, 175.0, (0.0, 728.0), 1366.0, 2.0);
        assert_eq!((w, h, y), (683.0, 364.0, 0.0));
        // Room to spare: nothing changes.
        let (w, h, y) = super::fit_quickbar(300.0, 250.0, (0.0, 1040.0), 1920.0, 1.0);
        assert_eq!((w, h, y), (750.0, 300.0, 250.0));
    }

    use super::*;

    #[test]
    fn a_widget_grown_past_the_edge_is_pulled_back() {
        // 2026-10-10, the owner's screen: a 480x507 physical widget at
        // x=1509,y=744 on a 1920x1080 monitor. Both edges were over.
        assert_eq!(
            clamp_into((1509, 744), (480, 507), (0, 0, 1920, 1080)),
            (1440, 573)
        );
    }

    #[test]
    fn a_widget_already_inside_is_left_exactly_where_it_is() {
        assert_eq!(
            clamp_into((100, 100), (320, 220), (0, 0, 1920, 1080)),
            (100, 100)
        );
    }

    #[test]
    fn a_monitor_to_the_left_of_the_primary_is_respected() {
        // Windows' virtual screen starts at the left-most monitor, so a widget
        // on a monitor at x=-1920 must not be dragged to 0...
        assert_eq!(
            clamp_into((-1900, 100), (320, 220), (-1920, 0, 1920, 1080)),
            (-1900, 100)
        );
        // ...and one hanging off its left edge comes back to it.
        assert_eq!(
            clamp_into((-2000, 100), (320, 220), (-1920, 0, 1920, 1080)),
            (-1920, 100)
        );
    }

    #[test]
    fn a_window_bigger_than_the_screen_is_pinned_to_its_origin() {
        assert_eq!(
            clamp_into((50, 50), (3000, 2000), (0, 0, 1920, 1080)),
            (0, 0)
        );
    }

    // ---- the floating face's size and placement (2026-10-30) -------------

    #[test]
    fn the_floating_face_size_cycle_wraps_both_ways() {
        assert_eq!(stepped_floating_size(200.0, true), 240.0);
        assert_eq!(stepped_floating_size(240.0, true), 300.0);
        assert_eq!(stepped_floating_size(300.0, true), FLOATING_SIZES[0]);
        assert_eq!(stepped_floating_size(160.0, false), FLOATING_SIZES[3]);
        assert_eq!(stepped_floating_size(200.0, false), 160.0);
        // A stored size that is not one of the four steps from the default,
        // rather than from nowhere: the tray must never dead-end.
        assert_eq!(stepped_floating_size(0.0, true), 240.0);
    }

    #[test]
    fn only_the_four_offered_face_sizes_are_kept_and_the_default_is_200() {
        for size in FLOATING_SIZES {
            assert_eq!(sanitize_floating_size(size), size, "{size} was not kept");
        }
        for bad in [0.0, 120.0, 200.4, -50.0, f64::NAN, f64::INFINITY] {
            assert_eq!(
                sanitize_floating_size(bad),
                FLOATING_SIZE,
                "{bad} was kept instead of falling back"
            );
        }
        // A missing/older floating.json must give a real, visible window —
        // never a zero-pixel one (the reason Default is hand-written).
        let fresh = FloatingPrefs::default();
        assert_eq!(fresh.size, FLOATING_SIZE);
        assert!(!fresh.enabled);
        assert!(!fresh.click_through);
        assert_eq!(fresh.x, None);
        assert_eq!(fresh.y, None);
    }

    #[test]
    fn a_face_saved_near_an_edge_is_pulled_fully_back_on_screen() {
        let monitors = [(0, 0, 1920, 1080), (1920, 0, 2560, 1440)];
        // Saved on the second screen, 20px past its right edge.
        let index = monitor_for_rect(&monitors, (4300, 100, 200, 200));
        assert_eq!(index, Some(1));
        assert_eq!(
            clamp_into((4300, 100), (200, 200), monitors[index.unwrap()]),
            (4280, 100)
        );
        // Saved from a monitor that has since been unplugged: the nearest
        // monitor is chosen and the face is clamped inside it.
        let index = monitor_for_rect(&monitors, (-400, -300, 200, 200));
        assert_eq!(index, Some(0));
        assert_eq!(
            clamp_into((-400, -300), (200, 200), monitors[index.unwrap()]),
            (0, 0)
        );
    }

    #[test]
    fn a_face_straddling_the_seam_belongs_to_the_monitor_it_covers_most() {
        let monitors = [(0, 0, 1920, 1080), (1920, 0, 1920, 1080)];
        // 120px on the left screen, 80px on the right.
        assert_eq!(monitor_for_rect(&monitors, (1800, 100, 200, 200)), Some(0));
        // 70px on the left, 130px on the right.
        assert_eq!(monitor_for_rect(&monitors, (1850, 100, 200, 200)), Some(1));
        // No overlap at all: the nearest monitor by centre.
        assert_eq!(monitor_for_rect(&monitors, (5000, 5000, 200, 200)), Some(1));
    }

    /// A grid of `n` cells, all background except the ones named (row, col).
    fn grid_with(drawn: &[(usize, usize)]) -> String {
        let mut cells = vec!['0'; FLOATING_HIT_GRID * FLOATING_HIT_GRID];
        for (row, col) in drawn {
            cells[row * FLOATING_HIT_GRID + col] = '1';
        }
        cells.into_iter().collect()
    }

    /// The page's grid is the only thing that says where the animal is, so a
    /// grid that is not exactly one is refused rather than half-believed: a
    /// grid of the wrong length would be read as a different geometry, and
    /// the empty string the page sends when it cannot measure itself must
    /// leave the window taking every click.
    #[test]
    fn only_exactly_one_grid_is_a_grid() {
        let full = FLOATING_HIT_GRID * FLOATING_HIT_GRID;
        assert!(parse_hit_mask(&grid_with(&[])).is_some());
        for bad in [
            String::new(),
            "1".repeat(full - 1),
            "0".repeat(full + 1),
            "1".repeat(FLOATING_HIT_GRID),
            "not a grid at all".repeat(100),
        ] {
            assert!(
                parse_hit_mask(&bad).is_none(),
                "accepted a grid of {} cells",
                bad.len()
            );
        }
    }

    /// `1` is the animal and every other character is not, and a cell is
    /// found by row and column the way the page wrote it: left to right,
    /// top to bottom.
    #[test]
    fn a_grid_reads_left_to_right_top_to_bottom() {
        let cells = parse_hit_mask(&grid_with(&[
            (0, 0),
            (3, 5),
            (FLOATING_HIT_GRID - 1, FLOATING_HIT_GRID - 1),
        ]))
        .expect("a full grid");
        assert_eq!(cells.len(), FLOATING_HIT_GRID * FLOATING_HIT_GRID);
        assert!(cells[0]);
        assert!(cells[3 * FLOATING_HIT_GRID + 5]);
        assert!(cells[FLOATING_HIT_GRID * FLOATING_HIT_GRID - 1]);
        assert_eq!(cells.iter().filter(|on| **on).count(), 3);
        assert!(!cells[FLOATING_HIT_GRID - 1]);
    }

    /// The house rule this feature is built around: a face that has not said
    /// where it is drawn is never "click through" - the window keeps taking
    /// every click, so the animal can never become unclickable.
    #[test]
    fn there_is_no_mask_until_the_page_sends_one() {
        let state = FloatingState::default();
        assert!(state.hit_mask().is_none());
        state.set_hit_mask(Some(vec![true; 4]));
        assert_eq!(state.hit_mask().map(|m| m.len()), Some(4));
        state.set_hit_mask(None);
        assert!(state.hit_mask().is_none());
    }

    /// Off by default, like every cosmetic switch in this app, and a
    /// `floating.json` written before this setting existed reads as off
    /// rather than failing to load.
    #[test]
    fn click_through_is_off_by_default_and_an_old_file_still_loads() {
        assert!(!FloatingPrefs::default().click_through);
        let old: FloatingPrefs =
            serde_json::from_str(r#"{"x":10.0,"y":20.0,"enabled":true}"#).expect("an old file");
        assert!(old.enabled);
        assert!(!old.click_through);
        let round = serde_json::to_string(&FloatingPrefs {
            click_through: true,
            ..Default::default()
        })
        .expect("serialisable");
        assert!(round.contains("\"clickThrough\":true"), "{round}");
    }

    /// The Updates place is a name this app really has, and only a name it has
    /// is one: the list is short and closed, so a typo from any surface that
    /// asks for it cannot open an arbitrary fragment of the page (the owner's
    /// report of 2026-10-27 - the tray's row then used to open plain Settings).
    #[test]
    fn only_a_named_place_is_a_place_in_settings() {
        assert_eq!(
            settings_place("updates").expect("updates is a place"),
            "updates"
        );
        // Wave B: the HUD's "Finish now" and the tray's "Setup unfinished" row
        // open the Personalize Atlas card by name. The id is the card's own,
        // which `the_settings_place_event_is_one_name_in_both_languages` below
        // checks the page really holds.
        assert_eq!(
            settings_place("personalize-jarvis").expect("the quiz is a place"),
            "personalize-jarvis"
        );
        for bad in [
            "",
            "settings",
            "Updates",
            "updates#more",
            "../updates",
            "rare",
            "Personalize Atlas",
            "personalize_jarvis",
            "personalize",
            "setup-questionnaire",
        ] {
            assert!(settings_place(bad).is_err(), "accepted `{bad}` as a place");
        }
        assert!(SETTINGS_PLACES.contains(&"updates"));
        assert!(SETTINGS_PLACES.contains(&"personalize-jarvis"));
    }

    /// Two spellings, one event: Rust emits this name and the page listens for
    /// it. A rename on one side alone would leave the tray opening Settings at
    /// the top while every test here still passed - and the page has to hold a
    /// card with that id, or the place scrolls nowhere.
    ///
    /// The `settings.html#updates` URL itself is a literal beside the builder
    /// (see `show_settings_unlocked`), and `tools/check_invoke_grants.py` reads
    /// it there - that check fails if the page literal disappears, which is
    /// what a helper hiding it did on 2026-10-27.
    #[test]
    fn the_settings_place_event_is_one_name_in_both_languages() {
        let js = include_str!("../../src/settings-place.js");
        assert!(
            js.contains(&format!(
                "SETTINGS_PLACE_EVENT = \"{SETTINGS_PLACE_EVENT}\""
            )),
            "settings-place.js does not name the event `{SETTINGS_PLACE_EVENT}`"
        );
        let html = include_str!("../../src/settings.html");
        assert!(
            html.contains("<section class=\"card\" id=\"updates\">"),
            "there is no `updates` card for the place to land on"
        );
        // The quiz's card keeps its own long id (`setup-questionnaire`, which
        // the jump list and the desktop suite already name), and carries the
        // place's id on the anchor at its top. `settings.js`'s `applyPlace`
        // accepts any element id and scrolls/focuses from there, so this is the
        // name Rust hands over and the card the owner lands on.
        assert!(
            html.contains("<span id=\"personalize-jarvis\" class=\"place-anchor\"></span>"),
            "there is no `personalize-jarvis` anchor for the place to land on"
        );
    }
}
