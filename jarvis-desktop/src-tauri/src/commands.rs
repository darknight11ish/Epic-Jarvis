//! The IPC surface exposed to the WebView2 frontend.
//!
//! Every `#[tauri::command]` here is reachable from JavaScript through
//! `invoke("<fn name>", { ...args })`. Commands stay thin: they validate input,
//! delegate to [`crate::windows`] or to a plain helper, and return serializable
//! structs. Failures come back as `Result::Err(String)` and surface in the
//! frontend as a rejected promise.

use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::OnceLock;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

use base64::{engine::general_purpose::STANDARD as BASE64, Engine as _};
use serde::Serialize;
use tauri::{ipc::Channel, AppHandle, Manager, State};

use crate::{windows, ChatState, CLOUD_LANE_STATUS_PATH, HUD_LABEL};

/// JPEG quality for desktop captures. 82 keeps text legible while staying well
/// under the size at which a base64 data URI becomes painful over IPC.
const JPEG_QUALITY: u8 = 82;
/// Captures wider than this are downscaled before encoding. A raw 4K frame
/// base64-encodes to several megabytes, which is far more than a vision model
/// needs and slow to hand across the IPC bridge.
const MAX_CAPTURE_WIDTH: u32 = 1920;
/// Per-service timeout for [`check_server_health`].
///
/// Was 1.5 s, and the owner's backend answers `/api/status` slower than that:
/// its traceback showed the 200 being written to a socket this probe had
/// already closed (WinError 10053), while the tray reported "offline: Atlas
/// Core" against a server that was up. `/api/status` probes :8000 and :4000
/// itself, and on Windows a connect to a closed local port takes about two
/// seconds to fail. The probe is on-demand and never on a timer, so waiting
/// longer costs nothing but a slower answer when something really is down.
///
/// Nothing in THIS app probes :8000 (the old OpenJarvis agent, never run
/// here) - the desktop's "Core" light is Atlas's own server, read from the
/// event stream. The :8000 probe is inside the backend's `/api/status`, whose
/// code is not in this repository, so it cannot be removed from here; until
/// it is, and while :4000 (LiteLLM, the future cloud lane) is probed the same
/// way, this timeout has to stay long enough to outwait both.
const HEALTH_TIMEOUT: Duration = Duration::from_secs(5);
/// Connect timeout for the chat stream. There is deliberately no *total*
/// timeout: a long answer is a long-lived response body, and `Client::timeout`
/// would guillotine it mid-sentence.
const CHAT_CONNECT_TIMEOUT: Duration = Duration::from_secs(5);
/// Value of the `X-Jarvis-Client` header. The server accepts a request whose
/// `Origin` is absent or unrecognised only when this marks it first-party.
const JARVIS_CLIENT: &str = "hud";

/// The header that tells the server WHICH app is asking (2026-10-31, the
/// owner's requirement that Atlas tailors answers to the phone or the desktop).
/// Additive to [`JARVIS_CLIENT`], which the origin and cloud-escalation rules
/// still read; this one chooses words only, is not authentication, and is never
/// logged. The Android app sends `phone`; a request with no header at all is
/// "unknown" and behaves exactly as before.
const JARVIS_SURFACE_HEADER: &str = "X-Jarvis-Surface";

/// The desktop program's value for [`JARVIS_SURFACE_HEADER`].
const JARVIS_SURFACE: &str = "desktop";

/// Adds the surface header to a header map. Separated from [`jarvis_headers`]
/// so a test can prove the header is really inserted without an `AppHandle`
/// (the rest of that function needs the app's saved address and token).
/// This computer's own face settings (face-tuning.js `faceFacts`), sent with a
/// chat question only, so "how sharp is the face?" has a true answer. The PC
/// reads it with a fixed vocabulary (jarvis_surface.py `from_face_value`).
const JARVIS_FACE_HEADER: &str = "X-Jarvis-Face";

/// The header value, or nothing for a line that is not the page's own shape:
/// short, and only lower-case letters, digits and `=;._`.
fn face_facts_header(line: &str) -> Option<reqwest::header::HeaderValue> {
    let ok = !line.is_empty()
        && line.len() <= 120
        && line.bytes().all(|b| {
            b.is_ascii_lowercase() || b.is_ascii_digit() || matches!(b, b'=' | b';' | b'.' | b'_')
        });
    if ok {
        reqwest::header::HeaderValue::from_str(line).ok()
    } else {
        None
    }
}

fn insert_surface_header(headers: &mut reqwest::header::HeaderMap) {
    headers.insert(
        JARVIS_SURFACE_HEADER,
        reqwest::header::HeaderValue::from_static(JARVIS_SURFACE),
    );
}
/// Approval decisions are a single small round trip, so they do get a total
/// timeout — unlike the chat stream.
const APPROVAL_TIMEOUT: Duration = Duration::from_secs(10);
/// Filing a note waits up to a second and a half on the server for the
/// approval gate (see jarvis_note_capture.capture), then answers.
const CAPTURE_TIMEOUT: Duration = Duration::from_secs(15);

// ---------------------------------------------------------------------------
// Payload types
// ---------------------------------------------------------------------------

/// A desktop capture, ready to be dropped into an `<img src>` or posted to a
/// vision endpoint.
#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct CapturePayload {
    /// `data:image/jpeg;base64,…`
    pub data_uri: String,
    /// Width of the encoded image, after any downscale.
    pub width: u32,
    /// Height of the encoded image, after any downscale.
    pub height: u32,
    /// Size of the JPEG payload in bytes, before base64 expansion.
    pub bytes: usize,
    /// Milliseconds spent grabbing and encoding the frame.
    pub elapsed_ms: u128,
    /// Milliseconds since the Unix epoch.
    pub captured_at: u128,
}

/// The result of probing one local service.
#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct ServiceStatus {
    /// Stable identifier: `"jarvis"`, `"ollama"` or `"cloud_lane"`.
    pub id: &'static str,
    /// Human readable name for the UI.
    pub name: &'static str,
    /// The exact URL that was probed.
    pub url: String,
    /// True when the service answered with a 2xx.
    pub online: bool,
    /// What the backend's own `ollama` field said, when this row is the model
    /// row built by [`ollama_status`]: `Some(true)`/`Some(false)` are measured
    /// values, and `None` means the backend did not report it - an older
    /// backend, never "the model is down". Every probed row leaves it `None`.
    /// [`summarise_health`] reads it so an unmeasured model is never summarised
    /// as fine, and the same cached value travels to the windows in the report.
    pub model_online: Option<bool>,
    /// HTTP status code, when the connection succeeded at all.
    pub http_status: Option<u16>,
    /// Round-trip time in milliseconds.
    pub latency_ms: u128,
    /// One-line explanation suitable for a tooltip.
    pub detail: String,
    /// Parsed JSON body, when the service returned one and it was small enough
    /// to be worth keeping. Read by `check_server_health` for `/api/status`'s
    /// own `ollama` field. On the model row it holds `ollama_state` for
    /// `lane-warning.js` ([`explain_model_row`]).
    pub payload: Option<serde_json::Value>,
    /// Only needed for something the owner may not use. The cloud escalation
    /// lane is off unless the owner has set one up: with no cloud lane, the
    /// backend still answers this probe and says there is nothing to use,
    /// which is the normal state, not a fault. An optional service counts in
    /// the totals only when it answers - see [`summarise_health`].
    pub optional: bool,
}

/// The structured report returned by [`check_server_health`].
#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct HealthReport {
    /// Milliseconds since the Unix epoch.
    pub checked_at: u128,
    /// True only when every counted service answered AND the backend's own
    /// field measured its model server as up. `false` when that field is
    /// missing: "not measured" is not "all online".
    pub all_online: bool,
    pub online_count: usize,
    pub total_count: usize,
    /// One-line summary, also used as the tray notification body.
    pub summary: String,
    pub services: Vec<ServiceStatus>,
}

/// Largest chat line accepted before the stream is treated as broken.
pub(crate) const MAX_CHAT_LINE_BYTES: usize = 4 * 1024 * 1024;

/// Where the desktop shell keeps the API base URL and the bind address.
///
/// A store file rather than the page's `localStorage`, per DESKTOP-BUILD §3.1:
/// the port can change without a rebuild, and reading it from Rust means the
/// token reaches the webview only as the `JARVIS.set()` call at page load.
/// The pairing token is NOT kept here - it is in Windows Credential Manager
/// (`token_store.rs`). An older version kept it here as plain text; that copy
/// is moved out at startup ([`migrate_plain_token`]) and is only ever read.
pub const SETTINGS_STORE: &str = "jarvis-desktop.json";

/// Default API base. `JARVIS_HUD_PORT` defaults to 4719 in `jarvis_hud.py`;
/// this is the matching default, and the store overrides it.
pub const DEFAULT_BASE: &str = "http://127.0.0.1:4719";

/// The API base URL: the store first, then `JARVIS_HUD_BASE`, then the default.
///
/// Read rather than baked in, because the port is configuration — the last
/// resync turned on a wrong one having been hardcoded.
///
/// **A configured address that [`validate_base`] refuses is never used, and
/// nothing is used in its place** (CLAUDE.md, decided 2026-09-26: the
/// owner's own networks only; "while a refused address is saved, the
/// desktop does nothing over the network ... it does not quietly fall back
/// to this PC"). One saved by an older version, or set in
/// `JARVIS_HUD_BASE`, that points at the open internet would otherwise get
/// the token with every request. The base is then EMPTY: a request to
/// `"/api/..."` is refused by reqwest while it is being built (a relative
/// URL), before anything touches the network, and [`jarvis_headers`] -
/// which every request to Atlas takes - refuses first anyway with the
/// sentence [`base_problem`] gives. The event stream stays offline with that
/// sentence as its reason (`stream.rs`), which every window shows the way it
/// shows any other connection error, and Settings shows it in red under the
/// field. The same sentence, everywhere.
pub fn jarvis_base(app: &AppHandle) -> String {
    base_from(configured_base(app))
}

/// [`jarvis_base`]'s rule, pure: the configured address when it is allowed,
/// NOTHING (empty) when it is refused, this PC when none is configured.
pub(crate) fn base_from(configured: Option<String>) -> String {
    match configured {
        Some(base) if validate_base(&base).is_ok() => base,
        Some(_) => String::new(),
        None => DEFAULT_BASE.to_string(),
    }
}

/// `Err(the red sentence)` while a refused address is saved: for the few
/// callers that do not send the token, and so would not be stopped by
/// [`jarvis_headers`].
pub(crate) fn require_base_allowed(app: &AppHandle) -> Result<(), String> {
    match base_problem(app) {
        Some(problem) => Err(problem),
        None => Ok(()),
    }
}

/// The address the owner configured - Settings, else `JARVIS_HUD_BASE` -
/// not yet checked. `None` when neither is set.
///
/// Shared with `browser_qr.rs`, which reads the configured PORT out of it (the
/// bind address is a bare host, so this is the only place the port is kept).
pub(crate) fn configured_base(app: &AppHandle) -> Option<String> {
    use tauri_plugin_store::StoreExt;

    app.store(SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get("base"))
        .and_then(|v| v.as_str().map(str::to_string))
        .map(|b| b.trim().trim_end_matches('/').to_string())
        .filter(|b| !b.is_empty())
        .or_else(|| std::env::var("JARVIS_HUD_BASE").ok())
        .map(|b| b.trim().trim_end_matches('/').to_string())
        .filter(|b| !b.is_empty())
}

/// Why the configured address is not being used, or `None` when it is (or
/// nothing is configured, and this PC's default is used). Read afresh every
/// time, so an address an older version saved - before the own-networks
/// rule - is caught at startup, not only when it is typed.
pub(crate) fn base_problem(app: &AppHandle) -> Option<String> {
    configured_base(app).and_then(|base| validate_base(&base).err())
}

/// Where the token in use came from. Reported to Settings by name - never
/// the token itself.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum TokenSource {
    /// Typed into Settings, kept in Windows Credential Manager.
    CredentialManager,
    /// Typed into Settings by an older version, still in the settings file
    /// as plain text because Credential Manager refused the move. Read only;
    /// nothing here writes a token to that file any more.
    SettingsFile,
    /// `JARVIS_TOKEN` / `HUD_TOKEN` in the environment.
    Environment,
    /// The backend's own token, in Credential Manager (`BACKEND_TARGET`).
    BackendCredentialManager,
    /// The backend's own OLD plain-text `~/.openjarvis/token`, read only until
    /// the backend (with token-store.patch) moves it into Credential Manager.
    BackendFile,
}

impl TokenSource {
    pub fn as_str(self) -> &'static str {
        match self {
            TokenSource::CredentialManager => "credential-manager",
            TokenSource::SettingsFile => "settings-file",
            TokenSource::Environment => "environment",
            TokenSource::BackendCredentialManager => "backend-credential-manager",
            TokenSource::BackendFile => "backend-file",
        }
    }
}

/// Which token wins. Pure, so the order is tested without an app.
///
/// **An empty value means "not set" at every step, and falls through.** It
/// used to be read as "the token is the empty string": Settings' "Clear
/// token" saved `""`, this found it first and stopped, never reaching the
/// environment or the backend's own file - so every request went out with
/// no token and the backend answered 401 until the app was reconfigured.
///
/// The settings-file copy wins over Credential Manager because it only
/// exists when an older version left it there and Credential Manager refused
/// the move ([`migrate_plain_token`]) - so it is what was typed last.
///
/// The backend's own token comes last: from its old plain-text file, which a
/// backend without token-store.patch still writes, or else from Credential
/// Manager - the backend's own order ([`pick_backend_token`]). Both are only
/// read here.
pub(crate) fn pick_token(
    settings_file: Option<String>,
    credential_manager: Option<String>,
    environment: Option<String>,
    backend: impl FnOnce() -> Option<(String, TokenSource)>,
) -> Option<(String, TokenSource)> {
    let clean = |t: Option<String>| t.map(|t| t.trim().to_string()).filter(|t| !t.is_empty());
    clean(settings_file)
        .map(|t| (t, TokenSource::SettingsFile))
        .or_else(|| clean(credential_manager).map(|t| (t, TokenSource::CredentialManager)))
        .or_else(|| clean(environment).map(|t| (t, TokenSource::Environment)))
        .or_else(|| backend().and_then(|(t, source)| clean(Some(t)).map(|t| (t, source))))
}

/// The pairing token and where it came from: typed into Settings first
/// (see [`pick_token`] for the order), then the environment, then the token
/// the backend made for itself.
pub fn jarvis_token_with_source(app: &AppHandle) -> Option<(String, TokenSource)> {
    use tauri_plugin_store::StoreExt;

    let settings_file = app
        .store(SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get("token"))
        .and_then(|v| v.as_str().map(str::to_string));
    // A failure to read Credential Manager is not a reason to send no token:
    // fall through to the next source rather than stop.
    let credential_manager = crate::token_store::read().ok().flatten();
    pick_token(
        settings_file,
        credential_manager,
        jarvis_token().cloned(),
        || backend_token(app),
    )
}

/// The pairing token, wherever it came from.
pub fn jarvis_token_for(app: &AppHandle) -> Option<String> {
    jarvis_token_with_source(app).map(|(token, _)| token)
}

/// Moves a token an older version saved in `jarvis-desktop.json` (plain
/// text) into Windows Credential Manager, once, at startup - and deletes the
/// plain-text copy only after reading it back from Credential Manager and
/// finding it identical. Any failure leaves the settings file alone, so the
/// pairing is never lost; the reason is logged, the token never is.
pub fn migrate_plain_token(app: &AppHandle) {
    use crate::token_store::{plan_migration, read_fresh, write, Migration};
    use tauri_plugin_store::StoreExt;

    let Ok(store) = app.store(SETTINGS_STORE) else {
        return;
    };
    let Some(plain) = store
        .get("token")
        .and_then(|v| v.as_str().map(str::to_string))
    else {
        return;
    };
    match plan_migration(Some(&plain), write, read_fresh) {
        // An empty value is what the old "Clear token" saved. It holds no
        // secret and it is what locked the app out, so it simply goes.
        Migration::Nothing | Migration::RemovePlain => {
            let moved = !plain.trim().is_empty();
            store.delete("token");
            match store.save() {
                Ok(()) if moved => crate::logfile::log(
                    "[jarvis] moved the pairing token out of the settings file into Windows Credential Manager",
                ),
                Ok(()) => {}
                Err(e) => crate::logfile::log(&format!(
                    "[jarvis] the pairing token is in Credential Manager, but the settings file could not be rewritten without it: {e}"
                )),
            }
        }
        Migration::KeepPlain(why) => crate::logfile::log(&format!(
            "[jarvis] the pairing token stays in the settings file (plain text): {why}"
        )),
    }
}

/// The token the backend makes for itself on first run.
///
/// Last, deliberately: something typed into Settings wins, then the
/// environment, then this. It exists so the two halves agree without the owner
/// configuring anything — the server always has a token, and a desktop that
/// did not know where to find it would be locked out of its own backend by a
/// secret generated on its behalf.
///
/// The OLD plain-text file first, then Credential Manager - the order
/// `backend/jarvis_token_store.resolve` uses. The file only exists when a
/// backend without token-store.patch wrote it (the patched backend moves it
/// into Credential Manager and deletes it at its next start), so when both
/// exist the file is the newer token: an older backend is running and
/// wrote it after the move. Reading Credential Manager first sent that
/// backend a token it no longer used, and every request was refused.
fn backend_token(app: &AppHandle) -> Option<(String, TokenSource)> {
    pick_backend_token(token_from_config_dir(app), || {
        crate::token_store::read_backend().ok().flatten()
    })
}

/// [`backend_token`]'s order, pure so it is tested without an app: the old
/// file, else Credential Manager (read only when the file has nothing - a
/// failure there falls through to "no token", never stops). Empty is "not
/// set" at both steps.
pub(crate) fn pick_backend_token(
    file: Option<String>,
    credential_manager: impl FnOnce() -> Option<String>,
) -> Option<(String, TokenSource)> {
    let clean = |t: Option<String>| t.map(|t| t.trim().to_string()).filter(|t| !t.is_empty());
    clean(file)
        .map(|t| (t, TokenSource::BackendFile))
        .or_else(|| clean(credential_manager()).map(|t| (t, TokenSource::BackendCredentialManager)))
}

/// Whether a token from `source` is handed to a backend this app starts, as
/// `HUD_TOKEN`.
///
/// Only a token set DELIBERATELY: typed into Settings (Credential Manager,
/// or an older version's settings-file copy) or given in the environment.
/// Never the backend's own token read back: `HUD_TOKEN` overrides the
/// backend's own choice, so passing it back pinned the backend to whatever
/// this app happened to read - a stale copy included - instead of the one
/// the backend itself resolves (`jarvis_token_store.resolve`).
pub(crate) fn passes_as_hud_token(source: TokenSource) -> bool {
    match source {
        TokenSource::CredentialManager | TokenSource::SettingsFile | TokenSource::Environment => {
            true
        }
        TokenSource::BackendCredentialManager | TokenSource::BackendFile => false,
    }
}

/// The backend's OLD plain-text token file. Read, never written.
///
/// `OPENJARVIS_CONFIG_DIR` is honoured because the backend honours it. Reading
/// a different directory from the one the server wrote to is the whole failure
/// this is meant to avoid.
fn token_from_config_dir(app: &AppHandle) -> Option<String> {
    let dir = match std::env::var_os("OPENJARVIS_CONFIG_DIR") {
        Some(explicit) => std::path::PathBuf::from(explicit),
        // `app.path().home_dir()` rather than the `dirs` crate: Tauri already
        // resolves this and windows.rs already uses the same API for
        // widget.json. A new top-level crate for one lookup is a new thing to
        // audit and pin, which is the argument build.rs makes about
        // futures-util.
        None => app.path().home_dir().ok()?.join(".openjarvis"),
    };
    std::fs::read_to_string(dir.join("token"))
        .ok()
        .map(|t| t.trim().to_string())
        .filter(|t| !t.is_empty())
}

/// Every theme `theme.css` defines. Validated here rather than trusted from
/// the window, so a page cannot persist a value that resolves to no palette
/// and leaves every surface on the fallback colours.
///
/// The same three the phone ships (`Themes.kt`'s `ALL`), under the same
/// names: `deep-space` is Reactor, `paper` is Daylight, `high-contrast` is
/// High Contrast. The ids stay as they were so no saved choice breaks.
/// Ember was the fourth and is gone, matching the phone - see
/// [`normalise_theme`] for where an owner who had it lands.
pub const THEMES: &[&str] = &["deep-space", "paper", "high-contrast"];

/// The light theme "Follow the system" uses when Windows is in light mode.
const LIGHT_THEME: &str = "paper";

/// A stored theme id as this build reads it.
///
/// Anything this build does not ship - `ember`, removed to match the phone, or
/// a hand-edited value - is Reactor, which is where the phone sends a removed
/// theme too (`Themes.byId`).
pub fn normalise_theme(stored: Option<&str>) -> &'static str {
    let wanted = stored.unwrap_or("").trim();
    THEMES
        .iter()
        .copied()
        .find(|t| *t == wanted)
        .unwrap_or(THEMES[0])
}

fn is_dark_theme(theme: &str) -> bool {
    theme != LIGHT_THEME
}

/// The owner's theme choices, as stored.
#[derive(Debug, Clone, serde::Serialize)]
pub struct ThemePrefs {
    /// The theme picked by hand.
    pub theme: String,
    /// "Match Windows light or dark mode".
    pub follow_system: bool,
    /// The dark theme following returns to when Windows goes dark: the last
    /// dark theme picked, so an owner on High Contrast does not get Reactor
    /// at every dusk (the phone's `preferredDark`, audit custom-8).
    pub dark_theme: String,
    /// Windows' own app mode right now: `Some(true)` light, `Some(false)`
    /// dark, `None` when it cannot be read (not Windows, or the value is
    /// missing).
    pub system_light: Option<bool>,
    /// What every window should be wearing, given all of the above.
    pub effective: String,
}

/// Pure: which theme the windows wear.
///
/// Following the system with Windows in light mode is Daylight; in dark mode
/// it is the remembered dark theme. When Windows' mode cannot be read,
/// following falls back to the theme picked by hand rather than guessing.
pub fn effective_theme(
    theme: &str,
    follow_system: bool,
    dark_theme: &str,
    system_light: Option<bool>,
) -> String {
    match (follow_system, system_light) {
        (true, Some(true)) => LIGHT_THEME.to_string(),
        (true, Some(false)) => dark_theme.to_string(),
        _ => theme.to_string(),
    }
}

/// Reads the stored choices and Windows' mode, and works out the answer.
pub fn theme_prefs(app: &AppHandle) -> ThemePrefs {
    use tauri_plugin_store::StoreExt;

    let store = app.store(SETTINGS_STORE).ok();
    let text = |key: &str| -> Option<String> {
        store
            .as_ref()
            .and_then(|s| s.get(key))
            .and_then(|v| v.as_str().map(str::to_string))
    };
    let theme = normalise_theme(text("theme").as_deref()).to_string();
    let follow_system = store
        .as_ref()
        .and_then(|s| s.get("theme_follow_system"))
        .and_then(|v| v.as_bool())
        .unwrap_or(false);
    let dark_theme = {
        let stored = normalise_theme(text("theme_dark").as_deref());
        if text("theme_dark").is_some() && is_dark_theme(stored) {
            stored.to_string()
        } else if is_dark_theme(&theme) {
            theme.clone()
        } else {
            THEMES[0].to_string()
        }
    };
    let system_light = crate::system_theme::apps_use_light_theme();
    let effective = effective_theme(&theme, follow_system, &dark_theme, system_light);
    ThemePrefs {
        theme,
        follow_system,
        dark_theme,
        system_light,
        effective,
    }
}

/// The theme every window should be wearing right now - the picked one, or
/// what "Match Windows" makes of it. A stored `ember` reads as Reactor.
#[tauri::command]
pub fn get_theme(app: AppHandle) -> String {
    crate::system_theme::applied_or(&app, theme_prefs(&app).effective)
}

/// The owner's theme choices, for the Settings picker. Read-only.
#[tauri::command]
pub fn get_theme_prefs(app: AppHandle) -> ThemePrefs {
    let mut prefs = theme_prefs(&app);
    prefs.effective = crate::system_theme::applied_or(&app, prefs.effective);
    prefs
}

/// Persists the theme and tells every open window at once.
///
/// The fan-out is the point. Four surfaces can be on screen together, and a
/// theme that changed in the window you clicked while the widget stayed cyan
/// would look like a bug rather than a setting.
///
/// A dark theme is also remembered as the one "Match Windows" returns to when
/// Windows goes dark.
#[tauri::command]
pub fn set_theme(app: AppHandle, theme: String) -> Result<String, String> {
    use tauri_plugin_store::StoreExt;

    let theme = theme.trim().to_string();
    if !THEMES.contains(&theme.as_str()) {
        return Err(format!(
            "`{theme}` is not a theme this build ships ({})",
            THEMES.join(", ")
        ));
    }
    let store = app
        .store(SETTINGS_STORE)
        .map_err(|e| format!("settings store unavailable: {e}"))?;
    store.set("theme", serde_json::Value::String(theme.clone()));
    if is_dark_theme(&theme) {
        store.set("theme_dark", serde_json::Value::String(theme.clone()));
    }
    store
        .save()
        .map_err(|e| format!("could not save the theme: {e}"))?;

    // A choice made by hand applies now, even mid-approval: the owner is the
    // one changing it. Only a switch Windows makes on its own is held.
    let effective = theme_prefs(&app).effective;
    crate::system_theme::apply_now(&app, &effective);
    Ok(effective)
}

/// Turns "Match Windows light or dark mode" on or off.
#[tauri::command]
pub fn set_theme_follow_system(app: AppHandle, follow: bool) -> Result<ThemePrefs, String> {
    use tauri_plugin_store::StoreExt;

    let store = app
        .store(SETTINGS_STORE)
        .map_err(|e| format!("settings store unavailable: {e}"))?;
    store.set("theme_follow_system", serde_json::Value::Bool(follow));
    store
        .save()
        .map_err(|e| format!("could not save the setting: {e}"))?;
    let prefs = theme_prefs(&app);
    crate::system_theme::apply_now(&app, &prefs.effective);
    Ok(prefs)
}

/// Opens the Faces window from a page. Settings has an "Open Faces" button
/// because the face and the state colours - the part of the look shared
/// with the phone - were reachable only from the tray menu before.
///
/// `async`, not a plain command: `show_faces` builds a window the first
/// time it runs, and Tauri 2.11.5's own docs say that deadlocks on Windows
/// inside a plain command, which runs on the WebView2 callback thread
/// rather than off it (bug audit 2026-09-27, desktop-rust finding #3).
#[tauri::command]
pub async fn open_faces(app: AppHandle) -> Result<(), String> {
    crate::windows::show_faces(&app)
}

/// Opens "Everything Atlas can do" (`features.html`) from a page. Settings has
/// a button for it because the owner asked for one place listing the whole
/// feature set (2026-10-08, docs/FEATURES-LIST-DESIGN.md).
///
/// `async` for the same reason [`open_faces`] is: `show_features` builds a
/// window the first time it runs, and building a window inside a plain command
/// deadlocks on Windows (bug audit 2026-09-27, desktop-rust finding #3).
#[tauri::command]
pub async fn open_features(app: AppHandle) -> Result<(), String> {
    crate::windows::show_features(&app)
}

/// "Make your own"'s "Put it in the chat box" (make.html, the owner's ask of
/// 2026-12-27): opens the chat window and puts ONE sentence in its box. Like
/// `brain_ask_about_update` it sends nothing and raises no card; the owner
/// reads it and presses Send, and the sentence then takes its normal road.
///
/// `async` for the same reason [`open_features`] is: showing the window may
/// build it.
#[tauri::command]
pub async fn make_in_chat(app: AppHandle, text: String) -> Result<(), String> {
    use tauri::Emitter;
    let words = make_chat_words(&text)?;
    crate::windows::show_hud(&app)?;
    app.emit_to(crate::HUD_LABEL, crate::events::PREFILL_CHAT, words)
        .map_err(|e| format!("could not put that in the chat box: {e}"))
}

/// The most the chat box takes from this page; the box itself keeps 400.
const MAKE_CHAT_MAX_CHARS: usize = 400;

/// The page's sentence as one plain line, or why not.
pub(crate) fn make_chat_words(text: &str) -> Result<String, String> {
    let line = text
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .chars()
        .filter(|c| !c.is_control())
        .collect::<String>();
    if line.is_empty() {
        return Err("there is nothing to put in the chat box".to_string());
    }
    if line.chars().count() > MAKE_CHAT_MAX_CHARS {
        return Err("that is too long for the chat box".to_string());
    }
    Ok(line)
}

#[cfg(test)]
mod make_chat_tests {
    use super::make_chat_words;

    #[test]
    fn a_sentence_is_kept_as_one_line() {
        assert_eq!(
            make_chat_words("  make me a widget\n showing reminders ").unwrap(),
            "make me a widget showing reminders"
        );
    }

    #[test]
    fn nothing_and_too_much_are_refused() {
        assert!(make_chat_words("   ").is_err());
        assert!(make_chat_words(&"x".repeat(401)).is_err());
    }
}

/// Which version of the first-run walkthrough is on screen now.
///
/// Raise this by one whenever `onboarding.html` changes in a way the owner
/// should read again: the walkthrough then opens once more for everyone who
/// closed an older one. The same idea as Ollama's versioned
/// `onboarding-v1.completed` marker. Version 2 (2026-09-24) corrected the
/// memory screen: version 1 said Atlas only remembered what you approved,
/// and Atlas now learns automatically by default.
///
/// The 2026-10-05 walkthrough added two screens ON THE END (how to talk to
/// it, and where the settings are) and left the memory screen at version 2's
/// number and wording, so this stays 2 on purpose: the walkthrough still
/// opens BY ITSELF once, and a new owner gets all six screens because they
/// have no marker at all.
///
/// "Once by itself" is no longer the whole story (the owner, 2026-10-10). It
/// was "shown once, never again", which left an owner who skipped it by
/// accident with no way back. It is now "shown once by itself, and replayable
/// on demand" - see [`replay_onboarding`] below, which opens the same window
/// again and deliberately does NOT touch this marker or the store at all. So
/// this constant still means exactly one thing: the version `lib.rs` compares
/// against to decide whether the walkthrough appears unprompted.
pub const ONBOARDING_VERSION: u64 = 2;

/// The store key holding the version of the walkthrough the owner last
/// closed. The old key, `onboarding_seen`, was a plain yes/no, so it could
/// not tell an old walkthrough from the current one. It is no longer read,
/// so everyone who only saw version 1 sees version 2 once.
const ONBOARDING_VERSION_KEY: &str = "onboarding_version";

/// True when the stored value says the owner closed this walkthrough
/// ([`ONBOARDING_VERSION`]) or a newer one. Anything else - nothing stored,
/// an older number, or a value of the wrong kind - means "show it".
fn walkthrough_is_current(stored: Option<&serde_json::Value>) -> bool {
    stored
        .and_then(serde_json::Value::as_u64)
        .is_some_and(|seen| seen >= ONBOARDING_VERSION)
}

/// True once the owner has closed the current first-run walkthrough.
///
/// Not a command: `lib.rs` decides whether to build the onboarding window
/// at all from this, before anything on screen could ask for it. The
/// walkthrough itself never checks its own flag — it only exists to close
/// itself, which is [`finish_onboarding`] below.
pub fn onboarding_seen(app: &AppHandle) -> bool {
    use tauri_plugin_store::StoreExt;

    let stored = app
        .store(SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get(ONBOARDING_VERSION_KEY));
    walkthrough_is_current(stored.as_ref())
}

/// Persists that this version of the walkthrough has been seen, so it does
/// not open again until [`ONBOARDING_VERSION`] is raised, and closes it — one
/// command rather than two, since the page has no reason to do either
/// without the other.
///
/// This is the ONLY writer of the marker. [`replay_onboarding`] is the other
/// half of the owner's decision of 2026-10-10 and never comes near it.
#[tauri::command]
pub fn finish_onboarding(app: AppHandle) -> Result<(), String> {
    use tauri_plugin_store::StoreExt;

    let store = app
        .store(SETTINGS_STORE)
        .map_err(|e| format!("settings store unavailable: {e}"))?;
    store.set(
        ONBOARDING_VERSION_KEY,
        serde_json::Value::from(ONBOARDING_VERSION),
    );
    store
        .save()
        .map_err(|e| format!("could not save onboarding state: {e}"))?;

    let window = app
        .get_webview_window(windows::ONBOARDING_LABEL)
        .ok_or_else(|| "the walkthrough window was not found".to_string())?;
    window
        .close()
        .map_err(|e| format!("unable to close the walkthrough: {e}"))
}

/// Opens the first-run walkthrough again, on demand, from the Settings
/// window's "Show the intro again" button.
///
/// The owner's request of 2026-10-10: the walkthrough is interactive and
/// skippable, but it was not REDOABLE — one Escape and it was gone for good.
/// He asked for it to be replayable if it was skipped by accident. This is
/// that, and nothing more.
///
/// What it deliberately does NOT do, because that is the boundary that
/// matters:
///
///   * It does not read, write or clear the versioned marker. [`finish_onboarding`]
///     is the only writer, and `lib.rs`'s auto-show is still gated on
///     [`onboarding_seen`] exactly as before. Clearing the marker here would
///     make the walkthrough open by itself on the next launch — the one
///     behaviour the owner did not ask to change. Pressing this button is
///     therefore invisible to the next start.
///   * It does not build a window. It reuses [`crate::windows::show_onboarding`],
///     so the replay is the same fixed-size, non-resizable window with the
///     same `ONBOARDING_LABEL` — and therefore the same narrow capability
///     (`onboarding-surface`: mark seen, close). That function is already
///     idempotent: while the walkthrough is open it does nothing, so a second
///     press cannot open a second copy.
///
/// What finishing the replay does is what finishing a first-run walkthrough
/// always did — writes the marker for this version, which it already holds.
/// So the marker's meaning is unchanged: "the owner has closed this version
/// at least once".
///
/// `async` for the same reason [`open_faces`] is: `show_onboarding` builds a
/// window the first time it runs, and building a window inside a plain
/// command deadlocks on Windows (bug audit 2026-09-27, desktop-rust
/// finding #3).
#[tauri::command]
pub async fn replay_onboarding(app: AppHandle) -> Result<(), String> {
    crate::windows::show_onboarding(&app)
}

/// Reports the base and whether a token is configured — never the token
/// itself, so a log or a screenshot of this cannot leak it.
#[tauri::command]
pub fn get_api_settings(app: AppHandle) -> serde_json::Value {
    serde_json::json!({
        // The address as configured, even a refused one, so the field shows
        // what is wrong and the owner can change it...
        "base": configured_base(&app).unwrap_or_else(|| jarvis_base(&app)),
        // ...and why it is refused (not on the owner's own networks, say).
        // It is not used: requests go to this PC instead, and the event
        // stream stays offline saying the same sentence.
        "baseProblem": base_problem(&app),
        "hasToken": jarvis_token_for(&app).is_some(),
        // Where it came from, by name - "credential-manager",
        // "settings-file", "environment", "backend-credential-manager" or
        // "backend-file" - never the token.
        // Settings only offers "Clear" for the first two, the ones typed there.
        "tokenSource": jarvis_token_with_source(&app).map(|(_, source)| source.as_str()),
        "bindAddress": supervised_bind_address(&app).unwrap_or_default(),
        // A value an older build saved that this one refuses; the backend is
        // not started with it (sidecar.rs), and Settings says why.
        "bindAddressProblem": supervised_bind_address(&app)
            .and_then(|b| validate_bind_address(&b).err()),
        "store": SETTINGS_STORE,
    })
}

/// The token in use, for Settings' "Show the token for my phone" button -
/// the settings window only (`permissions/surfaces.toml`).
///
/// The phone has to be given the same token, and before this the only way to
/// see it was to find a file (and a token typed into Settings was in no file
/// at all). Returned to that one page on a click; never logged, never
/// written anywhere by this command.
#[tauri::command]
pub fn reveal_pairing_token(app: AppHandle) -> Result<String, String> {
    jarvis_token_for(&app).ok_or_else(|| {
        "there is no token yet - start Atlas once and it makes one for itself".to_string()
    })
}

/// The address a supervised backend should bind on, beyond loopback — empty
/// (the default) means "let the backend pick its own default", which is
/// loopback-only. Read by `sidecar::start()` when it launches the child.
///
/// Not the same setting as `base`: `base` is where THIS client's own windows
/// look for Atlas (almost always loopback); this is where the backend
/// ALSO listens, so a phone on the same tailnet can reach it too. Two
/// different questions, so two different settings — conflating them would
/// mean a Tailscale address here also becoming the origin the desktop's own
/// webviews try to fetch, when they should keep talking to loopback.
pub fn supervised_bind_address(app: &AppHandle) -> Option<String> {
    use tauri_plugin_store::StoreExt;

    app.store(SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get("bind_address"))
        .and_then(|v| v.as_str().map(str::to_string))
        .map(|b| b.trim().to_string())
        .filter(|b| !b.is_empty())
}

/// Checks a bind address before it is persisted, and again before a
/// supervised backend is started with it (`sidecar.rs`).
///
/// This is not `validate_base`: a bind address is a bare host with no scheme,
/// path or port — the backend derives the port itself from `JARVIS_HUD_PORT`.
/// Empty is always accepted; it means "clear this and let the backend bind
/// loopback only", the safe default.
///
/// **What is accepted is a short list, not "anything but 0.0.0.0".** The
/// Settings note promises this "never opens Atlas to the whole internet, or
/// even to your home Wi-Fi — only to your own devices on that private
/// network", and `docs/INSTALL.md` says the same: "Bind to the specific
/// Tailscale address, not 0.0.0.0. Then the port is not reachable from the
/// café Wi-Fi at all." Only three things keep that promise:
///
/// - an address in `100.64.0.0/10`, the range Tailscale and NordVPN Meshnet
///   hand out;
/// - a loopback address (`127.x`), which opens nothing;
/// - `localhost`, the same.
///
/// A home-network address (`192.168.x`) would reach every device on that
/// Wi-Fi, and a public one the internet, so both are refused.
///
/// **It used to refuse only the exact strings `0.0.0.0` and `::`.** The
/// operating system's address parser is far looser than that: `0`, `0x0`,
/// `0.0` and `000.000.000.000` all bind every interface (checked with a real
/// `socket.bind`), and `100.64.012.3` binds `100.64.10.3`, because a leading
/// zero means octal. So the check is now "parse it strictly as four plain
/// numbers, or it is refused" — and anything the OS would read as the
/// wildcard gets the wildcard's own explanation. The cases live in
/// `jarvis-desktop/tests/bind-address-cases.json`, which this file's tests,
/// the backend's `test_bind_wildcard.py` and `tests/tailscale.mjs` all read.
pub(crate) fn validate_bind_address(addr: &str) -> Result<(), String> {
    if addr.is_empty() {
        return Ok(()); // clearing it falls back to loopback-only
    }
    if binds_every_interface(addr) {
        return Err(
            "refusing to bind every network interface (0.0.0.0) — set this \
             computer's own Tailscale or NordVPN Meshnet address instead, so \
             Atlas is reachable from your private network and nowhere else"
                .to_string(),
        );
    }
    if addr.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return Err("the bind address contains whitespace or control characters".to_string());
    }
    if addr.contains('/') || addr.contains('?') || addr.contains('#') || addr.contains('@') {
        return Err(
            "the bind address must be a bare host — no path, query, fragment \
                     or credentials"
                .to_string(),
        );
    }
    if addr.contains(':') {
        return Err(
            "the bind address must not include a port — the backend already \
             knows its port from JARVIS_HUD_PORT"
                .to_string(),
        );
    }
    if addr.eq_ignore_ascii_case("localhost") {
        return Ok(());
    }
    // Strict: exactly four decimal numbers, no leading zeros. Anything looser
    // is refused rather than guessed at, because the OS would guess
    // differently (see above).
    let ip: std::net::Ipv4Addr = addr.parse().map_err(|_| {
        format!(
            "\"{addr}\" is not an address this can use — type this computer's \
             own Tailscale or NordVPN Meshnet address as four plain numbers, \
             like 100.64.1.5 (the Tailscale or NordVPN app shows it)"
        )
    })?;
    if ip.is_loopback() {
        return Ok(());
    }
    let [a, b, _, _] = ip.octets();
    if a == 100 && (64..=127).contains(&b) {
        return Ok(());
    }
    Err(format!(
        "{addr} is not a Tailscale or NordVPN Meshnet address (those start \
         with 100.64 up to 100.127). Binding it could open Atlas to your \
         home Wi-Fi or the internet, so it is refused"
    ))
}

/// True when the operating system would read `addr` as "every interface".
///
/// A strict parse catches `0.0.0.0`, `::` and the other IPv6 spellings. The
/// rest is `inet_aton`, the lenient parser `socket.bind` falls back to, which
/// reads `0`, `0x0`, `0.0` and `000.000.000.000` as `0.0.0.0` too.
fn binds_every_interface(addr: &str) -> bool {
    if let Ok(ip) = addr.parse::<std::net::IpAddr>() {
        return ip.is_unspecified();
    }
    inet_aton(addr) == Some(0)
}

/// The classic BSD `inet_aton` reading of a numeric host: one to four parts
/// separated by dots, each decimal, `0x` hex or leading-zero octal, the last
/// part filling whatever bytes are left. `None` when it is not numeric.
fn inet_aton(s: &str) -> Option<u32> {
    let parts: Vec<&str> = s.split('.').collect();
    if parts.is_empty() || parts.len() > 4 {
        return None;
    }
    let mut values = Vec::with_capacity(parts.len());
    for part in &parts {
        let (digits, radix) =
            if let Some(hex) = part.strip_prefix("0x").or_else(|| part.strip_prefix("0X")) {
                (hex, 16)
            } else if part.len() > 1 && part.starts_with('0') {
                (&part[1..], 8)
            } else {
                (*part, 10)
            };
        if digits.is_empty() {
            // "0x" alone is not a number; a lone "0" was handled as decimal.
            return None;
        }
        values.push(u64::from_str_radix(digits, radix).ok()?);
    }
    let (last, head) = values.split_last()?;
    if head.iter().any(|&v| v > 0xff) {
        return None;
    }
    let tail_bits = 8 * (4 - head.len() as u32);
    if tail_bits < 64 && *last >= (1u64 << tail_bits) {
        return None;
    }
    let mut out: u64 = 0;
    for (i, &v) in head.iter().enumerate() {
        out |= v << (24 - 8 * i as u32);
    }
    Some((out | *last) as u32)
}

/// Persists the base URL, the token and the supervised bind address —
/// each optional, so a caller can change one without resending the others.
///
/// The token goes to Windows Credential Manager (`token_store.rs`) and
/// nowhere else. If Credential Manager refuses it, it is NOT saved - an
/// error says so and why, and nothing else in the call is saved either.
/// It used to fall back to the settings file as plain text, which is exactly
/// what CLAUDE.md rule 3 forbids.
///
/// The settings file is saved (without any token) BEFORE Credential Manager
/// is written - see [`save_file_then_token`] for why that order.
///
/// An empty token means **clear what was typed here**: it is removed from
/// Credential Manager and from any old settings-file copy, and the app goes
/// back to the environment or the backend's own token. It is never saved as
/// `""` - that value used to be read as "the token is empty" and lock the app
/// out of its own backend.
///
/// Returns a note for Settings to show, or `None` when there is nothing to add.
/// Does this change of connection settings need a person's second factor?
///
/// A bind-address-only change cannot redirect a token or a request; a base or
/// a token change can (the base is where every token-bearing request goes).
/// Pure, so the matrix is tested without a window.
pub(crate) fn connection_change_needs_hello(base: bool, token: bool) -> bool {
    base || token
}

/// The one sentence the Windows Hello prompt shows for this change.
const CONNECTION_HELLO: &str = "Windows Hello: changing the Atlas server address or      token needs your confirmation, because every request with the token goes to that      address.";

#[tauri::command]
pub async fn set_api_settings(
    app: AppHandle,
    window: tauri::WebviewWindow,
    base: Option<String>,
    token: Option<String>,
    bind_address: Option<String>,
) -> Result<Option<String>, String> {
    use crate::token_store::{self, StoreError};
    use tauri_plugin_store::StoreExt;

    let store = app
        .store(SETTINGS_STORE)
        .map_err(|e| format!("unable to open the settings store: {e}"))?;
    // Everything that can be refused is checked before anything is written,
    // so a refused bind address does not leave a half-saved token behind.
    let base = base.map(|b| b.trim().trim_end_matches('/').to_string());
    if let Some(base) = &base {
        validate_base(base)?;
    }
    let bind_address = bind_address.map(|b| b.trim().to_string());
    if let Some(bind_address) = &bind_address {
        validate_bind_address(bind_address)?;
    }

    let token = token.map(|t| t.trim().to_string());
    // SECOND FACTOR, before anything is written (T slice, audit F3). A base or
    // token change can send the owner's token to a different address; that is
    // the one answer in Settings a page must not be able to make alone.
    if connection_change_needs_hello(base.is_some(), token.is_some()) {
        crate::lock::require_hello(&app, &window, CONNECTION_HELLO).await?;
    }
    let base_before = jarvis_base(&app);

    // What the settings file held before this call, to put back if any step
    // below is refused - in memory, and on disk if it had been saved.
    let keys = ["token", "base", "bind_address"];
    let before: Vec<(&str, Option<serde_json::Value>)> =
        keys.iter().map(|&k| (k, store.get(k))).collect();
    let restore = || {
        for (key, value) in &before {
            match value {
                // Only ever what was already in the file before this call:
                // an older version's plain copy is put back as it was, never
                // the new token.
                Some(value) => store.set(*key, value.clone()),
                None => {
                    store.delete(*key);
                }
            }
        }
    };

    // The settings file FIRST - without any plain-text token - and
    // Credential Manager SECOND (CONN-7). It used to be the other way round:
    // the new token went into Credential Manager, the old plain copy was
    // deleted only in memory, and when the file then failed to save, the
    // next start's migration (`migrate_plain_token`) found the OLD plain
    // copy still on disk and moved it back over the new one.
    if token.is_some() {
        store.delete("token");
    }
    if let Some(base) = base {
        store.set("base", serde_json::Value::String(base));
    }
    if let Some(bind_address) = bind_address {
        store.set("bind_address", serde_json::Value::String(bind_address));
    }
    let credential_manager = || -> Result<(), String> {
        match token.as_deref() {
            None => Ok(()),
            Some("") => match token_store::delete() {
                Ok(()) | Err(StoreError::Unavailable) => Ok(()),
                // Still in Credential Manager means still in use: say so
                // rather than report a clear that did not happen.
                Err(e) => Err(format!(
                    "could not clear the token: {e}. Nothing in Settings was changed."
                )),
            },
            Some(token) => token_store::write(token).map_err(|e| {
                format!(
                    "The token was NOT saved, because {e}. Nothing in Settings was changed, \
                     and nothing was written to disk in plain text. Try again, or set the \
                     JARVIS_TOKEN environment variable instead."
                )
            }),
        }
    };
    save_file_then_token(
        || store.save().map_err(|e| e.to_string()),
        credential_manager,
        || {
            restore();
            // Best effort: when this fails too, the file is left without
            // the plain copy and with the new address - never with a token
            // Credential Manager does not also hold.
            let _ = store.save();
        },
        restore,
    )?;
    // "Hey Atlas" listening sends room audio to the server address, and was
    // started against the old one. It stops, and says so; turning it on
    // again checks the new address from scratch (voice.rs
    // wake_audio_refusal - which also runs before every clip, so this is
    // the early, visible half of the same rule, not the only guard).
    let base_after = jarvis_base(&app);
    if base_after != base_before {
        crate::voice::stop_listening_because(
            &app,
            format!(
                "The Atlas server address changed to {base_after}, so listening for \
                 \"hey Atlas\" stopped. Turn it on again to listen with the new address."
            ),
        );
    }
    Ok(None)
}

/// The order [`set_api_settings`] writes in, pure so it is tested without an
/// app or Credential Manager (CONN-7):
///
/// 1. the settings file, already without any plain-text token - refused,
///    and the in-memory store is put back (`restore_memory`) and nothing
///    else is touched;
/// 2. then Credential Manager - refused, and the settings file is rolled
///    back to what it held before the call (`roll_back_file`), so a refused
///    token leaves nothing half-saved.
///
/// Never the other order: a new token in Credential Manager with the OLD
/// plain copy still on disk is what the next start's migration moved back
/// over it.
pub(crate) fn save_file_then_token(
    save_file: impl FnOnce() -> Result<(), String>,
    credential_manager: impl FnOnce() -> Result<(), String>,
    roll_back_file: impl FnOnce(),
    restore_memory: impl FnOnce(),
) -> Result<(), String> {
    if let Err(e) = save_file() {
        restore_memory();
        return Err(format!(
            "unable to write the settings store: {e}. Nothing was changed."
        ));
    }
    if let Err(e) = credential_manager() {
        roll_back_file();
        return Err(e);
    }
    Ok(())
}

/// Checks a base URL before it is persisted.
///
/// This matters more than it looks. Every Rust-side request is built as
/// `format!("{base}/api/…")` and carries `X-Jarvis-Token` — and those requests
/// are made by reqwest, not the webview, so the CSP's `connect-src` does not
/// apply to them and `.no_proxy()` means nothing on the network sees them
/// either. A base pointing anywhere at all would therefore send the token, the
/// conversation and a full-desktop screenshot to that host, and keep doing it
/// after a restart.
///
/// It deliberately does NOT require loopback. The server supports binding off
/// the loopback interface — that is what `HUD_TOKEN` exists for, and what a
/// phone on a tailnet needs — so an allowlist of `127.0.0.1` would break a
/// supported deployment. It enforces two things:
///
/// 1. shape: a bare origin, nothing else, so the value cannot smuggle a path,
///    a query, credentials or whitespace into every URL the client builds;
/// 2. **where** (CLAUDE.md, decided 2026-09-26): the host must be on the
///    owner's own networks - this PC, the home network, Tailscale or NordVPN
///    Meshnet - by the backend's own rule ([`own_network_problem`]). It used
///    to check shape only, so `https://abc.ngrok-free.app` was accepted and
///    the pairing key went through a public tunnel with every request.
///    https:// is refused off those networks too: the question is where the
///    key goes, not whether the line is scrambled.
fn validate_base(base: &str) -> Result<(), String> {
    if base.is_empty() {
        return Ok(()); // clearing it falls back to the default
    }
    let rest = base
        .strip_prefix("http://")
        .or_else(|| base.strip_prefix("https://"))
        .ok_or_else(|| "the base URL must start with http:// or https://".to_string())?;
    if rest.is_empty() {
        return Err("the base URL has no host".to_string());
    }
    if rest.contains('/') || rest.contains('?') || rest.contains('#') {
        return Err("the base URL must be an origin only — no path, query or fragment".to_string());
    }
    if rest.contains('@') {
        return Err("the base URL must not carry credentials".to_string());
    }
    if rest.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return Err("the base URL contains whitespace or control characters".to_string());
    }
    match own_network_problem(base) {
        Some(problem) => Err(problem),
        None => Ok(()),
    }
}

// ---------------------------------------------------------------------------
// The owner's own networks (CLAUDE.md, decided 2026-09-26)
// ---------------------------------------------------------------------------
//
// NOT a rule of this app's own. It is the backend's, word for word:
// `backend/jarvis_local_http.py`, `_own_network`, the rule that already
// decides where plain http:// may carry the Home Assistant token or the
// calendar password. `tools/gen_own_network_cases.py` runs that real code
// over a table of cases and writes `tests/fixtures/own-network-cases.json`;
// `own_network_tests` below, `tests/own-network.mjs` and the phone's
// `OwnNetworkTest` all read it, so the three cannot drift apart unnoticed.
//
// Judged by spelling alone: nothing is looked up, no DNS, no network call.

/// What the owner sees when an address is refused - one sentence, so the
/// link line ("Offline — <first sentence>") shows all of it. Checked against
/// the `message` in own-network-cases.json. The phone's `OwnNetwork.MESSAGE`
/// (`phone_message` there) shares its first half and names only the .ts.net
/// and .nord names, the only ones the phone can connect to.
pub(crate) const OWN_NETWORK_MESSAGE: &str = "Atlas's address {address} is not on your own \
     networks, so this app will not send your pairing key there: use this PC (localhost), your \
     home network (an address like 192.168.x.x or 10.x.x.x, or a name ending in .local), \
     Tailscale (a name ending in .ts.net) or NordVPN Meshnet (a name ending in .nord).";

/// Name endings that only the owner's own networks answer - the backend's
/// `_OWN_SUFFIXES`.
const OWN_SUFFIXES: [&str; 5] = [".local", ".lan", ".home.arpa", ".ts.net", ".nord"];

/// `None` when `base` (a whole address, `http://host:port`) is on the
/// owner's own networks, else the sentence saying why it is refused.
///
/// Two readings of the host must BOTH pass, the way the backend judges both
/// `urlsplit`'s host and the one urllib dials: a plain split of the text as
/// typed, and the host `reqwest::Url` parses - the parser the requests
/// themselves use, which also decodes `%6c`-escapes and reads `3232235777`
/// as 192.168.1.1. So an address one of them misreads cannot slip past the
/// other.
pub(crate) fn own_network_problem(base: &str) -> Option<String> {
    let base = base.trim().trim_end_matches('/');
    let typed = typed_host(base);
    // `host_str` gives an IPv6 address in its brackets; the check wants it
    // without, like the typed reading.
    let dialled = reqwest::Url::parse(base).ok().and_then(|url| {
        url.host_str().map(|h| {
            h.strip_prefix('[')
                .and_then(|h| h.strip_suffix(']'))
                .unwrap_or(h)
                .to_string()
        })
    });
    match (typed, dialled) {
        (Some(t), Some(d)) if own_network_host(t) && own_network_host(&d) => None,
        _ => Some(own_network_message(base)),
    }
}

/// [`OWN_NETWORK_MESSAGE`] for `base`, which is shown as typed - unless it
/// holds something that must not be repeated back (a user name or password
/// written into it, "me:pw@...", or a space), when the sentence leaves the
/// address out.
fn own_network_message(base: &str) -> String {
    let unshown = base.is_empty()
        || base
            .chars()
            .any(|c| c == '@' || c.is_whitespace() || c.is_control());
    if unshown {
        OWN_NETWORK_MESSAGE.replace("{address} ", "")
    } else {
        OWN_NETWORK_MESSAGE.replace("{address}", base)
    }
}

/// The host as the address is written: after `scheme://`, up to the first
/// `/`, `?`, `#` or `\`, without a `:port`, and without IPv6's brackets.
/// `None` when that is not one host (an unbracketed IPv6 address, which
/// reads as a host and a port, or a port that is not a number).
fn typed_host(base: &str) -> Option<&str> {
    let rest = base.split_once("://").map_or(base, |(_, rest)| rest);
    let authority = rest.split(['/', '?', '#', '\\']).next().unwrap_or("");
    let (host, port) = if let Some(inner) = authority.strip_prefix('[') {
        let (host, after) = inner.split_once(']')?;
        if after.is_empty() {
            (host, None)
        } else {
            (host, Some(after.strip_prefix(':')?))
        }
    } else {
        match authority.split_once(':') {
            Some((host, port)) => (host, Some(port)),
            None => (authority, None),
        }
    };
    if let Some(port) = port {
        if !port.is_empty() && !port.bytes().all(|b| b.is_ascii_digit()) {
            return None;
        }
    }
    Some(host).filter(|h| !h.is_empty())
}

/// Is `host` this PC or on one of the owner's own networks? The backend's
/// `_own_network`, line for line:
///
/// - an address (in any spelling the operating system would still dial -
///   `3232235777`, `0xc0a80101`, `10.1` - judged as that address) must be in
///   127.0.0.0/8, ::1, 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, fc00::/7
///   (which holds Tailscale's fd7a:115c:a1e0::/48) or 100.64.0.0/10
///   (Tailscale and NordVPN Meshnet). Link-local (169.254.x.x, fe80::) is
///   not on the list, the same as the backend;
/// - a name must be `localhost`, a single word with no dot (a home-network
///   name such as `nas`, which the home router answers), or end in `.local`,
///   `.lan`, `.home.arpa`, `.ts.net` or `.nord`.
pub(crate) fn own_network_host(host: &str) -> bool {
    let lowered = host.trim().to_lowercase();
    let host = lowered.trim_end_matches('.');
    if host.is_empty() {
        return false;
    }
    if let Some(ip) = host_address(host) {
        return own_address(ip);
    }
    if !plain_name(host) {
        return false; // an odd IPv6 form, an "@", a space, a "%"...
    }
    if host == "localhost" || !host.contains('.') {
        return true;
    }
    OWN_SUFFIXES.iter().any(|suffix| host.ends_with(suffix))
}

/// The address `host` denotes, or `None` when it is a name - the backend's
/// `_as_address`: the usual spellings first, then the old numeric forms
/// `inet_aton` reads (each part must start with a digit and hold only hex
/// digits, `x` or dots, as glibc's does - `u64::from_str_radix` would take a
/// leading `+` that inet_aton refuses).
fn host_address(host: &str) -> Option<std::net::IpAddr> {
    use std::net::{IpAddr, Ipv4Addr};

    let ip = match host.parse::<IpAddr>() {
        Ok(ip) => ip,
        Err(_) => {
            let numeric = host.split('.').all(|part| {
                part.starts_with(|c: char| c.is_ascii_digit())
                    && part.chars().all(|c| c.is_ascii_hexdigit() || c == 'x')
            });
            if !numeric {
                return None;
            }
            IpAddr::V4(Ipv4Addr::from(inet_aton(host)?))
        }
    };
    Some(match ip {
        IpAddr::V6(v6) => v6.to_ipv4_mapped().map_or(ip, IpAddr::V4),
        v4 => v4,
    })
}

/// The backend's `_OWN_NETS`.
fn own_address(ip: std::net::IpAddr) -> bool {
    match ip {
        std::net::IpAddr::V4(v4) => {
            let [a, b, _, _] = v4.octets();
            a == 127
                || a == 10
                || (a == 172 && (16..=31).contains(&b))
                || (a == 192 && b == 168)
                || (a == 100 && (64..=127).contains(&b))
        }
        std::net::IpAddr::V6(v6) => v6.is_loopback() || (v6.octets()[0] & 0xfe) == 0xfc,
    }
}

/// The backend's `_NAME_RE`, `^[\w-]+(\.[\w-]+)*$`: words of letters,
/// digits, `_` or `-`, joined by single dots.
fn plain_name(host: &str) -> bool {
    host.split('.').all(|label| {
        !label.is_empty()
            && label
                .chars()
                .all(|c| c.is_alphanumeric() || c == '_' || c == '-')
    })
}

/// Shared secret for `X-Jarvis-Token`, read once from the environment.
///
/// `JARVIS_TOKEN` wins; `HUD_TOKEN` is accepted as the name the server itself
/// uses. Reading it here keeps it out of the pages the shell controls — the
/// quickbar, the widget, settings and the Brain never see it.
///
/// It is NOT true that the token never enters WebView2 memory, and this
/// comment used to claim that. `hud_bootstrap.js` substitutes the real value
/// into the HUD window's initialisation script, so any script in that
/// vendored page can read `window.JARVIS.token`. That is a deliberate
/// trade — the page needs a token to talk to the backend at all, and the
/// alternative was a second copy persisted in its localStorage — but it is
/// an exposure, and describing it as impossible is how the next person
/// builds something on a guarantee that is not there.
fn jarvis_token() -> Option<&'static String> {
    static TOKEN: OnceLock<Option<String>> = OnceLock::new();
    TOKEN
        .get_or_init(|| {
            ["JARVIS_TOKEN", "HUD_TOKEN"]
                .iter()
                .find_map(|name| std::env::var(name).ok())
                .map(|t| t.trim().to_string())
                .filter(|t| !t.is_empty())
        })
        .as_ref()
}

// ---------------------------------------------------------------------------
// Small helpers shared across the crate
// ---------------------------------------------------------------------------

/// Milliseconds since the Unix epoch.
fn now_ms() -> u128 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis())
        .unwrap_or_default()
}

/// Raises a Windows toast, logging (but swallowing) any failure — a missing
/// notification permission must never break the calling flow.
pub fn notify(app: &AppHandle, title: &str, body: &str) {
    use tauri_plugin_notification::NotificationExt;

    let body = short_toast(body);
    if let Err(err) = app.notification().builder().title(title).body(body).show() {
        eprintln!("[jarvis] notification failed: {err}");
    }
}

/// [`notify`], but only when this news is new: `value` is compared with what
/// was last said under `key` (kept in the settings store), so a finding that
/// still holds at the next start is not announced again. A store that cannot
/// be opened announces rather than staying quiet.
pub fn notify_once(app: &AppHandle, key: &str, value: &str, title: &str, body: &str) {
    use tauri_plugin_store::StoreExt;
    let store = app.store(SETTINGS_STORE).ok();
    let said = store
        .as_ref()
        .and_then(|s| s.get(key))
        .and_then(|v| v.as_str().map(str::to_string));
    if !is_news(said.as_deref(), value) {
        return;
    }
    if let Some(store) = &store {
        store.set(key, serde_json::Value::String(value.to_string()));
        let _ = store.save();
    }
    notify(app, title, body);
}

/// Forgets what [`notify_once`] last said under `key`, so the same finding
/// is announced again if it comes back after being fixed.
pub fn forget_said(app: &AppHandle, key: &str) {
    use tauri_plugin_store::StoreExt;
    if let Ok(store) = app.store(SETTINGS_STORE) {
        if store.delete(key) {
            let _ = store.save();
        }
    }
}

fn is_news(said: Option<&str>, now: &str) -> bool {
    said != Some(now)
}

#[cfg(test)]
mod notify_once_tests {
    #[test]
    fn the_same_news_is_said_once() {
        assert!(super::is_news(None, "0.3.1"));
        assert!(!super::is_news(Some("0.3.1"), "0.3.1"));
        assert!(super::is_news(Some("0.3.1"), "0.3.2"));
    }
}

/// The longest body a Windows toast is given. The full words stay where the
/// notice came from, in the app.
const TOAST_BODY_MAX: usize = 200;

/// `body` cut to a short toast, at a word where there is one. Every sender goes
/// through [`notify`], so this covers them all.
fn short_toast(body: &str) -> String {
    if body.chars().count() <= TOAST_BODY_MAX {
        return body.to_string();
    }
    let cut: String = body.chars().take(TOAST_BODY_MAX - 1).collect();
    let cut = match cut.rfind(char::is_whitespace) {
        Some(at) if at > cut.len() / 2 => &cut[..at],
        _ => cut.as_str(),
    };
    format!("{}\u{2026}", cut.trim_end())
}

#[cfg(test)]
mod short_toast_tests {
    use super::{short_toast, TOAST_BODY_MAX};

    #[test]
    fn a_long_body_is_cut_and_a_short_one_is_not() {
        assert_eq!(short_toast("Done."), "Done.");
        let long = "pull request waiting; ".repeat(50);
        let short = short_toast(&long);
        assert!(short.chars().count() <= TOAST_BODY_MAX);
        assert!(short.ends_with('\u{2026}'));
    }
}

/// What a toast says while App lock or "Hide memory lists and chat history"
/// is on and the words could carry private detail: nothing but this. The
/// title stays; the detail is one click away, behind the lock.
pub const LOCKED_TOAST_BODY: &str =
    "Open Atlas to see what happened - it will ask you to unlock it first.";

/// Where a failure toast points for the details the toast leaves out.
pub const DETAILS_IN_LOG: &str = "Details: Settings, More options, Open the log folder.";
/// The same, for a failure that also leaves a crash note (a backend crash or
/// hang, or Jarvis Desktop failing to start it).
pub const DETAILS_IN_CRASH_NOTES: &str =
    "Details are in the crash notes: Settings, More options (and the log folder).";

/// Which "where to look" line a failure toast carries.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Details {
    Log,
    CrashNotes,
}

/// True while a toast must not carry private detail: App lock is on, or the
/// Brain's private lists are still hidden (the same two conditions the
/// approval toast reads, `stream.rs` `toast_words`).
pub fn toast_privacy_on(app: &AppHandle) -> bool {
    crate::lock::current(app).app_lock || crate::lock::private_hidden(app)
}

/// The body of a failure toast, as plain words: what went wrong in Atlas's
/// own sentence, then where the details are. Never the raw error - that goes
/// to the log, scrubbed, by [`notify_failed`]. While `locked`, only
/// [`LOCKED_TOAST_BODY`]. Pure, so it is tested.
pub fn failure_body(locked: bool, plain: &str, details: Details) -> String {
    if locked {
        return LOCKED_TOAST_BODY.to_string();
    }
    let hint = match details {
        Details::Log => DETAILS_IN_LOG,
        Details::CrashNotes => DETAILS_IN_CRASH_NOTES,
    };
    let plain = plain.trim();
    if plain.is_empty() {
        hint.to_string()
    } else {
        format!("{plain} {hint}")
    }
}

/// A toast for something that failed. `plain` is Atlas's own sentence;
/// `raw` is the system's error text, which is kept OUT of the toast (it can
/// hold file paths, addresses or a user name) and written to the log,
/// scrubbed. App lock or hidden private lists: the generic
/// [`LOCKED_TOAST_BODY`].
pub fn notify_failed(app: &AppHandle, title: &str, plain: &str, raw: &str, details: Details) {
    crate::logfile::log(&format!(
        "[jarvis] {title}: {}",
        crate::crash_notes::scrub(raw.trim())
    ));
    notify(
        app,
        title,
        &failure_body(toast_privacy_on(app), plain, details),
    );
}

/// A toast whose words may carry detail of the owner's own (what was
/// stopped, what a look was about): [`LOCKED_TOAST_BODY`] - or `locked_body`
/// when a safer sentence is given - while App lock or hidden private lists
/// are on.
pub fn notify_guarded(app: &AppHandle, title: &str, body: &str, locked_body: Option<&str>) {
    let locked = toast_privacy_on(app);
    notify(app, title, &guarded_body(locked, body, locked_body));
}

/// The pure half of [`notify_guarded`].
pub fn guarded_body(locked: bool, body: &str, locked_body: Option<&str>) -> String {
    if locked {
        locked_body.unwrap_or(LOCKED_TOAST_BODY).to_string()
    } else {
        body.to_string()
    }
}

// ---------------------------------------------------------------------------
// Desktop capture
// ---------------------------------------------------------------------------

/// Where the pointer is, in the virtual-screen coordinate space.
///
/// `None` on any platform that is not Windows, and on any failure - callers
/// fall back to the primary display, which is what they did before.
fn cursor_point() -> Option<(i32, i32)> {
    #[cfg(windows)]
    {
        use windows_sys::Win32::Foundation::POINT;
        use windows_sys::Win32::UI::WindowsAndMessaging::GetCursorPos;
        let mut p = POINT { x: 0, y: 0 };
        // SAFETY: `p` is a valid, writable POINT for the duration of the call,
        // which is the function's only requirement.
        if unsafe { GetCursorPos(&mut p) } != 0 {
            return Some((p.x, p.y));
        }
        None
    }
    #[cfg(not(windows))]
    {
        None
    }
}

/// Grabs the display under the pointer, encodes it as JPEG and returns a
/// base64 data URI.
///
/// **Nothing calls this any more, and nothing should hand its picture to a
/// model** (checked 2026-09-29, screen safety): "Look at this" and "Watch
/// with me" ask the PC's backend for their picture (`look.rs`; the backend's
/// `jarvis_screen_win.capture`), because only the backend knows the owner's
/// "Never look at" list and paints those windows, private browser windows and
/// keys, passwords and card numbers SOLID BLACK before anything reads the
/// picture (docs/JARVIS-API.md 62.13). This whole-monitor grab knows none of
/// that. `capture_screen` below is not in `lib.rs`'s command list. If it is
/// ever wired to something that shows a picture to a model, the same
/// cleaning must come first.
///
/// Split out of the command so the `Alt+Shift+S` hotkey can run it on a worker
/// thread without going through the IPC layer.
pub fn capture_primary_display() -> Result<CapturePayload, String> {
    use image::{codecs::jpeg::JpegEncoder, ExtendedColorType, ImageEncoder};
    use xcap::Monitor;

    let started = Instant::now();

    let monitors = Monitor::all().map_err(|e| format!("unable to enumerate displays: {e}"))?;
    if monitors.is_empty() {
        return Err("no display was reported by the compositor".to_string());
    }
    // The monitor under the pointer, not the primary one. "Capture my screen"
    // means the screen being looked at, and on a two-monitor desk the hotkey
    // was firing while the owner worked on the secondary and handing back a
    // picture of the other one - with no indication it had done so.
    //
    // Falls back to primary, then to the first display: `is_primary` is
    // fallible in xcap, and a display that will not answer that question is
    // not a reason to capture nothing.
    let monitor = cursor_point()
        .and_then(|(x, y)| Monitor::from_point(x, y).ok())
        .or_else(|| {
            monitors
                .iter()
                .find(|m| m.is_primary().unwrap_or(false))
                .cloned()
        })
        .unwrap_or_else(|| monitors[0].clone());
    let monitor = &monitor;

    let frame = monitor
        .capture_image()
        .map_err(|e| format!("desktop capture failed: {e}"))?;

    let (raw_width, raw_height) = (frame.width(), frame.height());
    if raw_width == 0 || raw_height == 0 {
        return Err("the compositor returned an empty frame".to_string());
    }

    // Rebuilt from raw bytes so this stays independent of which `image` version
    // the capture crate links against.
    let rgba = image::RgbaImage::from_raw(raw_width, raw_height, frame.into_raw())
        .ok_or_else(|| "captured frame had an unexpected buffer length".to_string())?;

    let mut rgb = image::DynamicImage::ImageRgba8(rgba).to_rgb8();

    if rgb.width() > MAX_CAPTURE_WIDTH {
        let height =
            ((MAX_CAPTURE_WIDTH as u64 * rgb.height() as u64) / rgb.width() as u64).max(1) as u32;
        rgb = image::imageops::resize(
            &rgb,
            MAX_CAPTURE_WIDTH,
            height,
            image::imageops::FilterType::Triangle,
        );
    }

    let (width, height) = (rgb.width(), rgb.height());
    let mut jpeg: Vec<u8> = Vec::with_capacity(512 * 1024);
    JpegEncoder::new_with_quality(&mut jpeg, JPEG_QUALITY)
        .write_image(rgb.as_raw(), width, height, ExtendedColorType::Rgb8)
        .map_err(|e| format!("JPEG encoding failed: {e}"))?;

    let bytes = jpeg.len();
    let data_uri = format!("data:image/jpeg;base64,{}", BASE64.encode(&jpeg));

    Ok(CapturePayload {
        data_uri,
        width,
        height,
        bytes,
        elapsed_ms: started.elapsed().as_millis(),
        captured_at: now_ms(),
    })
}

/// Grabs the primary display and returns it as a base64 JPEG data URI.
///
/// Runs on a blocking worker so the WebView2 message loop is never stalled by
/// the grab-and-encode round trip.
#[tauri::command]
pub async fn capture_screen() -> Result<CapturePayload, String> {
    tauri::async_runtime::spawn_blocking(capture_primary_display)
        .await
        .map_err(|e| format!("capture worker panicked: {e}"))?
}

// ---------------------------------------------------------------------------
// Health checks
// ---------------------------------------------------------------------------

/// Probes one endpoint and shapes the outcome into a [`ServiceStatus`].
///
/// Nothing here reads a body any more. The one body that was read - Ollama's
/// own tag list, for a "N model(s) loaded" line - came off a direct probe of
/// `OLLAMA_URL`, which since 2026-10-13 is not asked at all: the owner's
/// everyday lane runs on another port, and only the backend knows which
/// address the model is really on. See [`check_server_health`].
async fn probe(
    client: &reqwest::Client,
    id: &'static str,
    name: &'static str,
    url: String,
    headers: Option<reqwest::header::HeaderMap>,
) -> ServiceStatus {
    let started = Instant::now();

    // Atlas is not unauthenticated. Probing it bare meant `_origin_ok` fell
    // through to its `X-Jarvis-Client` check — reqwest sends no Origin — and
    // answered 403 every time, so the core dot read "unhealthy" against a
    // perfectly healthy server.
    let request = match headers {
        Some(headers) => client.get(&url).headers(headers),
        None => client.get(&url),
    };

    match request.send().await {
        Ok(response) => {
            let status = response.status();
            let latency_ms = started.elapsed().as_millis();
            // Kept for the one caller that reads a field out of it -
            // `check_server_health` and `/api/status`'s own `ollama`. No
            // window draws it: the "N model(s) loaded" line it used to feed
            // came off a direct probe of the wrong port.
            let payload = response.json::<serde_json::Value>().await.ok();
            ServiceStatus {
                id,
                name,
                url,
                online: status.is_success(),
                model_online: None,
                http_status: Some(status.as_u16()),
                latency_ms,
                detail: if status.is_success() {
                    format!("online — HTTP {} in {latency_ms} ms", status.as_u16())
                } else {
                    format!("reachable but unhealthy — HTTP {}", status.as_u16())
                },
                payload,
                optional: false,
            }
        }
        Err(err) => {
            let detail = if err.is_timeout() {
                format!("no answer within {} ms", HEALTH_TIMEOUT.as_millis())
            } else if err.is_connect() {
                "offline — nothing is listening on this port".to_string()
            } else {
                format!("unreachable — {err}")
            };
            ServiceStatus {
                id,
                name,
                url,
                online: false,
                model_online: None,
                http_status: None,
                latency_ms: started.elapsed().as_millis(),
                detail,
                payload: None,
                optional: false,
            }
        }
    }
}

/// Pings the local Atlas backend and the cloud lane's own state, and returns a
/// structured report. Both are probed concurrently, so the command costs
/// roughly one timeout in the worst case rather than two.
///
/// **Ollama is not probed directly, and the report is handed the backend's own
/// answer instead.** Until 2026-10-13 this asked `OLLAMA_URL/api/tags` -
/// `http://127.0.0.1:11434` - while the backend asks the lane the model is
/// really on, `OLLAMA_URL` from the owner's environment. His everyday lane
/// runs on `127.0.0.1:11436`, so the two disagreed about the same word, and
/// the one the app drew was the wrong one. `GET /api/status` carries `ollama`,
/// the backend's own reachability check of the address it actually uses
/// (`jarvis_hud.py`, `_reachable(OLLAMA_URL + "/api/tags")`), so this reads it
/// from the answer it already asked for. A backend too old to have the field
/// is reported as unknown, never as down.
///
/// An unreachable backend is an error here rather than a report with a made-up
/// Ollama line: "the PC did not answer" is not evidence about its model, and a
/// caller that drew one from it would be inventing it.
#[tauri::command]
pub async fn check_server_health(app: AppHandle) -> Result<HealthReport, String> {
    let client = reqwest::Client::builder()
        .timeout(HEALTH_TIMEOUT)
        .connect_timeout(HEALTH_TIMEOUT)
        // These loopback services; a proxy would only get in the way.
        .no_proxy()
        // Never follow a redirect: reqwest would carry X-Jarvis-Token to
        // wherever it points (apps security audit L1).
        .redirect(reqwest::redirect::Policy::none())
        .build()
        .map_err(|e| format!("unable to build the HTTP client: {e}"))?;

    // A refused address: Atlas is not asked at all (the probe below would
    // only fail on the empty base), and the sentence says why.
    require_base_allowed(&app)?;
    let base = jarvis_base(&app);
    let headers = jarvis_headers(&app).ok();
    let (jarvis, cloud_lane) = tokio::join!(
        probe(
            &client,
            "jarvis",
            "Atlas Core",
            format!("{base}/api/status"),
            headers.clone(),
        ),
        // The cloud escalation lane's real state - not a proxy on :4000. It is
        // the backend that owns the lane's key and monthly limit, so the
        // backend is what is asked; this is a read, and a lane that is not set
        // up answers "nothing to use" rather than failing.
        probe(
            &client,
            "cloud_lane",
            "Cloud model",
            format!("{base}{CLOUD_LANE_STATUS_PATH}"),
            headers,
        ),
    );

    if !jarvis.online {
        return Err(format!(
            "the Atlas backend did not answer at {base} — {}",
            jarvis.detail
        ));
    }

    // The backend's own field, read off the probe above (`jarvis` holds the
    // parsed body).
    let ollama_field = jarvis
        .payload
        .as_ref()
        .and_then(|body| body.get("ollama"))
        .and_then(|v| v.as_bool());
    let mut ollama = ollama_status(ollama_field, jarvis.latency_ms);
    explain_model_row(&mut ollama, jarvis.payload.as_ref());

    // The cloud lane is optional: not set up is the normal state, so it does
    // not turn every status check into "2/3 online - offline: Cloud model".
    let mut cloud_lane = cloud_lane;
    cloud_lane.optional = true;
    if !cloud_lane.online {
        cloud_lane.detail = format!(
            "not answering — only needed if you set up a cloud model ({})",
            cloud_lane.detail
        );
    }

    let services = vec![jarvis, ollama, cloud_lane];
    let (online_count, total_count, summary) = summarise_health(&services);
    Ok(HealthReport {
        checked_at: now_ms(),
        all_online: all_measured_online(online_count, total_count, ollama_field),
        online_count,
        total_count,
        summary,
        services,
    })
}

/// The "Ollama" row of a health report, from the backend's own `ollama` field.
///
/// `Some(true)` - the model is there. `Some(false)` - it is not, and that is
/// the only value anything warns on. `None` - the backend answered without the
/// field, which an older one does: the row says "unknown" and counts as
/// answering, because nothing has said it is down. An app that drew a warning
/// out of an absent field would be inventing the fact - see the same rule in
/// `jarvis-desktop/src/lane-warning.js`.
///
/// There is no HTTP status here: this row is not a probe of its own, so it has
/// no response code to report, and `url` says where it came from instead of
/// printing an address this shell never asked.
fn ollama_status(field: Option<bool>, latency_ms: u128) -> ServiceStatus {
    let (online, detail) = match field {
        Some(true) => (
            true,
            format!("online — the PC answered for its local model in {latency_ms} ms"),
        ),
        Some(false) => (
            false,
            "not running — the PC is answering, its own model server is not".to_string(),
        ),
        None => (
            true,
            "unknown — this PC's backend does not report whether its model is running".to_string(),
        ),
    };
    ServiceStatus {
        id: "ollama",
        name: "Ollama",
        url: "/api/status (the backend's own check)".to_string(),
        online,
        model_online: field,
        http_status: None,
        latency_ms,
        detail,
        payload: None,
        optional: false,
    }
}

/// Adds why, from `/api/status`'s `ollama_state`: "model missing" and "could
/// not check" read differently from "not running". The row's payload carries
/// the state for `lane-warning.js`. A backend without the field changes nothing.
fn explain_model_row(row: &mut ServiceStatus, body: Option<&serde_json::Value>) {
    let Some(state) = body
        .and_then(|b| b.get("ollama_state"))
        .and_then(|v| v.as_str())
    else {
        return;
    };
    let model = body
        .and_then(|b| b.get("ollama_model"))
        .and_then(|v| v.as_str())
        .unwrap_or_default();
    match state {
        "model_missing" => {
            row.detail =
                format!("model missing — its server is answering, but does not have {model}");
        }
        "unknown" => {
            row.detail = "could not check the local model just now".to_string();
        }
        "loading" => {
            row.detail = "loading the model - this can take a minute".to_string();
        }
        _ => {}
    }
    row.payload = Some(serde_json::json!({ "state": state, "model": model }));
}

/// The state of the model lane the PC's chat uses - `GET /api/model-lanes`.
///
/// WHAT THIS IS FOR. The standing "the local model isn't running" line the bar
/// and the widget draw (PR #409) used to do nothing at all. The owner has
/// decided it should offer ONE action: start the lane that is down. This reads
/// what that action would do - whether the lane answers, whether this PC even
/// has the task, and, while a start is in flight, how long it has been and how
/// long is left.
///
/// Read through Rust, not from the window, for the same reason every other call
/// is: the page holds no token (`hud_proxy.rs`), and the desktop's windows are
/// not the backend's origin.
///
/// A backend too old to have the route answers 404, and that is reported as
/// "unknown" rather than as a fault: an app that treated a missing route as "the
/// lane is down" would draw a warning out of nothing, which is the rule
/// `lane-warning.js` already follows for an absent field.
#[tauri::command]
pub async fn read_model_lane(app: AppHandle) -> Result<serde_json::Value, String> {
    const PATH: &str = "/api/model-lanes";
    require_base_allowed(&app)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(HEALTH_TIMEOUT))?
        .get(format!("{base}{PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| crate::plain_errors::unreachable_words(e.is_connect(), e.is_timeout()))?;
    let status = response.status();
    let detail = response.text().await.unwrap_or_default();
    if status.is_success() {
        return Ok(serde_json::from_str(&detail).unwrap_or(serde_json::Value::Null));
    }
    if status.as_u16() == 404 {
        return Err(format!(
            "this Atlas backend has no `{PATH}` route - apply the backend \
             patches (model-lanes.patch) to turn it on"
        ));
    }
    Err(server_sentence(status.as_u16(), PATH, &detail))
}

/// Ask the PC to start the model lane that is down - `POST
/// /api/model-lanes/start`.
///
/// THE ONE ACTION RUNS THE OWNER'S OWN WINDOWS TASK, and the PC is what runs
/// it: this sends an empty body and nothing else. There is no command line
/// here, no `ollama serve`, and no task name - the backend looks the task up on
/// that PC, by the half of its name a rename does not touch, so a lane on
/// another port or a renamed task is still started correctly.
///
/// A 202 IS NOT SUCCESS. The backend says "starting" and then watches the lane
/// until it answers or runs out of time; the caller reads
/// [`read_model_lane`] until it settles. Treating this reply as "it is up"
/// would be exactly the button that reports success and changes nothing.
#[tauri::command]
pub async fn start_model_lane(app: AppHandle) -> Result<serde_json::Value, String> {
    const PATH: &str = "/api/model-lanes/start";
    require_base_allowed(&app)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(HEALTH_TIMEOUT))?
        .post(format!("{base}{PATH}"))
        .headers(jarvis_headers(&app)?)
        // An empty object: the route deliberately takes no options, so no
        // client can start a lane the chat is not on, and nothing can start
        // both lanes at once.
        .json(&serde_json::json!({}))
        .send()
        .await
        .map_err(|e| crate::plain_errors::unreachable_words(e.is_connect(), e.is_timeout()))?;
    let status = response.status();
    let detail = response.text().await.unwrap_or_default();
    let body: serde_json::Value = serde_json::from_str(&detail).unwrap_or(serde_json::Value::Null);
    if status.is_success() {
        return Ok(body);
    }
    if status.as_u16() == 404 {
        return Err(format!(
            "this Atlas backend has no `{PATH}` route - apply the backend \
             patches (model-lanes.patch) to turn it on"
        ));
    }
    // A refusal (409) and a task the PC would not start (502) both carry the
    // backend's own plain sentence, which is what the owner is shown: it says
    // why, and the warning stays standing either way.
    if let Some(said) = body
        .get("error")
        .or_else(|| body.get("message"))
        .and_then(|v| v.as_str())
    {
        if !said.trim().is_empty() {
            return Err(said.to_string());
        }
    }
    Err(server_sentence(status.as_u16(), PATH, &detail))
}

/// Whether Atlas starts the model lane itself when it finds it down - `POST
/// /api/model-lanes/auto`.
///
/// THIS IS THE OWNER'S OWN SWITCH, and it is the answer to the one thing an
/// automatic restart cannot know: a dead process carries no intent, so "it
/// crashed" and "I closed it on purpose" look exactly alike from here. OFF is
/// immediate and only narrows what Atlas does; ON is the same action the
/// button beside it takes in the same second, so neither direction raises a
/// card. The whole argument is in `backend/jarvis_model_lanes.py`'s header,
/// `docs/ARCHITECTURE.md` §8 and `docs/JARVIS-API.md` §137.3.
///
/// One fact about this PC's one lane, and the body says nothing else: there is
/// no lane name in it, so no client can aim this at another lane.
#[tauri::command]
pub async fn set_model_lane_auto(app: AppHandle, on: bool) -> Result<serde_json::Value, String> {
    const PATH: &str = "/api/model-lanes/auto";
    require_base_allowed(&app)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(HEALTH_TIMEOUT))?
        .post(format!("{base}{PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "on": on }))
        .send()
        .await
        .map_err(|e| crate::plain_errors::unreachable_words(e.is_connect(), e.is_timeout()))?;
    let status = response.status();
    let detail = response.text().await.unwrap_or_default();
    let body: serde_json::Value = serde_json::from_str(&detail).unwrap_or(serde_json::Value::Null);
    if status.is_success() {
        return Ok(body);
    }
    if status.as_u16() == 404 {
        return Err(format!(
            "this Atlas backend has no `{PATH}` route - apply the backend \
             patches (model-lanes.patch) to turn it on"
        ));
    }
    // The backend's own sentence, when it sent one: it says what happened, and
    // the switch is left exactly as it was.
    if let Some(said) = body
        .get("error")
        .or_else(|| body.get("message"))
        .and_then(|v| v.as_str())
    {
        if !said.trim().is_empty() {
            return Err(said.to_string());
        }
    }
    Err(server_sentence(status.as_u16(), PATH, &detail))
}

/// Whether a report may say everything is well: every counted service
/// answered, AND the backend's own field measured its model server as up.
///
/// `None` is an older backend that never reported the field, and "not
/// measured" is not "all online" - so it is `false`, exactly like a model the
/// backend named as down. [`HealthReport::all_online`] is the only caller.
pub(crate) fn all_measured_online(
    online_count: usize,
    total_count: usize,
    model: Option<bool>,
) -> bool {
    online_count == total_count && model == Some(true)
}

/// The counts and the one-line summary.
///
/// **"All N services online" is gone (2026-11-13).** The count came from
/// probes that only prove something answered, and the model row counted as
/// online whenever the backend said nothing - so a PC whose model server was
/// down, or never measured, could read as every service healthy. That is the
/// owner's own complaint, in his words: "3 of 3 services are running but
/// jarvis is still not replying properly". The summary now says only what was
/// measured: that Atlas answered, and what the backend's own `ollama` field
/// said about its model server - answering, not answering, or not reported.
///
/// Nothing here asks anything. The model verdict rides on the row as
/// [`ServiceStatus::model_online`], filled by [`ollama_status`] from the
/// `/api/status` body [`check_server_health`] already fetched - one cached
/// reading of a value the app already polls, never a second request and never
/// a model generation.
///
/// An optional service (the cloud escalation lane) is counted only when it
/// answers; when it does not, the summary says so in a separate, calm sentence
/// instead of listing it as offline.
pub(crate) fn summarise_health(services: &[ServiceStatus]) -> (usize, usize, String) {
    let counted: Vec<&ServiceStatus> = services
        .iter()
        .filter(|s| !s.optional || s.online)
        .collect();
    let online_count = counted.iter().filter(|s| s.online).count();
    let total_count = counted.len();
    let offline: Vec<&str> = counted
        .iter()
        .filter(|s| !s.online)
        .map(|s| s.name)
        .collect();

    // The model row is the only service this shell does not probe itself: its
    // verdict is the backend's own field, so it has three readings, not two.
    let model = services.iter().find(|s| s.id == "ollama");
    let core_answered = services
        .iter()
        .find(|s| s.id == "jarvis")
        .is_some_and(|s| s.online);

    let mut summary = match model {
        // The backend answered and named its own model server as down. Plain
        // words and no count: the PC is fine while the thing that answers is
        // not, and "all services online" is exactly the sentence that hid it.
        Some(row) if core_answered && row.model_online == Some(false) => {
            "Atlas is reachable, the model server is not answering.".to_string()
        }
        // An older backend answered without the field. It never said the model
        // was fine, so this must not be summarised as fine.
        Some(row) if core_answered && row.model_online.is_none() => {
            "Atlas is reachable; the model server's state is unknown (this PC's \
             backend does not report it)."
                .to_string()
        }
        // Every counted service answered, and the model was measured as up -
        // or this report has no model row to judge.
        _ if offline.is_empty() => {
            if core_answered && model.is_some() {
                "Atlas is reachable and the model server is answering.".to_string()
            } else {
                "Every service this check asked answered.".to_string()
            }
        }
        _ => format!(
            "{online_count}/{total_count} online — offline: {}",
            offline.join(", ")
        ),
    };
    for s in services.iter().filter(|s| s.optional && !s.online) {
        summary.push_str(&format!(
            " {} is not running, which is fine unless you use a cloud model.",
            s.name
        ));
    }
    (online_count, total_count, summary)
}

// ---------------------------------------------------------------------------
// Chat streaming
// ---------------------------------------------------------------------------

/// Shared `reqwest` client settings for talking to the Atlas server.
///
/// There is deliberately no *total* timeout: a chat response is a long-lived
/// body, and `Client::timeout` covers the read as well as the connect, so it
/// would guillotine a long answer mid-sentence.
pub(crate) fn jarvis_client(total_timeout: Option<Duration>) -> Result<reqwest::Client, String> {
    let mut builder = reqwest::Client::builder()
        .connect_timeout(CHAT_CONNECT_TIMEOUT)
        // A loopback service; a proxy would only get in the way.
        .no_proxy()
        // Never follow a redirect: reqwest would carry X-Jarvis-Token to
        // wherever it points (apps security audit L1).
        .redirect(reqwest::redirect::Policy::none());
    if let Some(timeout) = total_timeout {
        builder = builder.timeout(timeout);
    }
    builder
        .build()
        .map_err(|e| format!("unable to build the HTTP client: {e}"))
}

/// `X-Jarvis-Client`, `X-Jarvis-Surface: desktop` and, when configured,
/// `X-Jarvis-Token`.
pub fn jarvis_headers(app: &AppHandle) -> Result<reqwest::header::HeaderMap, String> {
    // Nothing goes anywhere while a refused address is saved - not to it,
    // and not to this PC instead (see `jarvis_base`).
    require_base_allowed(app)?;
    let mut headers = reqwest::header::HeaderMap::new();
    headers.insert(
        "X-Jarvis-Client",
        reqwest::header::HeaderValue::from_static(JARVIS_CLIENT),
    );
    insert_surface_header(&mut headers);
    if let Some(token) = jarvis_token_for(app) {
        let value = reqwest::header::HeaderValue::from_str(&token).map_err(|_| {
            "JARVIS_TOKEN/HUD_TOKEN contains characters that cannot go in a header".to_string()
        })?;
        headers.insert("X-Jarvis-Token", value);
    }
    Ok(headers)
}

/// Opens a chat stream against the Atlas server and forwards each line of the
/// response body to the frontend over `on_event`.
///
/// The request is made from Rust rather than from the WebView on purpose:
///
/// * no CORS and no preflight `OPTIONS` — a native client should not negotiate
///   with a browser sandbox to reach its own loopback service;
/// * the token stays in the backend instead of sitting in JavaScript memory
///   where a script injected into the HUD could read it;
/// * cancelling drops the response future, which drops the connection, which
///   stops the workstation generating tokens nobody is waiting for.
///
/// The future resolves when the body ends, and rejects with the failure text if
/// the request could not be completed — so the frontend learns the terminal
/// state from the promise and never has to infer it from silence.
///
/// Two fields this used to send are gone, because the server never read either.
///
/// `images: [dataUri]` was a sibling of `messages`. `jarvis_hud.py`'s
/// `_build_payload` forwards only `model / messages / stream / temperature /
/// max_tokens` upstream, and `images` appears nowhere in the server at all — so
/// the screenshot was encoded, sent, and dropped. Worse, `has_image` *is* read,
/// and routes the turn to a vision lane: the capture went to a vision model
/// that received no image and answered about nothing. The image now rides
/// inside the user message's content, which is the part the server forwards
/// verbatim, in the OpenAI shape the upstream `/v1/chat/completions` expects.
///
/// `note_target` was invented outright — zero hits in the server. The system
/// message the frontend already sends is the only mechanism that ever worked.
///
/// Chat history (JARVIS-API.md section 18): `messages` go on untouched, so
/// each user turn's `provenance` tag reaches the PC as main.js set it, and
/// `conversation_id` and `device` are added at the top level by
/// [`chat_extras`] - only when well formed, so a bad one is left out rather
/// than sent for the PC to ignore. The PC strips all three before anything
/// reaches a model.
///
/// `temporary: true` (the owner's decision, 2026-09-25; JARVIS-API.md
/// section 18.1) asks for a temporary chat: no memory used, nothing learned,
/// nothing kept. It is sent only to a PC whose `/api/version` says it has
/// one; otherwise nothing is sent and the answer is [`TEMPORARY_UNAVAILABLE`].
///
/// `private: true` (the owner-approved desktop Private toggle, 2026-10-26;
/// JARVIS-API.md section 156) asks for a private chat: a temporary chat plus
/// a strict zero-write, no-tool promise. The server implies the temporary
/// half, so the body carries `private` and never `temporary` too. It is sent
/// only to a PC whose `/api/version` advertises `capabilities.private_chat`;
/// otherwise nothing is sent and the answer is [`PRIVATE_UNAVAILABLE`].
///
/// `cloud_yes: true` (the owner's yes to "Try the cloud model" for THIS one
/// question - jarvis_router.choose()'s gate "offer", docs/JARVIS-API.md,
/// "`offer` in `X-Jarvis-Route`"; backend/cloud-say-yes.patch): never sent
/// as `false`, the same rule `temporary` already follows.
///
/// `attachment` (the owner's decision of 2026-11-09; JARVIS-API.md section
/// 163.6): the ONE file a drop put on the bar, with its base64 bytes. It is
/// an argument on its own rather than a field of `messages` so that the body
/// is built in one place ([`add_chat_attachment`]) and always carries
/// `has_file` beside it - the HUD's own shape (section 163.1). Absent for
/// every ordinary turn, which then sends exactly what it always did.
///
/// Thirteen arguments, six over clippy's line: each is a field main.js already
/// names at the top level of the call (the tests read them there), and
/// folding some into a struct would change that call's shape for nothing.
/// Adds the one chat-mode flag the turn needs: `private`, else `temporary`,
/// else nothing - plus `cloud_yes` when the owner allowed it for this one
/// question. `private` implies temporary on the server, so a private body
/// must never carry `temporary` too; writing the flags here keeps that rule
/// in one place and lets a unit test prove it without an AppHandle.
pub(crate) fn add_chat_mode_flags(
    body: &mut serde_json::Map<String, serde_json::Value>,
    temporary: bool,
    private: bool,
    cloud_yes: bool,
) {
    if private {
        body.insert("private".into(), serde_json::json!(true));
    } else if temporary {
        body.insert("temporary".into(), serde_json::json!(true));
    }
    if cloud_yes {
        body.insert("cloud_yes".into(), serde_json::json!(true));
        // Only the "Send it" press sets `cloud_yes`, so say it was a press:
        // the PC then counts it with the standing cloud switch off.
        body.insert("cloud_tap".into(), serde_json::json!(true));
    }
}

/// The most of a failed local answer the quiet offer's tap sends back for the
/// PC's own re-check (2026-12-12). Long enough for any answer the check could
/// call cut off or looping; short enough that a runaway buffer cannot bloat
/// the request.
pub(crate) const LOCAL_ANSWER_MAX_CHARS: usize = 16_000;

/// The quiet offer's tap (2026-12-12; docs/JARVIS-API.md, "`offer_if_failed`
/// in `X-Jarvis-Route`"): the local answer that FAILED its quick check, sent
/// back as `local_answer` ONLY beside `cloud_yes`, so the PC re-checks it
/// before an easy question may leave. The PC reads it for that check and
/// sends it nowhere; without it, `cloud_yes` keeps an easy question local.
/// Trimmed to [`LOCAL_ANSWER_MAX_CHARS`] characters (never mid-character).
pub(crate) fn add_chat_local_answer(
    body: &mut serde_json::Map<String, serde_json::Value>,
    cloud_yes: bool,
    local_answer: Option<&str>,
) {
    if !cloud_yes {
        return;
    }
    if let Some(answer) = local_answer {
        let kept: String = answer.chars().take(LOCAL_ANSWER_MAX_CHARS).collect();
        body.insert("local_answer".into(), serde_json::json!(kept));
    }
}

/// "Think harder and try again" (2026-12-12): `think: true` asks the PC to
/// think about THIS one question first (`jarvis_thinking.asked_for_this_turn`,
/// the field the phone's "Think" key already sends). Never sent as `false`.
pub(crate) fn add_chat_think(body: &mut serde_json::Map<String, serde_json::Value>, think: bool) {
    if think {
        body.insert("think".into(), serde_json::json!(true));
    }
}

/// "Chat about this project" (2026-12-11; docs/JARVIS-API.md section 88.7): the
/// `project` field, only for a well-formed project id (32 lower-case hex, what
/// the PC's project store makes) and never beside `private` - an Incognito
/// chat uses nothing from memory, so a project could only mislead. Anything
/// else is left out, and the turn is an ordinary one.
pub(crate) fn add_chat_project(
    body: &mut serde_json::Map<String, serde_json::Value>,
    project: Option<&str>,
    private: bool,
) {
    if private {
        return;
    }
    if let Some(id) = project.filter(|id| valid_project_id(id)) {
        body.insert("project".into(), serde_json::json!(id));
    }
}

/// A project id the PC's store makes: exactly 32 lower-case hex characters.
pub(crate) fn valid_project_id(id: &str) -> bool {
    id.len() == 32
        && id
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// The eight kinds a chat accepts (JARVIS-API.md section 163.1): the same
/// list the HUD, every chat window, the quick bar and the PC enforce.
pub(crate) const CHAT_ATTACH_KINDS: [&str; 8] = [
    ".pdf",
    ".docx",
    ".xlsx",
    ".pptx",
    ".md",
    ".markdown",
    ".txt",
    ".csv",
];

/// The most a chat accepts in one file, in bytes (JARVIS-API.md section
/// 163.1). The page shows it as "2.5 MB"; both read this same number.
pub(crate) const CHAT_ATTACH_MAX_BYTES: u64 = 2_500_000;

/// The picture kinds: refused down their own path, with the page's picture
/// sentence, rather than being read here as if they were documents.
const CHAT_ATTACH_PICTURE_KINDS: [&str; 7] =
    [".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".heic"];

/// Longest file name a turn carries. The name is shown on the chip and
/// nowhere else; this only stops an unbounded string riding the IPC.
const CHAT_ATTACH_NAME_MAX: usize = 255;

/// One file the owner dropped on the quick bar, as the page holds it: the
/// base64 of the raw bytes, exactly what the HUD puts on its newest message
/// (JARVIS-API.md section 163.1). It is an ARGUMENT of [`stream_chat`], not a
/// field of the page's own messages, so the body is built in one place and a
/// page cannot post a file without `has_file` beside it.
#[derive(Debug, Clone, serde::Deserialize)]
pub struct ChatAttachment {
    pub name: String,
    pub mime: String,
    pub size: u64,
    pub data: String,
}

/// "1.2 MB", "640 KB", "12 bytes" - the page's own words for a size
/// (`attachSize` in main.js and jarvis_hud.html), so a refusal from either
/// side reads the same.
pub(crate) fn attach_size_words(n: u64) -> String {
    if n >= 1_000_000 {
        format!("{:.1} MB", n as f64 / 1_000_000.0)
    } else if n >= 1_000 {
        format!("{} KB", n / 1_000)
    } else {
        format!("{n} byte{}", if n == 1 { "" } else { "s" })
    }
}

/// What is wrong with this attachment, in the page's own plain words, or
/// `None` when the bar may send it. Checked BEFORE the body is built, so a
/// page bug (or a hand-made IPC call) cannot push a file the PC will refuse.
/// The PC checks all of this again under the `read_files_readonly` gate; this
/// is the second line, not the gate.
pub(crate) fn chat_attachment_problem(att: &ChatAttachment) -> Option<String> {
    if att.name.is_empty() || att.name.len() > CHAT_ATTACH_NAME_MAX {
        return Some("That file has no usable name, so it was not attached.".into());
    }
    let lower = att.name.to_ascii_lowercase();
    let kind = match lower.rfind('.') {
        Some(at) if at > 0 => &lower[at..],
        _ => "",
    };
    if !CHAT_ATTACH_KINDS.contains(&kind) {
        if CHAT_ATTACH_PICTURE_KINDS.contains(&kind) {
            return Some(
                "A picture goes in as a picture: attach it with the picture button, and this PC will read its words. Nothing was read from it here."
                    .into(),
            );
        }
        return Some(
            "Atlas can read PDF, Word, Excel, PowerPoint, Markdown, text and CSV files in a chat, and that one is not a kind Atlas reads."
                .into(),
        );
    }
    if att.size == 0 || att.size > CHAT_ATTACH_MAX_BYTES {
        return Some(format!(
            "That file is {}. Files up to {} can be attached; for bigger ones, put it in a folder Atlas may look in.",
            attach_size_words(att.size),
            attach_size_words(CHAT_ATTACH_MAX_BYTES)
        ));
    }
    if att.data.is_empty() {
        return Some("That file could not be read here.".into());
    }
    None
}

/// Puts ONE file on the NEWEST user message of a `/api/chat` body and sets
/// `has_file: true` beside it - the HUD's own shape (JARVIS-API.md section
/// 163.1). The message is replaced by a COPY, because the page re-sends its
/// whole history on every turn: an attachment left in it would be uploaded
/// again and again. Refuses when the newest message is not a user turn rather
/// than hanging a file on an assistant's answer.
pub(crate) fn add_chat_attachment(
    body: &mut serde_json::Value,
    attachment: ChatAttachment,
) -> Result<(), String> {
    if let Some(problem) = chat_attachment_problem(&attachment) {
        return Err(problem);
    }
    {
        let messages = body
            .get_mut("messages")
            .and_then(|m| m.as_array_mut())
            .filter(|m| !m.is_empty())
            .ok_or_else(|| "There is no question to attach that file to.".to_string())?;
        let newest = messages.last_mut().expect("checked not empty");
        if newest.get("role").and_then(|r| r.as_str()) != Some("user") {
            return Err("There is no question to attach that file to.".to_string());
        }
        let fields = newest
            .as_object_mut()
            .ok_or_else(|| "There is no question to attach that file to.".to_string())?;
        fields.insert(
            "attachment".into(),
            serde_json::json!({
                "name": attachment.name,
                "mime": attachment.mime,
                "size": attachment.size,
                "data": attachment.data,
            }),
        );
    }
    if let Some(fields) = body.as_object_mut() {
        fields.insert("has_file".into(), serde_json::json!(true));
    }
    Ok(())
}

#[allow(clippy::too_many_arguments)]
#[tauri::command]
pub async fn stream_chat(
    app: AppHandle,
    messages: Vec<serde_json::Value>,
    has_image: bool,
    auto: bool,
    conversation_id: Option<String>,
    device: Option<String>,
    temporary: Option<bool>,
    private: Option<bool>,
    cloud_yes: Option<bool>,
    local_answer: Option<String>,
    think: Option<bool>,
    project: Option<String>,
    attachment: Option<ChatAttachment>,
    face_facts: Option<String>,
    on_event: Channel<String>,
) -> Result<(), String> {
    let cancel = app.state::<ChatState>().begin();
    let base = jarvis_base(&app);
    let mut headers = jarvis_headers(&app)?;
    if let Some(value) = face_facts.as_deref().and_then(face_facts_header) {
        headers.insert(JARVIS_FACE_HEADER, value);
    }
    let temporary = temporary == Some(true);
    let private = private == Some(true);
    let cloud_yes = cloud_yes == Some(true);
    // A mode is sent only to a PC that says it has it - an older PC would
    // ignore the flag and use, learn from and keep the chat (or, for private,
    // run a tool and write to disk). Asked before every question, not once:
    // the backend can be updated (or rolled back) while this window is open.
    // Stop during the check stops it, like Stop during the answer. Private
    // wins if a caller somehow sends both, so the stricter mode is the one
    // enforced and the body never carries `temporary` too.
    if private {
        let supported = tokio::select! {
            result = private_chat_supported(&app) => result,
            _ = cancel.notified() => {
                app.state::<ChatState>().finish(&cancel);
                return Ok(());
            }
        };
        if supported != Ok(true) {
            app.state::<ChatState>().finish(&cancel);
            return Err(supported
                .err()
                .unwrap_or_else(|| PRIVATE_UNAVAILABLE.to_string()));
        }
    } else if temporary {
        let supported = tokio::select! {
            result = temporary_chat_supported(&app) => result,
            _ = cancel.notified() => {
                app.state::<ChatState>().finish(&cancel);
                return Ok(());
            }
        };
        if supported != Ok(true) {
            app.state::<ChatState>().finish(&cancel);
            return Err(supported
                .err()
                .unwrap_or_else(|| TEMPORARY_UNAVAILABLE.to_string()));
        }
    }

    let mut payload = serde_json::json!({
        "messages": messages,
        "has_image": has_image,
        "stream": true,
        "auto": auto,
    });
    if let Some(body) = payload.as_object_mut() {
        body.extend(chat_extras(conversation_id.as_deref(), device.as_deref()));
        add_chat_mode_flags(body, temporary, private, cloud_yes);
        add_chat_local_answer(body, cloud_yes, local_answer.as_deref());
        add_chat_think(body, think == Some(true));
        add_chat_project(body, project.as_deref(), private);
        // This build's own facts, for "is there an update?" and "update
        // Atlas" answered in chat (2026-10-26). The value comes from Rust,
        // never from the page: `chat_extras` above keeps only checked page
        // fields, and this is added after it.
        body.insert("desktop".into(), crate::update::desktop_chat_facts(&app));
    }

    // A file dropped on the quick bar (the owner's decision of 2026-11-09;
    // JARVIS-API.md section 163.6). It is the same `/api/chat` body the HUD
    // sends - one file on the newest user message, `has_file: true` beside it
    // - built here because this window's chat is posted by Rust. No new
    // route, no upload, no new permission: the PC still reads the file under
    // its own `read_files_readonly` gate. A refused attachment stops the turn
    // in the page's own words rather than being silently dropped.
    if let Some(file) = attachment {
        if let Err(refusal) = add_chat_attachment(&mut payload, file) {
            app.state::<ChatState>().finish(&cancel);
            return Err(refusal);
        }
    }

    // `notified()` consumes a permit left by `notify_one`, so a cancel that
    // lands before this future is polled still wins the race.
    let outcome = tokio::select! {
        result = pump_chat(&app, base, headers, payload, &on_event) => result,
        _ = cancel.notified() => Ok(()),
    };

    app.state::<ChatState>().finish(&cancel);
    outcome
}

/// Starts the one line on the chat channel that is not part of the answer: the
/// answer's `turn_id`. A unit-separator control character never appears in
/// a server's SSE line, so main.js can split this off before anything tries
/// to read it as text.
pub const TURN_LINE_PREFIX: &str = "\u{1f}jarvis-turn:";

/// The `turn_id` in an `X-Jarvis-Route` header value, if it holds a valid one:
/// exactly 32 lower-case hex characters, what `jarvis_feedback.record_turn`
/// makes. Anything else is ignored rather than passed on.
pub fn turn_id_from_route(header: &str) -> Option<String> {
    let route: serde_json::Value = serde_json::from_str(header).ok()?;
    let id = route.get("turn_id")?.as_str()?;
    valid_turn_id(id).then(|| id.to_string())
}

/// Starts the line on the chat channel that carries `X-Jarvis-Route`'s lane,
/// `where` ("local" / "cloud") and gate - never its reason text, and the
/// memory it used only as fact ids (`memory_ids`, numbers), never words.
/// main.js paints the Local/Cloud badge from it rather than guessing from the
/// model name each chunk carries, which says nothing about where it ran.
pub const ROUTE_LINE_PREFIX: &str = "\u{1f}jarvis-route:";

/// The small JSON object for [`ROUTE_LINE_PREFIX`], from an `X-Jarvis-Route`
/// header value: `lane`, `where`, `gate`, `second_card`, `quick` and
/// `open_settings`, each only when it is a string.
///
/// `second_card` (second-card.patch) is there only on a turn the second
/// graphics card answered, and says why: `"long_context"` or `"vision"`.
/// `where` is still `"local"` then (it is this PC) and `lane` names the model
/// really answering. main.js adds "on the second graphics card" to the model.
///
/// `quick` (answer-memory.js) and `open_settings` (main.js's
/// `openSettingsFromRoute`) are read by the page itself, not by
/// [`quick_intent_from_route`]'s own separate read of the raw header lower
/// in this file - that one decides whether Rust brings the Atlas bar
/// forward; this is what tells the PAGE the same fact, and is a different
/// reader of the same value, not a duplicate mechanism.
pub fn route_line_from_header(header: &str) -> Option<String> {
    let route: serde_json::Value = serde_json::from_str(header).ok()?;
    let mut out = serde_json::Map::new();
    // `quick` (answer-memory.js's "answered on this PC without the AI
    // model" line; pre-existing, since 2026-09-25) and `open_settings`
    // (main.js's openSettingsFromRoute, 2026-09-27's "open <a settings
    // section>" feature) are both read by the page from this same filtered
    // line - bug audit 2026-09-27 found both silently dropped here, so
    // neither ever reached the real app despite passing every test that
    // hands the page a route line directly instead of through this filter.
    // `offer` (main.js's "Try the cloud model" feature) joined the same way,
    // caught before it shipped rather than after (Opus 5.5 re-check style).
    for key in [
        "lane",
        "where",
        "gate",
        "second_card",
        "quick",
        "open_settings",
        // Sharpness or frame rate asked for by voice or chat (jarvis_quick.py,
        // 2026-09-28's Animal options): per device, so this computer
        // applies it to itself (main.js applyFaceTuningFromRoute,
        // animal-shared.js stepTuning). One of a short fixed list of words,
        // checked again on the page; nothing else rides with it.
        "face_tuning",
        "offer",
        // "Forget a time frame" (jarvis_forget_range.py, 2026-09-28): the
        // Brain place main.js opens (openBrainFromRoute) after "forget what
        // you learned last week" filled in its list. Navigation only.
        "open_brain",
        // "Label my chat about the boiler as Home" (jarvis_quick.py,
        // docs/CHAT-TAGS-DESIGN.md section 10): with `open_brain: "history"`
        // the Brain opens History with the search words filled in
        // (`history_q`) and a banner to file the tapped chat under the tag
        // whose id is `file_under` (below: a whole number or a string of
        // one). The page checks both again, and nothing is filed until the
        // owner taps a chat.
        "history_q",
        // "open Notion", "open settings", "open Atlas settings"
        // (jarvis_open.py, the owner's request of 2026-10-10). `open_app` is
        // the program or the `ms-settings:` address, `open_app_kind` says
        // which of the four it is, `open_app_built` says whether the backend
        // named the program itself (read as a boolean below), and
        // `open_app_note` is the one extra sentence for a phrase with two
        // readings. `open_place` is the Atlas Settings section id, and ""
        // means the top of that window - a real answer, so it is passed on
        // exactly as it arrives.
        //
        // Rust reads these itself in [`open_app_from_route`] (the app has to
        // be started here, not by a page); the page reads the same values
        // from this line only for the `jarvis` kind, which is a Settings-window
        // door and not a program.
        "open_app",
        "open_app_kind",
        "open_app_note",
        "open_place",
        // `"crisis"`: the page shows the calm look for that answer.
        "wellbeing",
    ] {
        if let Some(value) = route.get(key).and_then(|v| v.as_str()) {
            out.insert(
                key.to_string(),
                serde_json::Value::String(value.to_string()),
            );
        }
    }
    // "Turn off the floating face" (`app_setting`) and "hide the finance
    // menu" (`menu_visibility`): settings THIS computer keeps, applied by the
    // page (app-settings-route.js, menus). Both are small objects, and both
    // used to be dropped here, so the answer said it was doing it and nothing
    // changed (field test of 2026-12-23). Only short plain words get through;
    // the page checks each against its own fixed list again.
    for (field, keys) in [
        ("app_setting", ["key", "value"]),
        ("menu_visibility", ["action", "target"]),
    ] {
        if let Some(object) = route.get(field).and_then(|v| plain_words(v, &keys)) {
            out.insert(field.to_string(), object);
        }
    }
    // "Close that", "scroll down", "type ..." (screen-control.js).
    let screen = screen_actions(&route);
    if !screen.is_empty() {
        out.insert(
            "screen_control".to_string(),
            serde_json::Value::Array(screen),
        );
    }
    // Whether the cloud card must show the exact words before anything is sent.
    if let Some(b) = route.get("show_words").and_then(|v| v.as_bool()) {
        out.insert("show_words".to_string(), serde_json::json!(b));
    }
    // `file_under`: a tag's id, sent by the PC as a whole number (the frozen
    // contract) - passed on as the digits alone, and a string of digits is
    // accepted too. Anything else is left out.
    let file_under = route.get("file_under").and_then(|v| {
        v.as_u64()
            .map(|n| n.to_string())
            .or_else(|| v.as_str().map(str::to_string))
    });
    if let Some(id) = file_under
        .filter(|s| !s.is_empty() && s.len() <= 6 && s.bytes().all(|b| b.is_ascii_digit()))
    {
        out.insert("file_under".to_string(), serde_json::Value::String(id));
    }
    // Topic controls (docs/TOPIC-CONTROLS-DESIGN.md C1, JARVIS-API.md section
    // 107): `topics_left_out` is how many facts the owner's topic settings
    // kept out of this answer (a count, so it is not hidden by the lock
    // settings), and `topic_id` is the topic a spoken "switch off my work
    // topic" opens the picker for (`open_brain: "topics"`; an id, no name).
    // Whole numbers only; anything else is left out.
    if let Some(n) = route.get("topics_left_out").and_then(|v| v.as_u64()) {
        out.insert("topics_left_out".to_string(), serde_json::json!(n));
    }
    if let Some(n) = route
        .get("topic_id")
        .and_then(|v| v.as_u64())
        .filter(|n| (1..=999_999).contains(n))
    {
        out.insert("topic_id".to_string(), serde_json::json!(n));
    }
    // How many remembered facts went into the question - a count, never
    // which ones. With `gate: "private"` it is how the quickbar knows not to
    // read a voice question's answer aloud (docs/JARVIS-API.md section 16,
    // "What the apps must do about private answers"; private-speech.js).
    if let Some(n) = route.get("injected_facts").and_then(|v| v.as_u64()) {
        out.insert("injected_facts".to_string(), serde_json::json!(n));
    }
    // How many of those facts are SENSITIVE (health, money, passwords, other
    // people) - the owner's decision 13: an answer that uses one stays on
    // screen unless "Answers that use sensitive saved facts" is "Read
    // aloud". Passed on only as a whole number; anything else is left out,
    // and a missing count with facts in is read as "they may all be
    // sensitive" (private-speech.js), so leaving it out fails closed.
    if let Some(n) = route.get("injected_sensitive").and_then(|v| v.as_u64()) {
        out.insert("injected_sensitive".to_string(), serde_json::json!(n));
    }
    // temporary-chat.patch / private-chat.patch: whether the PC really
    // treated this as a temporary or private chat (private-chat.patch writes
    // `private: true` on every private answer), and whether the question was
    // a "Remember:" it did not act on. Booleans only.
    for key in ["temporary", "private", "remember_off"] {
        if let Some(b) = route.get(key).and_then(|v| v.as_bool()) {
            out.insert(key.to_string(), serde_json::json!(b));
        }
    }
    // "open Notion" (jarvis_open.py, 2026-10-10): whether the backend named
    // the program itself. A boolean, like the two above. Missing (an older
    // backend) is read as false, which sends the app looking the name up on
    // this PC's Start menu - the safe direction, since a name that is not
    // found opens nothing rather than starting something else.
    if let Some(b) = route.get("open_app_built").and_then(|v| v.as_bool()) {
        out.insert("open_app_built".to_string(), serde_json::json!(b));
    }
    // "Which note did you mean?" (jarvis_quick.py, 2026-12-03): at most three
    // buttons under the answer, which already lists the same choices in words.
    let choices = choices_from_route(&route);
    if !choices.is_empty() {
        out.insert("choices".to_string(), serde_json::Value::Array(choices));
    }
    // The Undo button (jarvis_receipts.py, 2026-12-13): the receipts this
    // answer made that can still be undone - ids only, at most five, each in
    // the PC's own shape (brain/undo_change.rs reads them back).
    let undo: Vec<String> = route
        .get("undo")
        .and_then(|v| v.as_array())
        .map(|list| {
            list.iter()
                .filter_map(|v| v.as_str().map(str::to_string))
                .collect()
        })
        .unwrap_or_default();
    if let Some(ids) = crate::brain::undo_change::checked_ids(&undo) {
        out.insert("undo".to_string(), serde_json::json!(ids));
    }
    // A note change left on its approval card (jarvis_quick.py `note_job`):
    // note-capture.js follows it through `capture_note_status`. It used to be
    // dropped here, so the bar kept "Waiting for your approval card." for good.
    // Only the PC's own shape (`note_` and 8 to 64 lowercase hex digits).
    if let Some(job) = route.get("note_job").and_then(|v| v.as_str()) {
        if valid_note_job(job) {
            out.insert(
                "note_job".to_string(),
                serde_json::Value::String(job.to_string()),
            );
        }
    }
    // "Used in this answer": which remembered facts went in, as the fact ids
    // alone (`injected_ids`' "mem:<id>" entries, as numbers) - never a word
    // of them. The quickbar asks for the words only when the owner opens the
    // list (brain/used.rs), and Rust holds them back there while the memory
    // lists are hidden.
    let ids = memory_ids_from_route(&route);
    if !ids.is_empty() {
        out.insert("memory_ids".to_string(), serde_json::json!(ids));
    }
    // "Where this came from" (answer-sources.patch): the SAME id the
    // right/wrong mark already uses (mark_answer, turn_id_from_route,
    // above) - an id, never a word of what it names, so passing it on here
    // is no different from passing on `lane` or `gate`. The quickbar asks
    // for the sources only when the owner opens that list
    // (brain/sources.rs), and Rust holds them back there too while the
    // memory lists are hidden.
    if let Some(id) = route.get("turn_id").and_then(|v| v.as_str()) {
        if valid_turn_id(id) {
            out.insert(
                "turn_id".to_string(),
                serde_json::Value::String(id.to_string()),
            );
        }
    }
    (!out.is_empty()).then(|| serde_json::Value::Object(out).to_string())
}

/// `{key: word, ...}` for exactly `keys`, each a short plain word (letters,
/// digits, `_`, `-`, `.`, `:`), or nothing at all.
fn plain_words(value: &serde_json::Value, keys: &[&str]) -> Option<serde_json::Value> {
    let mut out = serde_json::Map::new();
    for key in keys {
        let word = value.get(key)?.as_str()?;
        let plain = |c: char| c.is_ascii_alphanumeric() || "_-.:".contains(c);
        if word.is_empty() || word.len() > 64 || !word.chars().all(plain) {
            return None;
        }
        out.insert((*key).to_string(), serde_json::json!(word));
    }
    Some(serde_json::Value::Object(out))
}

/// `X-Jarvis-Route`'s `screen_control` (jarvis_own_screen.py): at most three
/// actions for Atlas's own windows. Only the known fields pass, each a short
/// string; screen-control.js checks them again and holds the allow-list.
fn screen_actions(route: &serde_json::Value) -> Vec<serde_json::Value> {
    let Some(list) = route.get("screen_control").and_then(|v| v.as_array()) else {
        return Vec::new();
    };
    list.iter()
        .take(3)
        .filter_map(|item| {
            let mut out = serde_json::Map::new();
            for (key, max) in [("action", 10), ("name", 40), ("dir", 10), ("text", 300)] {
                if let Some(word) = item.get(key).and_then(|v| v.as_str()) {
                    if word.chars().count() <= max && !word.chars().any(char::is_control) {
                        out.insert(key.to_string(), serde_json::json!(word));
                    }
                }
            }
            out.contains_key("action")
                .then_some(serde_json::Value::Object(out))
        })
        .collect()
}

/// `X-Jarvis-Route`'s `note_job` in the PC's own shape: `note_` and 8 to 64
/// lowercase hex digits (note-capture.js `noteJobFromRoute` checks the same).
fn valid_note_job(job: &str) -> bool {
    let hex = job.strip_prefix("note_").unwrap_or("");
    (8..=64).contains(&hex.len())
        && hex
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// `X-Jarvis-Route`'s `choices`: up to three `{id, label, description}`,
/// where `id` is "1", "2" or "3" (what a tap sends back, the same as typing
/// the number). Anything else in the list is left out.
fn choices_from_route(route: &serde_json::Value) -> Vec<serde_json::Value> {
    let Some(list) = route.get("choices").and_then(|v| v.as_array()) else {
        return Vec::new();
    };
    list.iter()
        .filter_map(|c| {
            let id = c.get("id")?.as_str()?;
            let label = c.get("label")?.as_str()?;
            if !matches!(id, "1" | "2" | "3") || label.is_empty() {
                return None;
            }
            let description = c.get("description").and_then(|v| v.as_str()).unwrap_or("");
            Some(serde_json::json!({
                "id": id,
                "label": label.chars().take(200).collect::<String>(),
                "description": description.chars().take(200).collect::<String>(),
            }))
        })
        .take(3)
        .collect()
}

/// `X-Jarvis-Route`'s `quick` field — the fast-path intent's own name
/// (jarvis_quick.py `route_fields`), when this turn was answered without the
/// model at all. `None` for a model answer, which carries no `quick` field.
///
/// The one caller today, in [`stream_chat`], checks this for `"open_chat"`
/// (the floating face, 2026-09-27: "open a chat" and close phrasings) and
/// brings the Atlas bar forward — the same shape [`turn_id_from_route`] and
/// [`route_line_from_header`] already use to read one field off this header,
/// kept separate from both because this one is acted on in Rust, never sent
/// to a page.
pub fn quick_intent_from_route(header: &str) -> Option<String> {
    let route: serde_json::Value = serde_json::from_str(header).ok()?;
    route.get("quick")?.as_str().map(str::to_string)
}

/// The PROGRAM a fast-path answer names, from `X-Jarvis-Route`:
/// `(kind, target, built)` - or `None` when this answer names no program.
///
/// Two of `jarvis_open.py`'s kinds are WINDOWS, not programs: `jarvis` is
/// Atlas's own Settings window (with `open_place`), and `brain` (2026-10-31)
/// is the Brain's own places (`open_brain`: the window itself, History, the
/// Tutorials). The page opens those through `open_fix_place`; Rust must start
/// nothing for them. This is the ONE place that decision is made -
/// [`open_app_from_route`] acts on it and the tests below read it, so "which
/// kinds start a program" cannot drift between the two chat paths.
pub fn open_app_target_from_route(header: &str) -> Option<(String, String, bool)> {
    let route: serde_json::Value = serde_json::from_str(header).ok()?;
    if route.get("quick").and_then(|v| v.as_str()) != Some("open_app") {
        return None;
    }
    let kind = route
        .get("open_app_kind")
        .and_then(|v| v.as_str())
        .unwrap_or("");
    let target = route.get("open_app").and_then(|v| v.as_str()).unwrap_or("");
    if kind.is_empty() || target.is_empty() {
        return None;
    }
    // `jarvis` (the Settings window) and `brain` (the Brain's places): the
    // app's own windows, opened by the page from this same line - never a
    // program started here, or each would be opened twice.
    if kind == "jarvis" || kind == "brain" {
        return None;
    }
    let built = route
        .get("open_app_built")
        .and_then(|v| v.as_bool())
        .unwrap_or(false);
    Some((kind.to_string(), target.to_string(), built))
}

/// "open Notion", "open settings", "open Atlas settings" (jarvis_open.py,
/// the owner's request of 2026-10-10): opens what the owner named, and answers
/// with the one plain sentence to show when it could not.
///
/// Runs on the `X-Jarvis-Route` header of a fast-path answer, from
/// [`stream_chat`] and from the HUD's own chat (`hud_proxy.rs`), so nothing
/// here crosses the IPC boundary and no window needs a grant to start a
/// program. Only the `app`, `panel` and `other` kinds start anything - the
/// `jarvis` kind is a door to the Settings window and the `brain` kind a door
/// to the Brain window and its own places, and the page opens both from the
/// same header (`main.js openSettingsFromRoute` / `openBrainFromRoute`, and
/// the HUD's injected bootstrap).
///
/// A failure is never silent: it comes back as one plain sentence for the
/// owner, because the backend has already answered "Opening Notion on this
/// PC." and a sentence that promised something which did not happen is the
/// one outcome this must not leave standing.
pub fn open_app_from_route(header: &str, _app: &AppHandle) -> Result<Option<String>, String> {
    let Some((kind, target, built)) = open_app_target_from_route(header) else {
        return Ok(None);
    };

    match crate::open_app::open(&kind, &target, built) {
        Ok(crate::open_app::Opened::Started) => Ok(None),
        Ok(crate::open_app::Opened::NotFound) => Ok(Some(format!(
            "I could not find an app called {} on this PC. Open it once from the \
             Start menu, then ask me again.",
            target
        ))),
        Ok(crate::open_app::Opened::Ambiguous(_)) => Ok(Some(format!(
            "There is more than one shortcut called {} on this PC, so I have not \
             opened either. Open the one you want from the Start menu.",
            target
        ))),
        Ok(crate::open_app::Opened::NotReady) => Ok(Some(
            "I am still reading this PC's Start menu. Ask me again in a moment.".to_string(),
        )),
        // A real failure to start something: a policy blocking it, or nothing
        // on this PC set up to handle it. The backend's own sentence has
        // already told the owner it was opening, so the reason is appended to
        // it rather than replacing it.
        Err(why) => Ok(Some(why)),
    }
}

/// The fact ids in `X-Jarvis-Route`'s `injected_ids`: each `"mem:<id>"`
/// entry as a whole number above 0, in order, each once, at most
/// [`crate::brain::used::USED_MAX`]. `"fact:<n>"` (the older word list,
/// which has no id) and anything else are left out.
pub(crate) fn memory_ids_from_route(route: &serde_json::Value) -> Vec<i64> {
    let mut out: Vec<i64> = Vec::new();
    for v in route
        .get("injected_ids")
        .and_then(|v| v.as_array())
        .into_iter()
        .flatten()
    {
        let Some(n) = v
            .as_str()
            .and_then(|s| s.strip_prefix("mem:"))
            .filter(|d| !d.is_empty() && d.len() <= 12 && d.bytes().all(|b| b.is_ascii_digit()))
            .and_then(|d| d.parse::<i64>().ok())
            .filter(|n| *n > 0)
        else {
            continue;
        };
        if !out.contains(&n) {
            out.push(n);
        }
        if out.len() >= crate::brain::used::USED_MAX {
            break;
        }
    }
    out
}

/// The sentence in a failed `/api/chat` body: `{"error": "..."}` (the
/// backend's own shape) or `{"error": {"message": "..."}}` (Ollama's and
/// OpenAI's). None when there is none to find.
pub fn error_text_from_body(body: &str) -> Option<String> {
    let value: serde_json::Value = serde_json::from_str(body).ok()?;
    let error = value.get("error")?;
    let text = error
        .as_str()
        .or_else(|| error.get("message").and_then(|m| m.as_str()))?
        .trim();
    (!text.is_empty()).then(|| text.to_string())
}

/// The two chat-history fields `POST /api/chat` takes at the top level
/// (JARVIS-API.md section 18), each only when it is one the PC accepts:
/// `conversation_id` 8-64 characters of `[A-Za-z0-9_-]`, and `device` one of
/// the two names this app's windows are (`"desktop"` for the quickbar,
/// `"hud"` for the HUD page). Anything else is left out.
pub(crate) fn chat_extras(
    conversation_id: Option<&str>,
    device: Option<&str>,
) -> serde_json::Map<String, serde_json::Value> {
    let mut out = serde_json::Map::new();
    if let Some(id) = conversation_id.filter(|id| valid_conversation_id(id)) {
        out.insert("conversation_id".into(), serde_json::json!(id));
    }
    if let Some(d) = device.filter(|d| matches!(*d, "desktop" | "hud")) {
        out.insert("device".into(), serde_json::json!(d));
    }
    out
}

/// A conversation id the PC accepts: 8-64 characters of `[A-Za-z0-9_-]`.
/// Also what [`crate::brain::history`] checks before putting one in a URL.
pub(crate) fn valid_conversation_id(id: &str) -> bool {
    (8..=64).contains(&id.len())
        && id
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'_' || b == b'-')
}

/// Also what [`crate::brain::sources::sources_query`] checks before putting
/// one in a URL, and what [`route_line_from_header`] checks before passing
/// `turn_id` on to a window that has no direct read of the response header.
pub(crate) fn valid_turn_id(id: &str) -> bool {
    id.len() == 32
        && id
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// The reasons the wrong-answer sheet may carry (Wave 10, 2026-11-08).
/// ONE vocabulary, the same five the HUD's chips name.
pub(crate) const MARK_REASONS: [&str; 5] = [
    "wrong_fact",
    "outdated",
    "misunderstood",
    "too_long",
    "too_sensitive",
];

/// Longest "what should I have said?" line the sheet accepts, in characters.
pub(crate) const MARK_CORRECTION_MAX: usize = 500;

/// The body POSTed to `/api/feedback/mark`.
///
/// ONE place, so the old body and the Wave-10 additions can be tested without
/// a network call. With no `reason` and no `correction` it is EXACTLY the body
/// every earlier client sent - `{"turn_id", "mark"}` plus the optional
/// `conversation_id` - so Right, taking a mark back and "Just mark it wrong"
/// stay byte-for-byte the old request. The wrong-answer sheet adds `reason`
/// and/or `correction`; each is included only when the caller sent it. A
/// reason outside the five, or a correction longer than 500 characters, is
/// refused HERE, before the PC is asked.
pub(crate) fn mark_answer_body(
    turn_id: &str,
    mark: &str,
    conversation_id: Option<&str>,
    reason: Option<String>,
    correction: Option<String>,
) -> Result<serde_json::Value, String> {
    let mut body = serde_json::Map::new();
    body.insert("turn_id".into(), serde_json::json!(turn_id));
    body.insert("mark".into(), serde_json::json!(mark));
    if let Some(id) = conversation_id.filter(|id| valid_conversation_id(id)) {
        body.insert("conversation_id".into(), serde_json::json!(id));
    }
    if let Some(reason) = reason {
        let reason = reason.trim().to_string();
        if !(reason.is_empty() || MARK_REASONS.contains(&reason.as_str())) {
            return Err("that is not one of the reasons a mark can carry".to_string());
        }
        body.insert("reason".into(), serde_json::json!(reason));
    }
    if let Some(correction) = correction {
        let correction = correction.trim().to_string();
        if correction.chars().count() > MARK_CORRECTION_MAX {
            return Err(format!(
                "the correction is longer than {MARK_CORRECTION_MAX} characters"
            ));
        }
        body.insert("correction".into(), serde_json::json!(correction));
    }
    Ok(serde_json::Value::Object(body))
}

/// The owner's right/wrong mark on ONE answer (feedback.patch).
///
/// One id and one mark, never a list: the server refuses a list with a 400
/// too, because a "mark all" would move every counter at once. A mark never
/// changes memory; at most it raises one "stop using this fact?" card in the
/// ordinary review queue, which still needs its own decision.
///
/// `conversation_id` (added second-card-suggest.patch, 2026-09-27) is
/// [`valid_conversation_id`]-checked and sent alongside the mark, purely so
/// the backend can bump jarvis_second_card's per-conversation "correction"
/// count on a real "wrong" - never written to feedback.db, and left out
/// entirely for an invalid or missing id (an older window's still-valid
/// call).
///
/// `reason` and `correction` (Wave 10, 2026-11-08) are the wrong-answer
/// sheet's optional additions, sent only when the owner submitted that sheet;
/// an older client simply omits them and the body is unchanged.
///
/// A backend without the patch answers 404 (no such route) or 503 (the
/// module is missing); both come back as `{"available": false}` so the page
/// can hide the control quietly rather than show an error. The reply the page
/// receives is the PC's own JSON, so Wave 10's added `said` sentence and
/// `card_raised` flag reach it unchanged (and the HUD approves nothing).
#[tauri::command]
pub async fn mark_answer(
    app: AppHandle,
    turn_id: String,
    mark: String,
    conversation_id: Option<String>,
    reason: Option<String>,
    correction: Option<String>,
) -> Result<serde_json::Value, String> {
    if !valid_turn_id(&turn_id) {
        return Err("that answer has no valid id to mark".to_string());
    }
    if !matches!(mark.as_str(), "right" | "wrong" | "none") {
        return Err(format!("`{mark}` is not a mark (right, wrong or none)"));
    }
    let body = mark_answer_body(
        &turn_id,
        &mark,
        conversation_id.as_deref(),
        reason,
        correction,
    )?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .post(format!("{base}/api/feedback/mark"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {base}")
            } else {
                format!("the mark could not be sent: {e}")
            }
        })?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    if matches!(status, 404 | 501 | 503) {
        return Ok(serde_json::json!({ "available": false, "status": status }));
    }
    if !(200..300).contains(&status) {
        return Err(format!(
            "the server answered HTTP {status}: {}",
            text.trim()
        ));
    }
    Ok(serde_json::from_str(&text).unwrap_or_else(|_| serde_json::json!({ "ok": true })))
}

/// The owner's emoji reaction to the latest answer of one chat
/// (`jarvis_emoji.py`, POST /api/emoji/reaction); "" takes it back. It is how
/// the answer landed - it decides nothing and approves nothing. The PC holds it
/// in memory for that chat's next turn only.
#[tauri::command]
pub async fn react_answer(
    app: AppHandle,
    conversation_id: String,
    emoji: String,
) -> Result<serde_json::Value, String> {
    if !valid_conversation_id(&conversation_id) {
        return Err("that chat has no valid id".to_string());
    }
    if emoji.chars().count() > 4 {
        return Err("that is not an emoji".to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .post(format!("{base}/api/emoji/reaction"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "conversation_id": conversation_id, "emoji": emoji }))
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {base}")
            } else {
                format!("the reaction could not be sent: {e}")
            }
        })?;
    let status = response.status().as_u16();
    if !(200..300).contains(&status) {
        return Err(format!(
            "Atlas on your PC did not take the reaction (it answered {status}). Nothing changed."
        ));
    }
    Ok(response
        .json()
        .await
        .unwrap_or_else(|_| serde_json::json!({ "ok": true })))
}

/// Longest question, answer or "what I wanted" a test draft may carry; the
/// PC's own limit (`jarvis_feedback.MAX_DRAFT_TEXT`), checked here first.
pub(crate) const TEST_DRAFT_MAX: usize = 2000;

/// The body of ONE "save this question as a test" request (2026-12-08): the
/// answer's id and its question, plus the answer and the owner's own "what I
/// should have said" only when there are words for them. Refused HERE, before
/// the PC is asked, for a bad id, an empty question or text that is too long.
pub(crate) fn test_draft_body(
    turn_id: &str,
    question: &str,
    answer: Option<String>,
    wanted: Option<String>,
) -> Result<serde_json::Value, String> {
    if !valid_turn_id(turn_id) {
        return Err("that answer has no valid id to save as a test".to_string());
    }
    let question = question.trim();
    if question.is_empty() {
        return Err("there is no question to save".to_string());
    }
    let mut body = serde_json::Map::new();
    body.insert("turn_id".into(), serde_json::json!(turn_id));
    body.insert("question".into(), serde_json::json!(question));
    for (key, value) in [("answer", answer), ("wanted", wanted)] {
        if let Some(value) = value
            .map(|v| v.trim().to_string())
            .filter(|v| !v.is_empty())
        {
            body.insert(key.into(), serde_json::json!(value));
        }
    }
    for value in body.values().filter_map(|v| v.as_str()) {
        if value.chars().count() > TEST_DRAFT_MAX {
            return Err(format!(
                "that is longer than {TEST_DRAFT_MAX} characters, too long to save as a test"
            ));
        }
    }
    Ok(serde_json::Value::Object(body))
}

/// The owner's yes to "save this question as a test?" on an answer already
/// marked wrong: `POST /api/feedback/test-draft`. The PC keeps the question as
/// a DRAFT test case in its own feedback file, never in memory; nothing is
/// sent anywhere else. A PC without the route answers 404/501/503, which comes
/// back as `{"available": false}` so the page says so rather than claiming a
/// save. A 409 (the answer is not marked wrong) is the PC's own sentence.
#[tauri::command]
pub async fn save_test_draft(
    app: AppHandle,
    turn_id: String,
    question: String,
    answer: Option<String>,
    wanted: Option<String>,
) -> Result<serde_json::Value, String> {
    let body = test_draft_body(&turn_id, &question, answer, wanted)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .post(format!("{base}/api/feedback/test-draft"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {base}")
            } else {
                format!("the test could not be saved: {e}")
            }
        })?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    if matches!(status, 404 | 501 | 503) {
        return Ok(serde_json::json!({ "available": false, "status": status }));
    }
    if !(200..300).contains(&status) {
        let said = serde_json::from_str::<serde_json::Value>(&text)
            .ok()
            .and_then(|v| v.get("error").and_then(|e| e.as_str()).map(str::to_string));
        return Err(said
            .unwrap_or_else(|| format!("Atlas on your PC said no, without a reason ({status})")));
    }
    Ok(serde_json::from_str(&text).unwrap_or_else(|_| serde_json::json!({ "ok": true })))
}

/// The URL one saved mark is read from: `/api/feedback/mark?turn_id=<id>`.
///
/// ONE builder so the id is validated in ONE place, exactly as [`mark_answer`]
/// validates it before a write. Only the 32 lower-case hex characters
/// `jarvis_feedback.record_turn` hands out pass; anything else is refused
/// before a request leaves this app.
pub(crate) fn feedback_mark_path(base: &str, turn_id: &str) -> Result<String, String> {
    if !valid_turn_id(turn_id) {
        return Err("that answer has no valid id to read a mark for".to_string());
    }
    Ok(format!("{base}/api/feedback/mark?turn_id={turn_id}"))
}

/// The saved mark on ONE answer: `GET /api/feedback/mark?turn_id=...`.
///
/// Wave 10, 2026-11-08 (the owner's ruling Q2 section 1.5): when the HUD
/// re-opens an answer's menu it re-shows the reason and the owner's own
/// correction words, so the page needs the stored mark without holding the
/// token. It rides the SAME shell family as [`mark_answer`] - one id, the token
/// added in Rust, no list form - and it only reads: nothing is written,
/// nothing is approved, no card is raised.
///
/// A backend without the route or the module answers 404/501/503, which comes
/// back as `{"available": false}` so the page can show no saved why rather than
/// an error. A 200 is the PC's own `{turn_id, mark, reason, correction}` and
/// reaches the page unchanged; the page checks every field it draws.
#[tauri::command]
pub async fn get_feedback_mark(
    app: AppHandle,
    turn_id: String,
) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let url = feedback_mark_path(&base, &turn_id)?;
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .get(url)
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {base}")
            } else {
                format!("the saved mark could not be read: {e}")
            }
        })?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    if matches!(status, 404 | 501 | 503) {
        return Ok(serde_json::json!({ "available": false, "status": status }));
    }
    if !(200..300).contains(&status) {
        return Err(format!(
            "the server answered with an error ({status}): {}",
            text.trim()
        ));
    }
    Ok(serde_json::from_str(&text)
        .unwrap_or_else(|_| serde_json::json!({ "ok": true, "mark": "none" })))
}

/// Cancels the stream in flight, if there is one.
///
/// Dropping the `pump_chat` future closes the HTTP connection, so the server
/// sees the client disappear immediately rather than after the model finishes.
#[tauri::command]
pub fn cancel_chat(state: State<'_, ChatState>) {
    state.cancel();
}

/// Drives one request to completion, forwarding whole lines as they arrive.
async fn pump_chat(
    app: &AppHandle,
    base: String,
    headers: reqwest::header::HeaderMap,
    payload: serde_json::Value,
    on_event: &Channel<String>,
) -> Result<(), String> {
    let mut response = jarvis_client(None)?
        .post(format!("{base}/api/chat"))
        .headers(headers)
        .json(&payload)
        .send()
        .await
        .map_err(|e| {
            // Facts, not words: the page picks the plain words and keeps
            // this detail (scrubbed) behind "Details" (plain-errors.js).
            crate::plain_errors::chat_failure(
                Some(crate::plain_errors::network_kind(
                    e.is_connect(),
                    e.is_timeout(),
                )),
                None,
                None,
                &format!("POST {base}/api/chat: {e}"),
            )
        })?;

    let status = response.status();
    if !status.is_success() {
        let body = response.text().await.unwrap_or_default();
        // This used to treat 409 as an approval gate. It is not: the server
        // returns 409 only from /api/approve and /api/deny, meaning "already
        // decided, expired, or unknown id". /api/chat never sends one, so the
        // special case was inventing a protocol. Gates arrive inside the
        // stream as `tier: "ask"` instead.
        let body = body.trim();
        // The server's own sentence when it sent one (`{"error": "..."}`, or
        // `{"error": {"message": ...}}`), not the whole JSON body - which
        // used to put the route dictionary, reasons and ids and all, on the
        // card under "Atlas could not answer". The page picks the plain
        // words from the status and the sentence; the body goes behind
        // "Details", scrubbed there.
        let said = error_text_from_body(body);
        return Err(crate::plain_errors::chat_failure(
            None,
            Some(status.as_u16()),
            said.as_deref(),
            &format!("HTTP {} from {base}/api/chat: {body}", status.as_u16()),
        ));
    }

    // Which lane answered and whether it is this PC, for the Local/Cloud
    // badge - see ROUTE_LINE_PREFIX. Only those fields (and `second_card`,
    // on a turn the second graphics card answered) go to the page.
    if let Some(route) = response
        .headers()
        .get("X-Jarvis-Route")
        .and_then(|v| v.to_str().ok())
        .and_then(route_line_from_header)
    {
        let _ = on_event.send(format!("{ROUTE_LINE_PREFIX}{route}"));
    }

    // The answer's id, for the right/wrong mark (feedback.patch: `turn_id` in
    // the JSON `X-Jarvis-Route` header). Sent to the page first, as one line
    // it can tell apart from the answer - see TURN_LINE_PREFIX. A backend
    // without the patch sends no id, and the page then shows no mark.
    if let Some(turn) = response
        .headers()
        .get("X-Jarvis-Route")
        .and_then(|v| v.to_str().ok())
        .and_then(turn_id_from_route)
    {
        let _ = on_event.send(format!("{TURN_LINE_PREFIX}{turn}"));
    }

    // "Open a chat" (the floating face, 2026-09-27): jarvis_quick.py answered
    // this turn without the model, and its own intent name IS the signal -
    // no new event kind, no page involved. Acted on here, in Rust, rather
    // than passed to whichever window happens to be running this call: a
    // voice turn heard while floating runs through main.js in the QUICKBAR
    // page (it is only hidden, never destroyed - see `hide_quickbar`), so
    // the window this brings forward is the very one already driving the
    // call. `show_quickbar` goes through the app lock like every other way
    // to it, so a locked PC still asks Windows Hello first.
    if response
        .headers()
        .get("X-Jarvis-Route")
        .and_then(|v| v.to_str().ok())
        .and_then(quick_intent_from_route)
        .as_deref()
        == Some("open_chat")
    {
        if let Err(err) = crate::windows::show_quickbar(app) {
            eprintln!("[jarvis] \"open a chat\": the Atlas bar could not be shown: {err}");
        } else {
            crate::emit_quickbar(app, crate::events::FOCUS_INPUT, ());
        }
    }

    // "open Notion", "open settings", "open Atlas settings" (jarvis_open.py,
    // the owner's request of 2026-10-10): acted on HERE, in Rust, for the same
    // reason "open a chat" is - the owner's words arrive on this stream, which
    // this side already owns, so no page has to hold a permission to start a
    // program. The `jarvis` kind is not started here: it is a door to the
    // Settings window, and main.js opens that from the same route line
    // (`openSettingsFromRoute`), exactly as "open the web search settings"
    // already does.
    if let Some(header) = response
        .headers()
        .get("X-Jarvis-Route")
        .and_then(|v| v.to_str().ok())
    {
        if let Ok(Some(note)) = open_app_from_route(header, app) {
            let _ = on_event.send(note);
        }
        crate::lock::apply_screen_hiding_from_route(header, app);
    }

    // Lines are cut from raw bytes so a multi-byte character split across two
    // network chunks is never decoded half-way.
    let mut buffer: Vec<u8> = Vec::with_capacity(8 * 1024);

    while let Some(bytes) = response.chunk().await.map_err(|e| {
        crate::plain_errors::chat_failure(
            Some(crate::plain_errors::network_kind(false, e.is_timeout())),
            None,
            None,
            &format!("the stream broke: {e}"),
        )
    })? {
        buffer.extend_from_slice(&bytes);
        // Bounded for the same reason the event stream's is: a body with no
        // newline would grow this until the process dies.
        if buffer.len() > MAX_CHAT_LINE_BYTES {
            return Err(format!(
                "the chat stream sent {} bytes with no line break; treating it as broken",
                buffer.len()
            ));
        }
        while let Some(newline) = buffer.iter().position(|b| *b == b'\n') {
            let line: Vec<u8> = buffer.drain(..=newline).collect();
            let text = String::from_utf8_lossy(&line[..line.len() - 1])
                .trim_end_matches('\r')
                .to_string();
            // Blank lines are only SSE frame separators; dropping them here
            // saves an IPC hop per frame.
            if text.trim().is_empty() {
                continue;
            }
            on_event
                .send(text)
                .map_err(|e| format!("unable to deliver a chunk: {e}"))?;
        }
    }

    // Whatever is left without a trailing newline is still a line.
    let tail = String::from_utf8_lossy(&buffer).trim().to_string();
    if !tail.is_empty() {
        let _ = on_event.send(tail);
    }

    Ok(())
}

// ---------------------------------------------------------------------------
// Approval gates
// ---------------------------------------------------------------------------

/// Answers a pending autonomy approval, from the Atlas bar or the widget.
///
/// `approved` picks the endpoint: `/api/approve` or `/api/deny`. Both carry
/// `{"id": …, "by": "desktop_spotlight"}` so the server can attribute the
/// decision to the machine the human was actually sitting at.
///
/// `window` is the window whose page asked - Tauri fills it in, a page
/// cannot choose it. An Approve is shown to Windows Hello over that window
/// when the Security settings say this one needs it (lock.rs).
#[tauri::command]
pub async fn decide_approval(
    app: AppHandle,
    window: tauri::WebviewWindow,
    id: String,
    approved: bool,
    option_id: Option<String>,
) -> Result<serde_json::Value, String> {
    answer_approval(app, AnsweredFrom::Window(&window), id, approved, option_id).await
}

/// Denies from a notification's Deny button (winrt_toast.rs). There is no
/// approving form of this: a notification never approves anything.
pub async fn deny_from_notification(
    app: AppHandle,
    id: String,
) -> Result<serde_json::Value, String> {
    answer_approval(app, AnsweredFrom::Notification, id, false, None).await
}

/// Where an answer came from. A notification can only deny - see
/// `answer_approval`.
enum AnsweredFrom<'a> {
    Window(&'a tauri::WebviewWindow),
    Notification,
}

/// The plain-words refusal for an APPROVE while the event stream is stale.
///
/// Deliberately about approving only. The old sentence was "nothing can be
/// answered until it reconnects", and that sentence stopped being true for Deny
/// on 2026-10-17 - see `answer_held_when_stale`. A person reading this must be
/// told the path that still works.
pub(crate) const STALE_APPROVE_HELD: &str =
    "the event stream is stale, so the approval queue cannot be confirmed live - \
     approving waits until it reconnects. Deny still works.";

/// Whether answering a card waits until the event stream is live again, and
/// what to say when it does.
///
/// APPROVE does: an unconfirmable queue means the card on screen may already be
/// answered, and approving on an unfounded picture is how the wrong thing gets
/// approved. DENY never does: page 7's own words are "refusing is never held,
/// approving can be", and a deny is an explicit polarity that cannot approve
/// anything, cannot fire twice (the card transitions once), and cannot write a
/// standing rule (`_NO_RULE_FROM_DENIAL`). A late deny is refused by the
/// server's expired / duplicate / no-longer-pending arm, not by this guard.
///
/// The one rule lives here, as a plain function over the two values that decide
/// it, so the command and its tests read the same source and the whole matrix
/// (`approved` x `stale`) can be tested without a running app.
pub(crate) fn stale_answer_refusal(approved: bool, stale: bool) -> Option<&'static str> {
    (approved && stale).then_some(STALE_APPROVE_HELD)
}

/// The one place a decision is sent, for both callers above.
async fn answer_approval(
    app: AppHandle,
    from: AnsweredFrom<'_>,
    id: String,
    approved: bool,
    option_id: Option<String>,
) -> Result<serde_json::Value, String> {
    let id = id.trim();
    if id.is_empty() {
        return Err("that approval has no id to answer".to_string());
    }

    // Declared so it can be REFUSED, not so it can be forwarded.
    //
    // `jarvis-link.js` has always attached `option_id` when a proposal
    // carries several plans, and this signature did not take it - so Tauri
    // dropped the key silently and the call went through as a plain
    // whole-proposal approve. The webview's per-option buttons were disabled
    // to stop that, which is the fix this function's own comment below calls
    // insufficient: "a disabled button is a courtesy, not a gate: any window
    // holding the `approvals` capability reaches this directly".
    //
    // No backend route accepts a choice yet (docs/AUTONOMY-PROPOSALS.md §3b
    // proposes one; docs/JARVIS-API.md records that none is confirmed), so
    // the honest answer is to refuse rather than to approve something other
    // than what was asked for. Forwarding it would be inventing a server
    // contract; dropping it silently is what this is here to stop.
    if let Some(option) = option_id
        .as_deref()
        .map(str::trim)
        .filter(|o| !o.is_empty())
    {
        return Err(format!(
            "this Atlas cannot approve one option out of several yet, so \
             nothing was sent - option {option:?} was not chosen. Deny works \
             normally; approving needs a server route that can carry the choice."
        ));
    }

    // Rule 4 - "block acting when the event stream is stale" - was enforced
    // in the webview and nowhere else: `syncApprovalButtons` in main.js,
    // the same guard in widget.js, and `jarvis-link.js`. This command is the
    // thing that actually sends the decision, and it posted unconditionally.
    // A disabled button is a courtesy, not a gate: any window holding the
    // `approvals` capability reaches this directly, and a page that has not
    // re-read its link state reaches it by accident.
    //
    // APPROVE ONLY (2026-10-17). The promise this project makes in words is
    // "refusing is never held, approving can be" (features.json, "When the
    // connection is catching up"; docs/APPROVAL-GAP-DESIGN.md: "Deny is never
    // held up"). Until this change the guard held BOTH answers, so while the
    // link was catching up the owner could not say no - the one direction a
    // person most needs when the picture is uncertain. A stale DENY is safe by
    // construction:
    //
    //   - the call is an explicit polarity (`approved = false`), never a
    //     toggle, so it cannot approve anything;
    //   - the card transitions once (pending -> approved | denied | expired).
    //     A deny for a card that is still pending is the answer the owner
    //     wanted; a late one is refused by the server's own expired /
    //     duplicate / no-longer-pending answer (a 409, handled as "already
    //     handled" in the webview) - a refusal, never an approval;
    //   - denying never writes a standing rule (`_NO_RULE_FROM_DENIAL` in
    //     jarvis_gate.py), so there is nothing a stale picture can loosen.
    //
    // Only APPROVE waits for the queue to be confirmable live. The rule lives
    // in `stale_answer_refusal` below so the command and its tests read the
    // same source.
    if let Some(said) = stale_answer_refusal(
        approved,
        app.state::<crate::stream::StreamState>().link().stale,
    ) {
        return Err(said.to_string());
    }

    // ARCHITECTURE section 3 requires every command to be approved IN FULL.
    // The gate cuts `detail` at 4000 characters, so a long command reaches the
    // card truncated; `main.js` and `widget.js` then disable their Approve
    // button on `approval.cutOff`. Until now that disabled button was the
    // whole enforcement, in the two pages - the identical mistake rule 4 made
    // above, and refused here for the identical reason: another window holding
    // the `approvals` capability reaches this command directly.
    //
    // APPROVE ONLY. Deny stays available on a card nobody can read in full -
    // refusing costs a retry, and leaving the owner unable to dismiss a
    // truncated card would be worse than the bug. This mirrors the email rule
    // and the App-lock widget rule below, which also gate Approve alone.
    if approved && waiting_cut_off(&app, id) {
        return Err(
            "this request was cut off before it reached the card, so no one has seen \
             all of what would run - approving it is refused. Deny still works; ask \
             Atlas for a shorter version of the same thing."
                .to_string(),
        );
    }

    // The update card (2026-10-26). "Update Atlas" answered in chat raises ONE
    // approval card (backend/jarvis_quick.py, action `desktop_update`); the
    // owner's Approve here is what makes this shell run its own updater. Read
    // BEFORE the decision is sent, from the queue this process already holds -
    // and `waiting_cut_off` above has already refused an id it has not read, so
    // this is the card on screen, never the page's claim about it.
    let start_update = approved && waiting_update(&app, id);
    // The chat's "turn auto-update on/off" card (2026-12-26): read the same
    // way, from the queue this process holds, never from the page.
    let set_auto_update = if approved {
        waiting_auto_update(&app, id)
    } else {
        None
    };

    // The widget approves nothing while App lock is on (apps security audit
    // M3, the owner's decision 2026-09-25): it sits on the desktop outside
    // the lock, so its Approve opens the Atlas bar - which asks Windows
    // Hello first - and the owner approves there. Deny still works from the
    // widget, as it does from the phone's. Checked here, in the command,
    // not only by the widget's button.
    //
    // The HUD is held to the same rule since it gained its own Approve and
    // Deny (2026-10-16, the owner's ask: "i should also be able to approve
    // any card from the jarvis hud directly"). It answers through this same
    // command, so Windows Hello and the stale check already apply to it; App
    // lock also covers that window (`lock::Covered::Hud`, hidden while the
    // lock is on), and a lock that has covered a window must not be answered
    // from it. Belt and braces on the command, exactly as the widget's is.
    if approved {
        if let AnsweredFrom::Window(window) = &from {
            let label = window.label();
            let covered = label == windows::WIDGET_LABEL || label == crate::HUD_LABEL;
            if covered && crate::lock::current(&app).app_lock {
                show_approval_in_quickbar(&app);
                return Err(if label == crate::HUD_LABEL {
                    crate::lock::HUD_APPROVES_IN_BAR.to_string()
                } else {
                    crate::lock::WIDGET_APPROVES_IN_BAR.to_string()
                });
            }
        }
    }

    // An email is approved in the Atlas bar only, lock or not (the owner's
    // decision of 2026-09-25: the card shows the recipients, the subject
    // and every word). The widget shows one line of a card, so its Approve
    // for an email opens the Atlas bar, where all of it can be read. Deny
    // still works from the widget. Checked here, in the command, not only
    // by the widget's button.
    if approved {
        if let AnsweredFrom::Window(window) = &from {
            if window.label() == windows::WIDGET_LABEL && waiting_email(&app, id) {
                show_approval_in_quickbar(&app);
                return Err(crate::email_sending::EMAIL_APPROVES_IN_BAR.to_string());
            }
        }
    }

    // Windows Hello, for an Approve (lock.rs): after the checks above, so
    // the owner is never asked to confirm something that would then be
    // refused anyway, and before the request is built. Deny is never held:
    // refusing costs a retry, approving the wrong thing is what this is for.
    //
    // A notification cannot approve at all, whatever it is asked to do -
    // docs/ARCHITECTURE.md §3: "Deny may be a notification action. Approve
    // may not."
    //
    // Since the approval gap's step 1 the backend may ask Windows Hello
    // itself (lock::check_approval says when); then the request stays open
    // while its prompt is up, so it waits for the card's time left, and the
    // backend's prompt is let to the front first.
    let mut wait = APPROVAL_TIMEOUT;
    // Turning auto-update ON lets later updates skip their card, so it asks
    // Windows Hello exactly as the Settings switch does (`update.rs`
    // `set_update_auto_install`). Turning it off needs nothing more.
    if set_auto_update == Some(true) {
        if let AnsweredFrom::Window(window) = &from {
            crate::lock::require_hello(&app, window, "Turning on update checks every few hours")
                .await?;
        }
    }
    if approved {
        match from {
            AnsweredFrom::Window(window) => {
                let send = crate::lock::check_approval(&app, window, id, APPROVAL_TIMEOUT)
                    .await
                    .map_err(|e| crate::lock::not_approved_words(&e))?;
                if send.backend_may_ask {
                    wait = send.wait;
                    crate::lock::let_backend_prompt_forward();
                }
            }
            AnsweredFrom::Notification => {
                return Err(
                    "a notification can deny, never approve - open Atlas to approve".to_string(),
                )
            }
        }
        // The prompt can stay open for a while. Answering a queue that went
        // stale meanwhile is the same mistake as answering one that already
        // was, so the link is asked again.
        if app.state::<crate::stream::StreamState>().link().stale {
            return Err(
                "the event stream went stale while Windows Hello was open - \
                 nothing can be answered until it reconnects"
                    .to_string(),
            );
        }
    }

    let endpoint = if approved { "approve" } else { "deny" };
    let response = jarvis_client(Some(wait))?
        .post(format!("{}/api/{endpoint}", jarvis_base(&app)))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "id": id, "by": "desktop_spotlight" }))
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {}", jarvis_base(&app))
            } else {
                format!("unable to {endpoint} `{id}`: {e}")
            }
        })?;

    let status = response.status();
    let body = response.text().await.unwrap_or_default();
    if let Some(said) = owner_check_refusal(status.as_u16(), &body) {
        return Err(crate::lock::not_approved_words(&said));
    }
    // Before everything below: a first yes of two is a 2xx, but nothing has
    // been approved, so no window is told "resolved" and no update starts.
    if let Some(said) = first_yes_of_two(status.as_u16(), &body) {
        return Err(said);
    }
    if !status.is_success() {
        return Err(format!(
            "the server answered HTTP {} to /{endpoint}: {}",
            status.as_u16(),
            body.trim()
        ));
    }

    // Every window that showed the gate needs to know it is answered — the
    // widget and the quickbar can both be displaying the same one.
    crate::emit_all(
        &app,
        crate::events::APPROVAL_RESOLVED,
        serde_json::json!({ "id": id, "approved": approved }),
    );

    if let Some(enabled) = set_auto_update {
        // The card WAS the gate, and the backend has recorded the yes.
        if let Err(err) = crate::update::write_auto_install(&app, enabled) {
            eprintln!("[jarvis] auto-update card approved but not saved: {err}");
        }
    }

    if start_update {
        // The card WAS the gate. What runs now is the same `update_both` the
        // Settings button runs, through the same signed updater - backend
        // first, then the executable, then a restart. Spawned so the page's
        // Approve returns at once, and its steps reach the HUD's chat
        // (`update.rs` `announce_step`).
        let handle = app.clone();
        tauri::async_runtime::spawn(async move {
            crate::update::run_approved_update(handle).await;
        });
    }

    Ok(serde_json::from_str(&body)
        .unwrap_or_else(|_| serde_json::json!({ "ok": true, "endpoint": endpoint, "raw": body })))
}

/// The shared half of the task controls and `amend_approval`: POST a small
/// JSON body, and turn anything that is not a 2xx into a sentence.
///
/// Deliberately NOT gated on a stale stream here, unlike [`decide_approval`]
/// ([`resume_task`] adds its own check, being the one that makes work go
/// again). A note is an annotation, and pause and stop are the safe
/// direction in the same sense Deny is — the
/// moment you most want to stop a running task is the moment the link is
/// misbehaving, and a Stop button that refuses to work because the link is
/// unhealthy is a Stop button that fails when it is needed. `jarvis-client`
/// reached the same conclusion on its own side, where `decisionBlocker`
/// gates `decide`/`revert` and deliberately does not gate amend.
async fn post_task_control(
    app: &AppHandle,
    path: &str,
    body: serde_json::Value,
) -> Result<serde_json::Value, String> {
    let base = jarvis_base(app);
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .post(format!("{base}{path}"))
        .headers(jarvis_headers(app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {base}")
            } else {
                format!("unable to reach `{path}`: {e}")
            }
        })?;

    let status = response.status();
    let detail = response.text().await.unwrap_or_default();
    if status.is_success() {
        return Ok(serde_json::from_str(&detail).unwrap_or(serde_json::Value::Null));
    }
    // A 404 means this backend does not have `backend/task-control.patch`
    // applied, and saying so beats a bare status code.
    if status.as_u16() == 404 {
        return Err(format!(
            "this Atlas backend has no `{path}` route - apply the backend \
             patches (task-control.patch) to turn it on"
        ));
    }
    Err(server_sentence(status.as_u16(), path, &detail))
}

/// The sentence a task-control route put in its `error` field, or the raw
/// body when it did not send one. Those routes answer a 409 with a plain
/// reason ("nothing is running or paused"), which reads better than JSON.
fn server_sentence(code: u16, path: &str, body: &str) -> String {
    let said = serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .and_then(|v| v.get("error").and_then(|e| e.as_str()).map(str::to_string));
    match said {
        Some(reason) if !reason.trim().is_empty() => {
            let mut s = reason.trim().to_string();
            if let Some(first) = s.get(0..1) {
                let upper = first.to_uppercase();
                s.replace_range(0..1, &upper);
            }
            s
        }
        _ => format!("the server answered HTTP {code} to {path}: {}", body.trim()),
    }
}

/// Pause, resume, or stop whatever Atlas is running right now, and add a
/// note to it — `docs/AUTONOMY-PROPOSALS.md` §3d, served by
/// `backend/task-control.patch`. Stop and Pause need no approval card.
/// Resume does not carry on by itself: the server raises one card listing
/// the steps that are left, and runs them only if that card is approved.
///
/// These four and [`amend_approval`] were invoked by `jarvis-link.js` long
/// before they existed here, so every one of those buttons failed at the
/// Tauri boundary with "command not found" rather than reaching the
/// backend at all. `jarvis-client` has called the same routes over plain
/// HTTP the whole time, so the desktop was the odd one out.
///
/// None of the four takes a task id, matching the phone and matching this
/// project's own rule that "the current turn" is singular.
#[tauri::command]
pub async fn pause_task(app: AppHandle) -> Result<serde_json::Value, String> {
    post_task_control(&app, "/api/task/pause", serde_json::json!({})).await
}

/// The one task control held to rule 4 - "block acting when the event
/// stream is stale" - because it is the one that makes something go again.
/// It only raises an approval card, but that card should be answered by
/// someone looking at a live queue. Checked here, not only in the webview,
/// for the reason [`decide_approval`] gives: any window holding the
/// capability reaches this command directly.
#[tauri::command]
pub async fn resume_task(app: AppHandle) -> Result<serde_json::Value, String> {
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err("the event stream is stale, so resuming is held until it \
                    reconnects - Stop still works"
            .to_string());
    }
    post_task_control(&app, "/api/task/resume", serde_json::json!({})).await
}

/// `agent`: stop only this mini agent, by its number (2026-12-24). Without it,
/// the running task, as always.
#[tauri::command]
pub async fn stop_task(app: AppHandle, agent: Option<u32>) -> Result<serde_json::Value, String> {
    post_task_control(&app, "/api/task/stop", stop_body(agent)).await
}

/// The body of a Stop: empty for the whole task, `{"agent": n}` for one mini agent.
fn stop_body(agent: Option<u32>) -> serde_json::Value {
    match agent {
        Some(n) => serde_json::json!({ "agent": n }),
        None => serde_json::json!({}),
    }
}

/// "Stop everything" (the owner's decision of 2026-09-25; the hotkey,
/// `Alt+Shift+X` by default). Speech stops HERE first - every window that
/// speaks is told at once, before the backend is asked, so a dead link never
/// keeps Atlas talking - and so does any microphone this app has open
/// (talk-to-type's and push-to-talk's), then `POST /api/stop_all` stops the
/// running task, the answer's remaining tools and every registered stopper
/// (`backend/jarvis_stop_all.py`). A notification says what was stopped.
///
/// Never held: not on a stale stream (rule 4 blocks ACTING, and this is the
/// opposite), not by App lock, not by a waiting card. It approves nothing
/// and starts nothing; the route cannot either.
pub fn stop_everything_now(app: &AppHandle) {
    // First: a focus line still being made on the PC is dropped when it
    // arrives (brain/focus.rs `play_callout`).
    crate::brain::focus::note_stop_everything();
    // Talk-to-type: the microphone closes and nothing still on its way is
    // typed (talk_type.rs `stop`).
    crate::talk_type::stop(app);
    // Push-to-talk: the same, for the other microphone this app can have open.
    // Holding the mic button while the hotkey is pressed used to leave the
    // `cpal` stream running until the button was let go (voice.rs
    // `stop_push_to_talk`).
    crate::voice::stop_push_to_talk(app);
    crate::emit_all(app, crate::events::STOP_EVERYTHING, ());
    // The HUD window's read-aloud is AUDIO it plays itself (the PC's own voice,
    // `speak_reply`; TASK-51, 2026-11-09), and that page stops it on the same
    // `stop-everything` event emitted just above. This eval is the other half:
    // any speech the browser's own engine might still be making in that window
    // is silenced too, so no path is left talking.
    if let Some(hud) = app.get_webview_window(crate::HUD_LABEL) {
        if let Err(err) = hud
            .eval("try { window.speechSynthesis && window.speechSynthesis.cancel(); } catch (e) {}")
        {
            eprintln!("[jarvis] could not stop the HUD's speech: {err}");
        }
    }
    let handle = app.clone();
    tauri::async_runtime::spawn(async move {
        let said = stop_everything_words(post_stop_all(&handle).await);
        // The PC's own sentence can name what was stopped; while locked the
        // toast says only that speech stopped.
        notify_guarded(
            &handle,
            STOP_EVERYTHING_TITLE,
            &said,
            Some(STOP_LOCKED_BODY),
        );
    });
}

/// The notification's title, and the phone's button: the same words.
pub const STOP_EVERYTHING_TITLE: &str = "Stop everything";

async fn post_stop_all(app: &AppHandle) -> Result<serde_json::Value, String> {
    const PATH: &str = "/api/stop_all";
    let base = jarvis_base(app);
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .post(format!("{base}{PATH}"))
        .headers(jarvis_headers(app)?)
        .json(&serde_json::json!({}))
        .send()
        .await
        // The plain words both apps use for a PC that did not answer - never
        // the address or the library's text (continuity audit 2026-09-26).
        .map_err(|e| crate::plain_errors::unreachable_words(e.is_connect(), e.is_timeout()))?;
    let status = response.status();
    let detail = response.text().await.unwrap_or_default();
    if status.is_success() {
        return Ok(serde_json::from_str(&detail).unwrap_or(serde_json::Value::Null));
    }
    if status.as_u16() == 404 {
        return Err(format!(
            "this Atlas backend has no `{PATH}` route - apply the backend \
             patches (task-control.patch) to turn it on"
        ));
    }
    Err(server_sentence(status.as_u16(), PATH, &detail))
}

/// Always true by the time the PC answers: speech stopped here first. The
/// phone's `StopEverything.SPEECH` - the same words.
pub const STOP_SPEECH: &str = "Stopped speaking.";
/// The toast's words while App lock is on: what happened here, nothing the
/// PC said about what it stopped.
pub const STOP_LOCKED_BODY: &str = "Stopped speaking. Open Atlas to see what else was stopped.";
/// The PC answered without a sentence of its own (`StopEverything.PC_SILENT`).
pub const STOP_PC_SILENT: &str = "Atlas stopped what it was doing.";
/// The PC could not be asked (`StopEverything.NOT_REACHED`); why follows.
pub const STOP_NOT_REACHED: &str = "Nothing else could be stopped.";

/// What the notification says: speech is always stopped (that happened
/// here), then the PC's own sentence - or why the PC could not be asked.
/// The same sentences as the phone's button (`StopEverything.kt`).
pub fn stop_everything_words(result: Result<serde_json::Value, String>) -> String {
    match result {
        Ok(v) => {
            let said = v
                .get("message")
                .and_then(|m| m.as_str())
                .map(str::trim)
                .filter(|m| !m.is_empty())
                .unwrap_or(STOP_PC_SILENT);
            format!("{STOP_SPEECH} {said}")
        }
        Err(e) if e.contains("has no `/api/stop_all` route") => {
            format!(
                "{STOP_SPEECH} This PC's Atlas cannot stop anything else yet - run \
                 apply-patches.ps1 on the PC (stop-all.patch). The Stop button on a running \
                 task still works."
            )
        }
        Err(e) => {
            let why = e.trim();
            let mut why = why.to_string();
            if let Some(first) = why.get(0..1) {
                let upper = first.to_uppercase();
                why.replace_range(0..1, &upper);
            }
            if !why.is_empty() && !why.ends_with(['.', '!', '?']) {
                why.push('.');
            }
            format!("{STOP_SPEECH} {STOP_NOT_REACHED} {why}")
                .trim_end()
                .to_string()
        }
    }
}

#[tauri::command]
pub async fn inject_task_note(
    app: AppHandle,
    window: tauri::WebviewWindow,
    note: String,
) -> Result<serde_json::Value, String> {
    refuse_widget_note_when_locked(&app, &window)?;
    post_task_control(&app, "/api/task/note", serde_json::json!({ "note": note })).await
}

/// App lock covers notes too (the owner's decision of 2026-09-26): the
/// widget sits outside the lock, and a note steers what Atlas does next,
/// so with App lock on a note - to a running task or kept with a card - is
/// added in the Atlas bar, which asks Windows Hello first. Checked here,
/// in the command, not only by the widget hiding its note rows.
fn refuse_widget_note_when_locked(
    app: &AppHandle,
    window: &tauri::WebviewWindow,
) -> Result<(), String> {
    // The HUD is a window App lock covers too, like the widget.
    let from_widget = window.label() == windows::WIDGET_LABEL || window.label() == crate::HUD_LABEL;
    if crate::lock::widget_note_refused(from_widget, crate::lock::current(app).app_lock) {
        return Err(crate::lock::WIDGET_NOTES_IN_BAR.to_string());
    }
    Ok(())
}

/// Asks the backend to switch power mode - `POST /api/power`
/// (`backend/power-mode.patch`). Returns the server's own sentence.
///
/// Going quieter always goes through; waking (`"active"`) is held while the
/// event stream is stale - rule 4, "block acting when the event stream is
/// stale" - since it is the direction that makes Atlas do more. The server
/// still decides through its gate (`power_manage`).
pub async fn set_power_mode(app: &AppHandle, mode: &str) -> Result<String, String> {
    if mode == "active" && app.state::<crate::stream::StreamState>().link().stale {
        return Err(
            "the event stream is stale, so waking Atlas is held until it \
                    reconnects - going quieter still works"
                .to_string(),
        );
    }
    let out = post_task_control(app, "/api/power", serde_json::json!({ "mode": mode })).await;
    match out {
        Ok(v) => Ok(v
            .get("message")
            .and_then(|m| m.as_str())
            .unwrap_or("The power mode request was sent.")
            .to_string()),
        Err(e) if e.contains("has no `/api/power` route") => Err(
            "this Atlas backend cannot change power mode yet - apply the backend \
             patches (power-mode.patch) to turn it on"
                .to_string(),
        ),
        Err(e) => Err(e),
    }
}

/// Percent-encodes one path segment.
///
/// Hand-rolled rather than pulled from `url`, which is not a dependency of
/// this crate, and deliberately NOT `form_urlencoded`: that is the encoding
/// for a query string, where a space becomes `+`. Inside a path a `+` is a
/// literal plus, so an id containing a space would address a different
/// resource. Unreserved characters per RFC 3986 pass through; everything
/// else becomes %XX.
///
/// Also used for a query value (brain/history.rs, the History search): with
/// every reserved byte encoded, `&`, `=`, `#` and `+` in the owner's words
/// can never start a second parameter or turn into a space.
pub(crate) fn encode_path_segment(raw: &str) -> String {
    let mut out = String::with_capacity(raw.len());
    for byte in raw.as_bytes() {
        match byte {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'.' | b'_' | b'~' => {
                out.push(*byte as char);
            }
            other => out.push_str(&format!("%{other:02X}")),
        }
    }
    out
}

/// A note attached to a pending proposal before it is decided — NOT a
/// decision, and it approves nothing.
///
/// The id is percent-encoded into the path, the same as the phone does:
/// an id carrying a `/` or a `?` would otherwise address a different route
/// entirely.
#[tauri::command]
pub async fn amend_approval(
    app: AppHandle,
    window: tauri::WebviewWindow,
    id: String,
    note: String,
) -> Result<serde_json::Value, String> {
    refuse_widget_note_when_locked(&app, &window)?;
    let encoded = encode_path_segment(&id);
    post_task_control(
        &app,
        &format!("/api/pending/{encoded}/amend"),
        serde_json::json!({ "note": note }),
    )
    .await
}

/// Records the route lane the quickbar last saw, so the widget's pill can show
/// it without running a stream of its own.
#[tauri::command]
pub fn set_route_lane(app: AppHandle, lane: String) {
    let state = app.state::<crate::RouteState>();
    let mut slot = state
        .lane
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner());
    *slot = Some(lane);
}

// ---------------------------------------------------------------------------
// Desktop telemetry
// ---------------------------------------------------------------------------

/// One sample of machine state, pushed to the widget on a timer.
#[derive(Debug, Clone, Default, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct DesktopTelemetry {
    pub cpu_percent: f32,
    pub ram_used_mb: u64,
    pub ram_total_mb: u64,
    pub gpu_temp_c: Option<u32>,
    pub gpu_util_percent: Option<u32>,
    pub vram_used_mb: Option<u64>,
    pub vram_total_mb: Option<u64>,
    /// EVERY card `nvidia-smi` lists, in its order (I12, 2026-09-26). The
    /// four `gpu_*`/`vram_*` fields above are the first card's, for the
    /// meters; the widget lists each card on its own line when there are
    /// two or more, so the second card is never hidden behind the first.
    pub gpus: Vec<GpuSample>,
    /// `"local"` or `"cloud"`, mirroring the quickbar's route badge.
    pub route_lane: Option<String>,
    pub sampled_at: u128,
}

/// What `nvidia-smi` reports for one card, with each field absent when the
/// driver omits it (`[N/A]`, `[Not Supported]`).
#[derive(Debug, Clone, Default, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct GpuSample {
    pub index: Option<u32>,
    pub name: String,
    pub temp_c: Option<u32>,
    pub util_percent: Option<u32>,
    pub vram_used_mb: Option<u64>,
    pub vram_total_mb: Option<u64>,
    pub power_w: Option<u32>,
}

/// The fields asked for. `name` is LAST so a name could never shift the
/// numbers: everything after the sixth comma is the name.
const GPU_QUERY: &str =
    "--query-gpu=index,temperature.gpu,utilization.gpu,memory.used,memory.total,power.draw,name";

/// Every card's line of `nvidia-smi --query-gpu=GPU_QUERY`, in order. A line
/// that is not a card (no index) is skipped, never guessed at. It used to read
/// only the FIRST line, so a second card was never shown at all (the
/// feasibility audit, I12).
pub fn parse_gpu_lines(text: &str) -> Vec<GpuSample> {
    let mut out = Vec::new();
    for row in text.lines() {
        let fields: Vec<&str> = row.splitn(7, ',').map(|f| f.trim()).collect();
        if fields.len() < 7 {
            continue;
        }
        let Ok(index) = fields[0].parse::<u32>() else {
            continue;
        };
        let power = fields[5]
            .parse::<f64>()
            .ok()
            .filter(|w| w.is_finite() && *w >= 0.0)
            .map(|w| w.round() as u32);
        out.push(GpuSample {
            index: Some(index),
            name: fields[6].to_string(),
            temp_c: fields[1].parse().ok(),
            util_percent: fields[2].parse().ok(),
            vram_used_mb: fields[3].parse().ok(),
            vram_total_mb: fields[4].parse().ok(),
            power_w: power,
        });
    }
    out
}

/// Set to false the first time `nvidia-smi` is missing, so a machine without an
/// NVIDIA GPU does not pay for a failed process spawn every few seconds.
static GPU_PROBE_ENABLED: AtomicBool = AtomicBool::new(true);

/// Reads temperature, utilisation, VRAM and power from `nvidia-smi`, for
/// every card.
///
/// A process spawn rather than a crate: NVML bindings would add a dependency
/// and a runtime DLL requirement to read a few numbers that the driver already
/// prints. `CREATE_NO_WINDOW` matters — without it a console window flashes on
/// every sample, which on a 3-second timer is unusable.
fn sample_gpus() -> Vec<GpuSample> {
    if !GPU_PROBE_ENABLED.load(Ordering::Relaxed) {
        return Vec::new();
    }

    let mut command = std::process::Command::new("nvidia-smi");
    command.args([GPU_QUERY, "--format=csv,noheader,nounits"]);
    #[cfg(target_os = "windows")]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }

    // `Command::output()` blocks until the child exits, with no deadline. A
    // wedged NVIDIA driver — a reload, a lost GPU, an ECC fault — makes
    // `nvidia-smi` hang, and this runs inside the single telemetry task: the
    // `.await` in `lib.rs` would never resolve, freezing the widget's numbers
    // and the widget-position flush for the rest of the session, with one
    // blocking-pool thread parked forever and nothing printed anywhere.
    let Some(output) = run_with_deadline("a GPU probe", command, GPU_PROBE_TIMEOUT) else {
        // Timed out and was killed. Do NOT latch: a driver that is busy now is
        // usually fine on the next tick.
        return Vec::new();
    };
    let output = match output {
        Ok(output) if output.status.success() => output,
        // The binary is not here. That is permanent, so stop asking.
        Err(_) => {
            GPU_PROBE_ENABLED.store(false, Ordering::Relaxed);
            return Vec::new();
        }
        // It ran and failed. `nvidia-smi` exits non-zero transiently — a
        // driver reload, `GPU is lost`, an ECC state, a query timed out on a
        // saturated card — and latching on one of those killed GPU telemetry
        // for the rest of the session.
        Ok(_) => return Vec::new(),
    };

    parse_gpu_lines(&String::from_utf8_lossy(&output.stdout))
}

/// How long `nvidia-smi` gets before it is treated as not answering.
///
/// It normally replies in well under 100 ms. Two seconds is generous for a
/// loaded card and short enough that the telemetry tick is never held up.
const GPU_PROBE_TIMEOUT: std::time::Duration = std::time::Duration::from_secs(2);

/// Runs a command with a deadline, killing it if it overruns.
///
/// `std::process` has no timeout and `wait_timeout` is not in std, so this
/// polls `try_wait`. Crude, and correct: the alternative is a probe that can
/// hang a background task for the life of the process.
///
/// `None` means it did not finish in time and has been killed. `Some(Err)`
/// means it could not be started at all — a different and permanent thing,
/// which is why the caller tells them apart.
///
/// `what` names the probe in the one line printed when it overruns, so a killed
/// `git` read is not reported as a GPU probe (`backend_update::repo_commit`
/// uses this too).
pub(crate) fn run_with_deadline(
    what: &str,
    mut command: std::process::Command,
    limit: std::time::Duration,
) -> Option<std::io::Result<std::process::Output>> {
    use std::io::Read;
    use std::process::Stdio;

    command.stdout(Stdio::piped()).stderr(Stdio::null());
    let mut child = match command.spawn() {
        Ok(child) => child,
        Err(err) => return Some(Err(err)),
    };
    let deadline = std::time::Instant::now() + limit;
    loop {
        match child.try_wait() {
            Ok(Some(status)) => {
                let mut stdout = Vec::new();
                if let Some(mut pipe) = child.stdout.take() {
                    let _ = pipe.read_to_end(&mut stdout);
                }
                return Some(Ok(std::process::Output {
                    status,
                    stdout,
                    stderr: Vec::new(),
                }));
            }
            Ok(None) => {
                if std::time::Instant::now() >= deadline {
                    let _ = child.kill();
                    let _ = child.wait();
                    eprintln!("[jarvis] {what} overran {limit:?} and was killed");
                    return None;
                }
                std::thread::sleep(std::time::Duration::from_millis(25));
            }
            Err(err) => return Some(Err(err)),
        }
    }
}

/// Samples CPU, RAM and (when present) every GPU.
///
/// The [`System`] handle is reused across calls because `sysinfo` derives CPU
/// percentages from the delta between two refreshes; a fresh one every tick
/// would report zero forever.
///
/// `last_gpus` is a recent graphics card reading to send again instead of
/// starting `nvidia-smi`; `None` takes a fresh one.
pub fn sample_telemetry(
    system: &mut sysinfo::System,
    route_lane: Option<String>,
    last_gpus: Option<Vec<GpuSample>>,
) -> DesktopTelemetry {
    system.refresh_cpu_usage();
    system.refresh_memory();

    let gpus = last_gpus.unwrap_or_else(sample_gpus);
    let first = gpus.first().cloned().unwrap_or_default();

    DesktopTelemetry {
        cpu_percent: system.global_cpu_usage(),
        ram_used_mb: system.used_memory() / (1024 * 1024),
        ram_total_mb: system.total_memory() / (1024 * 1024),
        gpu_temp_c: first.temp_c,
        gpu_util_percent: first.util_percent,
        vram_used_mb: first.vram_used_mb,
        vram_total_mb: first.vram_total_mb,
        gpus,
        route_lane,
        sampled_at: now_ms(),
    }
}

#[cfg(test)]
mod gpu_lines_tests {
    use super::parse_gpu_lines;

    /// Two cards, in `nvidia-smi --format=csv,noheader,nounits` form (made up):
    /// the RTX 2080 SUPER busy, the RTX 2060 idle with no power reading.
    const TWO: &str = "0, 71, 93, 6120, 8192, 201.35, NVIDIA GeForce RTX 2080 SUPER\n\
                       1, 38, 0, 310, 12288, [N/A], NVIDIA GeForce RTX 2060\n";

    #[test]
    fn every_card_is_read_not_only_the_first_line() {
        let got = parse_gpu_lines(TWO);
        assert_eq!(got.len(), 2);
        assert_eq!(got[0].name, "NVIDIA GeForce RTX 2080 SUPER");
        assert_eq!(got[0].temp_c, Some(71));
        assert_eq!(got[0].power_w, Some(201));
        assert_eq!(got[1].index, Some(1));
        assert_eq!(got[1].name, "NVIDIA GeForce RTX 2060");
        assert_eq!(got[1].vram_total_mb, Some(12288));
        assert_eq!(got[1].power_w, None, "[N/A] is no reading, not zero");
    }

    #[test]
    fn a_line_that_is_not_a_card_is_skipped() {
        assert!(parse_gpu_lines("No devices were found\n").is_empty());
        assert!(parse_gpu_lines("").is_empty());
        let got = parse_gpu_lines(&format!("garbage\n{TWO}"));
        assert_eq!(got.len(), 2);
    }

    #[test]
    fn a_comma_in_a_name_cannot_move_the_numbers() {
        let got = parse_gpu_lines("0, 50, 10, 100, 8192, 90.0, Card, with a comma\n");
        assert_eq!(got[0].name, "Card, with a comma");
        assert_eq!(got[0].vram_total_mb, Some(8192));
    }
}

// ---------------------------------------------------------------------------
// Desktop widget
// ---------------------------------------------------------------------------

/// Hides the widget. The keyboard's way out of it.
///
/// The widget is `skipTaskbar` and `focus: false`, so once `toggle_widget` has
/// focused it there is no shell affordance to leave — no title bar, no taskbar
/// button, no Alt+Tab entry. Escape in the page calls this. It hides its own
/// window and nothing else, which is why it is granted to the widget and to no
/// one else.
#[tauri::command]
pub fn hide_widget(app: AppHandle) -> Result<(), String> {
    let window = app
        .get_webview_window(windows::WIDGET_LABEL)
        .ok_or_else(|| "the widget window was not found".to_string())?;
    // `conceal_widget` and not a bare `hide()`: it takes the Acrylic off first,
    // so a window on its way off the screen carries no backdrop
    // (`windows.rs`'s `reveal_quickbar` says why that matters). Still only this
    // window, so the permission described above is unchanged.
    windows::conceal_widget(&window)?;
    // Remembered as hidden, like the hotkey and tray toggle, so it does not
    // come back at the next launch.
    app.state::<windows::WidgetState>()
        .update(|prefs| prefs.visible = false);
    Ok(())
}

/// Expands or collapses the widget. `height` carries the frontend's measured
/// content height when it has one.
#[tauri::command]
pub fn resize_desktop_widget(
    app: AppHandle,
    expanded: bool,
    height: Option<f64>,
) -> Result<(), String> {
    windows::resize_widget(&app, expanded, height)
}

/// Floats the widget above everything (`true`) or lets active windows cover it.
#[tauri::command]
pub fn set_widget_always_on_top(app: AppHandle, always_on_top: bool) -> Result<(), String> {
    windows::set_widget_always_on_top(&app, always_on_top)
}

/// Shows or hides the widget. Returns its new visibility.
#[tauri::command]
pub fn toggle_widget(app: AppHandle) -> Result<bool, String> {
    windows::toggle_widget(&app)
}

/// Persists the widget's geometry immediately instead of waiting for the next
/// flush — used when the frontend knows the user has finished dragging.
#[tauri::command]
pub fn save_widget_position(app: AppHandle, x: Option<f64>, y: Option<f64>) -> Result<(), String> {
    let state = app.state::<windows::WidgetState>();
    if let (Some(x), Some(y)) = (x, y) {
        state.update(|prefs| {
            prefs.x = Some(x);
            prefs.y = Some(y);
        });
    }
    state.flush(&app);
    Ok(())
}

/// The widget's persisted geometry and mode, so it can paint its toggles
/// correctly on first load.
#[tauri::command]
pub fn get_widget_prefs(app: AppHandle) -> windows::WidgetPrefs {
    app.state::<windows::WidgetState>().snapshot()
}

// ---------------------------------------------------------------------------
// Floating face
// ---------------------------------------------------------------------------

/// Whether the floating face is on, where it last sat, and whether clicks
/// pass through it. Settings' "Floating face" toggle reads this to paint
/// itself correctly on load, and so does "Click through to what is behind".
#[tauri::command]
pub fn get_floating(app: AppHandle) -> windows::FloatingPrefs {
    app.state::<windows::FloatingState>().snapshot()
}

/// Turns the floating face on or off, and - with `click_through` - whether
/// clicks on it go to whatever is behind it instead; with `size` (one of
/// [`windows::FLOATING_SIZES`]) it also sets and remembers the face's size.
/// All three are off/default/down-by-default choices, like every new surface in
/// this app; all apply at once with no approval card — none changes anything
/// Atlas does, asks or remembers, only how its own state is shown on screen,
/// so `asks_first.rs`'s list of things that ask first does not apply here.
///
/// ONE command for the three, rather than a second `set_floating_click_through`
/// or `set_floating_size`: a new command means the whole ACL path (a line in
/// `build.rs`, a set in `permissions/surfaces.toml`, a grant in
/// `capabilities/settings.json` and the generated permission file), and what
/// this buys is another box on the same row. Each new argument is `Option`, so
/// the existing callers and tests that send only `enabled` keep working.
/// (The tray's own "Floating face: bigger / smaller" rows call
/// `windows::step_floating_size` directly, because they are not this window.)
///
/// `async`, not a plain command: the first time it turns the face on,
/// `show_floating` builds a window, and Tauri 2.11.5's own docs say that
/// deadlocks on Windows inside a plain command, which runs on the WebView2
/// callback thread rather than off it (bug audit 2026-09-27, desktop-rust
/// finding #3).
#[tauri::command]
pub async fn set_floating(
    app: AppHandle,
    enabled: bool,
    click_through: Option<bool>,
    size: Option<f64>,
) -> Result<bool, String> {
    // Size first: `show_floating` builds the window at the remembered size, so
    // a caller that turns the face on with a new size must have it stored
    // before the window is built.
    if let Some(size) = size {
        windows::set_floating_size(&app, size)?;
    }
    if let Some(click_through) = click_through {
        // Only the preference: the window itself is dealt with by the
        // pointer watcher (`windows::start_floating_hit_watch`), which reads
        // this every tick and changes the window a moment later of its own
        // accord. Nothing is forced here on purpose - the watcher is what
        // knows where the animal is, and until it does, the window keeps
        // taking every click.
        app.state::<windows::FloatingState>()
            .update(|prefs| prefs.click_through = click_through);
    }
    // It may be out to hang about (hangout.rs) with this switch off: a new
    // size or click-through alone must not send it away.
    let was = app.state::<windows::FloatingState>().snapshot().enabled;
    let hanging = !enabled && !was && crate::hangout::hidden_from_captures();
    if !hanging {
        crate::hangout::by_hand(enabled);
    }
    if enabled {
        windows::show_floating(&app)?;
    } else if !hanging && windows::floating_is_open(&app) {
        // Already off is not an error: the checkbox and the tray's toggle
        // can both reach this, and the second one to run must not fail
        // just because the first already did the work.
        windows::hide_floating(&app)?;
    }
    app.state::<windows::FloatingState>()
        .update(|prefs| prefs.enabled = enabled);
    // So Settings' own checkbox repaints if the tray or the hotkey changes
    // this while the window is open (bug audit 2026-09-27, finding #5).
    crate::emit_all(&app, crate::events::FLOATING_CHANGED, enabled);
    Ok(enabled)
}

/// The floating face's own close button (field test, 2026-12-29: there was no
/// way to close it from the face itself). It can only turn the face OFF - the
/// same as unticking "Floating face" in Settings - so the face's window is not
/// granted [`set_floating`], which can also turn it on, resize it and make it
/// click-through.
#[tauri::command]
pub async fn close_floating(app: AppHandle) -> Result<bool, String> {
    set_floating(app, false, None, None).await
}

/// The floating face's own page reporting where its picture is drawn: one
/// character per cell of a `windows::FLOATING_HIT_GRID`-square grid, `1` for
/// a cell the face is drawn in, read left to right and top to bottom; or the
/// empty string when the page cannot measure itself.
///
/// A COMMAND, not an event, and the difference matters. `core:event:allow-emit`
/// would be the shorter road, and `tests/security.mjs` (apps security audit
/// M1) forbids it to every window on purpose: the quickbar trusts what it
/// hears, so a page able to emit could fake the owner's checked voice or an
/// approval card. A command is granted to exactly one window and can do
/// exactly one thing. This one carries geometry only - no words, no picture,
/// nothing about the owner - and clears the grid for anything that is not
/// exactly one grid (`windows::note_floating_hit_mask`).
#[tauri::command]
pub fn note_floating_hit_mask(app: AppHandle, grid: String) {
    windows::note_floating_hit_mask(&app, &grid);
}

/// Whether App lock is on - all the widget needs to know to show an approval
/// card's title only and turn its Approve into "Approve in the Atlas bar"
/// (apps security audit M3). A yes or no, nothing else from the settings.
/// Changes arrive as the `security-changed` event every window hears.
#[tauri::command]
pub fn get_app_lock(app: AppHandle) -> bool {
    crate::lock::current(&app).app_lock
}

/// Whether App lock and "Hide memory lists and chat history" are on, as two
/// yes/no answers and nothing else from the settings - all a face needs to
/// hold back the small nod it gives when Atlas saves a fact, which never
/// plays while either is on (the owner's rule, 2026-09-28; face-moments.js).
/// Changes arrive as the `security-changed` event every window hears; this
/// is the answer before the first one. Reveals nothing a window could not
/// already learn from that event.
#[tauri::command]
pub fn get_lock_flags(app: AppHandle) -> serde_json::Value {
    let s = crate::lock::current(&app);
    serde_json::json!({ "appLock": s.app_lock, "privateAnswers": s.private_answers })
}

/// Where an "Open the card" request asks the card to be shown.
///
/// TWO CALLERS, TWO SURFACES, ON PURPOSE (the Lead's decision, 2026-10-17). Do
/// not simplify this to one target:
/// * [`CardOpen::Hud`] - Settings/Brain's "Open the card" click
///   (`card-link.js`, which sends `target: "hud"`): a deliberate "show me the
///   card" click, and the HUD is the fuller surface (the whole card, with its
///   own Approve and Deny, #488).
/// * [`CardOpen::Quickbar`] - the widget's redirect for App lock, email/tidy
///   and heavy cards: the Atlas bar is where `heavy-approve.js`'s
///   delay-and-scroll gate lives, and moving a button's destination must not
///   remove a safety property. The widget sends no target, which lands here.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum CardOpen {
    /// The full HUD window.
    Hud,
    /// The Atlas bar, the surface that carries the delay-and-scroll gate.
    Quickbar,
}

/// The surface the caller asked for.
///
/// No target means the bar - the widget's redirect, and the safe default: it is
/// the surface that carries the delay-and-scroll gate, never the one that
/// approves at once. A word this build does not know is REFUSED rather than
/// mapped to a default, so a typo in a caller cannot silently pick another
/// window.
pub(crate) fn card_open_target(requested: Option<&str>) -> Result<CardOpen, String> {
    match requested.map(str::trim) {
        None | Some("") | Some("bar") => Ok(CardOpen::Quickbar),
        Some("hud") => Ok(CardOpen::Hud),
        Some(other) => Err(format!(
            "unknown card target {other:?}: expected \"hud\" or \"bar\""
        )),
    }
}

/// "Open the card" in Settings and the Brain (card-link.js), and the widget's
/// Approve when it has to be answered in a window. Decides nothing.
///
/// The caller names the surface (see [`card_open_target`]): card-link asks for
/// the HUD; the widget asks for nothing and keeps the bar, so its heavy/email/
/// App-lock redirect still meets `heavy-approve.js`'s delay-and-scroll gate.
/// The HUD path falls back to the bar if that window is missing, so a click can
/// never do nothing. The command keeps its name: renaming it changes the
/// hand-granted permission identifier in `permissions/surfaces.toml` and every
/// capability that names it, which is churn with no behaviour in it.
///
/// A click is deliberate, so either surface may take the keyboard here. An
/// ARRIVING card is the other direction: it raises the window without focus
/// (`windows::show_hud_quietly`), because it interrupts nobody.
///
/// `id` is used only by the bar: the HUD draws every waiting card from its own
/// queue, so there is no id to hand it.
#[tauri::command]
pub fn open_approval_in_quickbar(
    app: AppHandle,
    id: Option<String>,
    target: Option<String>,
) -> Result<(), String> {
    let id = id
        .map(|s| s.trim().to_string())
        .filter(|s| !s.is_empty() && s.len() <= 200);
    let desired = card_open_target(target.as_deref())?;
    match desired {
        CardOpen::Hud if app.get_webview_window(crate::HUD_LABEL).is_some() => {
            crate::windows::show_hud(&app)
        }
        // The bar was asked for (the widget's redirect, which keeps the gate),
        // or the HUD was asked for and does not exist: the bar shows the card.
        _ => {
            windows::show_quickbar(&app)?;
            crate::emit_quickbar(&app, crate::events::SHOW_APPROVAL, id);
            Ok(())
        }
    }
}

/// Whether the widget's Approve for `id` must go to the Atlas bar instead:
/// the card is an email (action `send_email`), OR this process has not read
/// that card at all yet - an id it cannot see might be an email, so it
/// fails closed, the same way the Windows Hello check treats an unknown card
/// as risky (2026-09-26 bug audit, desktop finding 5).
fn waiting_email(app: &AppHandle, id: &str) -> bool {
    let pending = app.state::<crate::stream::StreamState>().pending();
    let card = pending
        .iter()
        .find(|item| crate::stream::approval_id(item).as_deref() == Some(id));
    match card {
        Some(item) => crate::email_sending::is_email(item),
        None => true,
    }
}

/// Whether the pending card `id` is the update card ("update Atlas").
///
/// Fails CLOSED, like the two around it: an id this process has not read yet,
/// or a row with no action, is NOT the update card, so nothing is started.
fn waiting_update(app: &AppHandle, id: &str) -> bool {
    let pending = app.state::<crate::stream::StreamState>().pending();
    pending
        .iter()
        .find(|item| crate::stream::approval_id(item).as_deref() == Some(id))
        .is_some_and(crate::update::is_update_card)
}

/// The value the pending card `id` sets auto-update to, when it is the chat's
/// auto-update card. Fails CLOSED: an id this process has not read, or any
/// other card, is `None`, so nothing is changed.
fn waiting_auto_update(app: &AppHandle, id: &str) -> Option<bool> {
    let pending = app.state::<crate::stream::StreamState>().pending();
    pending
        .iter()
        .find(|item| crate::stream::approval_id(item).as_deref() == Some(id))
        .and_then(crate::update::auto_update_card_value)
}

/// Whether the request behind `id` was cut off before it reached the card, so
/// nothing on screen is the whole of what would run.
///
/// The gate stores `detail` as `json.dumps(detail)[:4000]`, so a long command
/// arrives as text that no longer parses AND is exactly as long as the cut.
/// `crate::stream::detail_was_cut_off` is the test for that, and it lives
/// beside the row it reads.
///
/// This existed only in the webviews (`main.js`, `widget.js` set
/// `Approve.disabled = ... || approval.cutOff`), which is the same mistake
/// rule 4 made - and the comment above the staleness check in
/// `answer_approval` already says why a disabled button is not a gate: "any
/// window holding the `approvals` capability reaches this directly". So the
/// refusal is re-checked here, on the one path that sends a decision, exactly
/// as the staleness rule is. ARCHITECTURE section 3: every command, in FULL.
///
/// An id this process has not read yet fails CLOSED (it might be cut off),
/// matching `waiting_email`.
fn waiting_cut_off(app: &AppHandle, id: &str) -> bool {
    let pending = app.state::<crate::stream::StreamState>().pending();
    let card = pending
        .iter()
        .find(|item| crate::stream::approval_id(item).as_deref() == Some(id));
    match card {
        Some(item) => crate::stream::detail_was_cut_off(item),
        None => true,
    }
}

/// [`open_approval_in_quickbar`] from inside `answer_approval`, where a
/// failure to open is only logged: the refusal is what the caller needs.
fn show_approval_in_quickbar(app: &AppHandle) {
    if let Err(err) = windows::show_quickbar(app) {
        eprintln!("[jarvis] could not open the Atlas bar for an approval: {err}");
        return;
    }
    crate::emit_quickbar(app, crate::events::SHOW_APPROVAL, ());
}

/// Summons the quickbar with a note prefix already armed.
///
/// The widget cannot emit Tauri events itself without a broader capability
/// grant, so it asks the backend to do it — which also keeps one code path for
/// "arm a note", shared with the `Alt+Shift+N` hotkey.
#[tauri::command]
pub fn prefill_quickbar(app: AppHandle, target: String) -> Result<(), String> {
    let target = note_target(&target)?;
    windows::show_quickbar(&app)?;
    crate::emit_quickbar(&app, crate::events::QUICK_NOTE_SUMMON, target);
    Ok(())
}

/// The backend's name for a note target. An unknown one is refused rather
/// than filed somewhere the owner did not pick (it used to become Logseq).
pub(crate) fn note_target(target: &str) -> Result<&'static str, String> {
    match target.trim().to_ascii_lowercase().as_str() {
        "logseq" | "log" | "journal" => Ok("logseq"),
        "joplin" | "jop" => Ok("joplin"),
        // "vault" meant Joplin until 2026-09-24; it is Obsidian's word.
        "obsidian" | "obs" | "daily" | "vault" => Ok("obsidian"),
        other => Err(format!(
            "\"{other}\" is not a note app Atlas knows - Logseq, Joplin or Obsidian"
        )),
    }
}

/// Which note apps this PC is set up for: `GET /api/notes/capture` with no
/// id (`backend/note-capture.patch`, `jarvis_note_capture.available_targets`).
/// The answer is `{"ok": true, "targets": ["logseq", ...]}` - names only,
/// never a path or a token. The windows show only those; `note-capture.js`
/// reads it, and says why when it cannot.
#[tauri::command]
pub async fn note_targets(app: AppHandle) -> Result<serde_json::Value, String> {
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .get(format!("{}/api/notes/capture", jarvis_base(&app)))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {}", jarvis_base(&app))
            } else {
                format!("unable to reach `/api/notes/capture`: {e}")
            }
        })?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    note_targets_answer(status, &body)
}

/// [`note_targets`]'s reading of the server's answer, on its own so it can be
/// tested against what the backend really sends.
pub(crate) fn note_targets_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    let parsed = serde_json::from_str::<serde_json::Value>(body).ok();
    if (200..300).contains(&status) {
        if let Some(v) = parsed.filter(|v| v.get("targets").is_some_and(|t| t.is_array())) {
            return Ok(v);
        }
    }
    if status == 404 || (200..300).contains(&status) {
        // A backend from before this: a bare GET was "no note with that id".
        return Err(
            "this PC's Atlas does not say which note apps are set up yet - \
                    copy the new backend files in (run apply-patches.ps1)"
                .to_string(),
        );
    }
    Err(server_sentence(status, "/api/notes/capture", body))
}

/// Files a note in Logseq, Joplin or Obsidian - the owner's own words, no model.
///
/// Posts to `/api/notes/capture` (`backend/note-capture.patch`). The backend
/// writes through `jarvis_gate` under the owner's own action names
/// (`append_logseq_journal`, `create_joplin_note`), so the tier in their
/// `jarvis-framework.toml` decides whether an approval card comes first.
///
/// This used to post a chat turn asking the model to call two tools that
/// existed nowhere, and could only report the model's own account of what it
/// did. Now the answer is the backend's: `state` is `"filed"` (and it read
/// the note back), `"waiting"` (a card is up - poll [`capture_note_status`]),
/// `"not_filed"` (said no, nobody answered, refused - with the reason) or
/// `"failed"`. The widget and the quickbar say exactly that.
#[tauri::command]
pub async fn capture_note(
    app: AppHandle,
    target: String,
    text: String,
) -> Result<serde_json::Value, String> {
    let text = text.trim();
    if text.is_empty() {
        return Err("nothing to capture".to_string());
    }
    let target = note_target(&target)?;
    let payload = serde_json::json!({ "target": target, "text": text });
    let response = jarvis_client(Some(CAPTURE_TIMEOUT))?
        .post(format!("{}/api/notes/capture", jarvis_base(&app)))
        .headers(jarvis_headers(&app)?)
        .json(&payload)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {}", jarvis_base(&app))
            } else {
                format!("the note could not be sent: {e}")
            }
        })?;
    note_answer(response, "/api/notes/capture").await
}

/// How a note filed with [`capture_note`] ended. Never carries the note's text.
#[tauri::command]
pub async fn capture_note_status(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    let id = id.trim();
    if id.is_empty() {
        return Err("that note has no id to look up".to_string());
    }
    let path = format!("/api/notes/capture?id={}", encode_path_segment(id));
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .get(format!("{}{path}", jarvis_base(&app)))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {}", jarvis_base(&app))
            } else {
                format!("unable to reach `/api/notes/capture`: {e}")
            }
        })?;
    note_answer(response, "/api/notes/capture").await
}

/// The capture routes answer 200 (finished) or 202 (waiting) with the job;
/// anything else becomes a sentence.
async fn note_answer(response: reqwest::Response, path: &str) -> Result<serde_json::Value, String> {
    let status = response.status();
    let body = response.text().await.unwrap_or_default();
    if status.is_success() {
        return serde_json::from_str(&body)
            .map_err(|_| "the server's answer about the note could not be read".to_string());
    }
    if status.as_u16() == 404 && !body.contains("\"state\"") {
        return Err(
            "this Atlas backend cannot file notes yet - apply the backend \
                    patches (note-capture.patch) to turn it on. Nothing was filed."
                .to_string(),
        );
    }
    // A refusal the server explained ("no Logseq graph folder at ...", "no
    // Joplin token is set ...") carries a `message`; prefer it.
    if let Ok(v) = serde_json::from_str::<serde_json::Value>(&body) {
        if let Some(m) = v.get("message").and_then(|m| m.as_str()) {
            return Err(m.to_string());
        }
    }
    Err(server_sentence(status.as_u16(), path, &body))
}

// ---------------------------------------------------------------------------
// The second graphics card (backend/second-card.patch, docs/SECOND-CARD.md)
// ---------------------------------------------------------------------------

/// The one route both second-card commands use, and `vision.rs` reads too.
pub(crate) const SECOND_CARD_PATH: &str = "/api/second-card";

/// What a backend without `jarvis_second_card.py` is told to do about it.
/// The page shows this sentence; it never sees a status code or a body.
pub(crate) const SECOND_CARD_UPDATE: &str =
    "This PC's Atlas does not have the second graphics card part yet. \
     Update the backend by running apply-patches.ps1, then open this again.";

/// A transport failure in plain words. Never the request, never a header:
/// the only thing named is the address the owner typed in Settings.
fn second_card_unreachable(err: &reqwest::Error, _base: &str) -> String {
    // The plain words both apps use (plain_errors.rs, from the one list in
    // tools/gen_plain_error_cases.py): what happened, then what to do.
    crate::plain_errors::unreachable_words(err.is_connect(), err.is_timeout())
}

/// The backend's own sentence (`{"error": "..."}`), first letter raised,
/// words unchanged - JARVIS-API.md section 12 says to show it word for word.
/// With no sentence, a plain line with the status code, never the body.
fn second_card_refusal(code: u16, body: &str) -> String {
    // A key the owner removed or retired on the PC (docs/PAIRING-DESIGN.md
    // 5.3): the reason in words, not "bad or missing X-Jarvis-Token".
    if code == 401 {
        if let Some(words) = crate::devices::refused_key_words(body) {
            return words.to_string();
        }
    }
    let said = serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .and_then(|v| v.get("error").and_then(|e| e.as_str()).map(str::to_string));
    match said {
        Some(reason) if !reason.trim().is_empty() => {
            let mut s = reason.trim().to_string();
            if let Some(first) = s.get(0..1) {
                let upper = first.to_uppercase();
                s.replace_range(0..1, &upper);
            }
            s
        }
        _ => format!("Atlas refused the request (HTTP {code})."),
    }
}

/// [`second_card_refusal`] under a name other routes can use: the backend's
/// own `error` sentence, first letter raised, or a plain line with the code.
/// Settings' Voice section and "This backend supports" use it.
pub(crate) fn backend_refusal(code: u16, body: &str) -> String {
    second_card_refusal(code, body)
}

/// [`second_card_unreachable`] under a name other routes can use.
pub(crate) fn backend_unreachable(err: &reqwest::Error, base: &str) -> String {
    second_card_unreachable(err, base)
}

/// Whether a 404/503 means "this backend has no second-card module": a 404
/// (no such route - an older backend), or the route's own 503
/// `{"available": false}` when `jarvis_second_card.py` is missing. A POST 503
/// with an `error` sentence and no `available: false` is a real refusal ("no
/// capable second card"), and is NOT this.
fn second_card_missing(code: u16, body: &str) -> bool {
    if code == 404 {
        return true;
    }
    code == 503
        && serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .and_then(|v| v.get("available").and_then(|a| a.as_bool()))
            == Some(false)
}

/// [`get_second_card`]'s reading of the server's answer, on its own so it can
/// be tested against `tests/fixtures/second-card-cases.json` (the real
/// `status()` output).
///
/// * 200 with `detected` and `features` - `status()` itself, passed on as is.
/// * 404, or 503 `{"available": false}` - `{"available": false, "why":
///   "<update the backend>"}`, so the page says what to do rather than error.
/// * anything else - the backend's own sentence, or a plain line.
pub(crate) fn second_card_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        let parsed = serde_json::from_str::<serde_json::Value>(body).ok();
        return parsed
            .filter(|v| {
                v.get("detected").is_some_and(|d| d.is_object())
                    && v.get("features").is_some_and(|f| f.is_array())
            })
            .ok_or_else(|| {
                "Atlas answered, but not in a way this app can read. \
                 Update the backend by running apply-patches.ps1."
                    .to_string()
            });
    }
    if second_card_missing(status, body) {
        return Ok(serde_json::json!({ "available": false, "why": SECOND_CARD_UPDATE }));
    }
    Err(second_card_refusal(status, body))
}

/// [`set_second_card`]'s reading of the server's answer. 200 is the backend's
/// `{"ok", "enabled", "pending", "message"}` as is: `pending: true` means an
/// approval card is up and NOTHING is on yet. Every refusal (409 a card
/// already waits, 400 the main switch or a needed feature is off, 503 no
/// capable card) is the backend's own sentence.
pub(crate) fn second_card_change_answer(
    status: u16,
    body: &str,
) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.is_object())
            .ok_or_else(|| "Atlas answered, but not in a way this app can read.".to_string());
    }
    if second_card_missing(status, body) {
        return Err(SECOND_CARD_UPDATE.to_string());
    }
    Err(second_card_refusal(status, body))
}

/// A switch name the backend could know: `master` or a feature id, lower-case
/// letters and underscores only. The backend refuses an unknown one with its
/// own sentence; this only keeps anything else from being sent at all.
pub(crate) fn second_card_feature(feature: &str) -> Result<&str, String> {
    let f = feature.trim();
    if f.is_empty() || f.len() > 40 || !f.bytes().all(|b| b.is_ascii_lowercase() || b == b'_') {
        return Err("That is not one of the second graphics card's switches.".to_string());
    }
    Ok(f)
}

/// What the second graphics card could do on this PC, and which of its
/// switches are on: `GET /api/second-card` (`jarvis_second_card.status()`).
///
/// Settings window only (permissions/surfaces.toml, `settings-surface`). The
/// answer names the cards and their hardware ids (`GPU-...`) and carries the
/// one-line PowerShell `pin_command`; it never carries a token. The token goes
/// out in `X-Jarvis-Token` through [`jarvis_headers`], with `X-Jarvis-Client:
/// hud`, the same as every other call to Atlas, and is never logged or put in
/// an error.
#[tauri::command]
pub async fn get_second_card(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .get(format!("{base}{SECOND_CARD_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| second_card_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    second_card_answer(status, &body)
}

/// One second-card switch on or off: `POST /api/second-card` with
/// `{"feature", "enabled"}`.
///
/// This approves nothing. ON only raises one approval card on the PC and the
/// phone (action `second_card_enable`, tier `ask`), and the answer says
/// `pending: true` until the owner decides it there. OFF is immediate, because
/// it only narrows what runs. There is no form that sends more than one
/// switch. Settings window only, like [`get_second_card`].
///
/// ON is held while the event stream is stale - rule 4, the same
/// one-direction hold as [`set_big_model`]: the card it raises should be
/// answered by someone looking at a live queue. OFF always goes through.
#[tauri::command]
pub async fn set_second_card(
    app: AppHandle,
    feature: String,
    enabled: bool,
) -> Result<serde_json::Value, String> {
    let feature = second_card_feature(&feature)?;
    if enabled && app.state::<crate::stream::StreamState>().link().stale {
        return Err(
            "The connection to Atlas is catching up, so nothing can be turned on until \
             it does. Turning things off still works."
                .to_string(),
        );
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(CAPTURE_TIMEOUT))?
        .post(format!("{base}{SECOND_CARD_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "feature": feature, "enabled": enabled }))
        .send()
        .await
        .map_err(|e| second_card_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    second_card_change_answer(status, &body)
}

/// A feature id `assign` may name for the third card - never "master" or
/// "combined" (those have no third-card lane): reuses [`second_card_feature`]'s
/// shape check (lower-case letters and underscores) - the backend refuses
/// anything that is not one of its seven feature ids with its own sentence.
pub(crate) fn second_card_third_feature(assign: &str) -> Result<&str, String> {
    second_card_feature(assign)
}

/// Moving one of the second card's own features onto a third, capable
/// graphics card - or moving it back off: `POST /api/second-card` with
/// `{"feature": "third", "assign": "<feature id>" | null}` (2026-09-28).
///
/// `assign: None` unassigns at once, no card - the same OFF direction as
/// every other switch here. `assign: Some(id)` raises one approval card
/// naming the physical third card (action `second_card_third_assign`,
/// tier `ask`); the answer says `pending: true` until the owner decides
/// it there. Settings window only, like [`get_second_card`]/[`set_second_card`].
///
/// Assigning is held while the event stream is stale (rule 4, the same
/// hold [`set_second_card`]'s own ON already has); unassigning always
/// goes through.
#[tauri::command]
pub async fn set_third_card(
    app: AppHandle,
    assign: Option<String>,
) -> Result<serde_json::Value, String> {
    let assign = match assign.as_deref() {
        Some(id) => Some(second_card_third_feature(id)?.to_string()),
        None => None,
    };
    if assign.is_some() && app.state::<crate::stream::StreamState>().link().stale {
        return Err(
            "The connection to Atlas is catching up, so nothing can be moved until it \
             does. Moving it back off still works."
                .to_string(),
        );
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(CAPTURE_TIMEOUT))?
        .post(format!("{base}{SECOND_CARD_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "feature": "third", "assign": assign }))
        .send()
        .await
        .map_err(|e| second_card_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    second_card_change_answer(status, &body)
}

/// "Which card everyday chat runs on" - the owner's own choice, and the one
/// route that changes it (2026-10-05).
///
/// The card NAME is the `GPU-...` id nvidia-smi prints, never a slot number:
/// numbers can change when a card is moved, and the backend pins a card by
/// its id (`jarvis_second_card._card_by`). A name that is not one of this
/// PC's cards is refused by the backend with its own sentence; this only
/// keeps anything that is obviously not an id from being sent at all.
pub(crate) fn chat_card_id(card: &str) -> Result<&str, String> {
    let want = card.trim();
    if want.is_empty()
        || want.len() > 64
        || !want.starts_with("GPU-")
        || !want.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'-')
    {
        return Err("That is not one of this PC's graphics cards.".to_string());
    }
    Ok(want)
}

/// Everyday chat on one card, or back to leaving it to Ollama: `POST
/// /api/second-card` with `{"feature": "chat_card", "action": ..., "card": ...}`.
///
/// `action: "pin"` raises ONE approval card (action `chat_card_pin`, tier
/// `ask`) and changes nothing until a person says yes on the PC or the phone;
/// the answer says `pending: true` while it waits. `action: "leave"` is
/// immediate and needs no card, because it only takes the pin away - the same
/// one-direction hold as every other switch here: pinning is held while the
/// event stream is stale (rule 4), leaving it to Ollama always goes through.
/// Settings window only, like [`get_second_card`].
#[tauri::command]
pub async fn set_chat_card(
    app: AppHandle,
    action: String,
    card: Option<String>,
) -> Result<serde_json::Value, String> {
    let leaving = match action.trim() {
        "leave" => true,
        "pin" => false,
        _ => {
            return Err(
                "That is not one of the two choices for which card everyday chat runs on."
                    .to_string(),
            )
        }
    };
    let card = match card.as_deref() {
        Some(id) if !leaving => Some(chat_card_id(id)?.to_string()),
        _ => None,
    };
    if !leaving && card.is_none() {
        return Err("Choose a graphics card to pin everyday chat to.".to_string());
    }
    if !leaving && app.state::<crate::stream::StreamState>().link().stale {
        return Err(
            "The connection to Atlas is catching up, so a card cannot be pinned until \
             it does. Going back to leaving it to Ollama still works."
                .to_string(),
        );
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(CAPTURE_TIMEOUT))?
        .post(format!("{base}{SECOND_CARD_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({
            "feature": "chat_card",
            "action": if leaving { "leave" } else { "pin" },
            "card": card,
        }))
        .send()
        .await
        .map_err(|e| second_card_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    second_card_change_answer(status, &body)
}

/// "When to suggest the bigger model"'s one write - spelled out as its own
/// literal constant, not built from [`SECOND_CARD_PATH`] by concatenation,
/// so `tools/check_parity.py` (which finds a route by its literal `/api/...`
/// text in the source) sees it as the distinct route it is.
pub(crate) const SECOND_CARD_SUGGEST_PATH: &str = "/api/second-card/suggest";

/// One of the two "suggest the bigger model" signals: `struggle` or
/// `correction`. Kept as its own check for the same reason
/// [`second_card_feature`] is: the backend refuses anything else with its
/// own sentence, this only keeps anything else from being sent at all.
pub(crate) fn second_card_suggest_signal(signal: &str) -> Result<&str, String> {
    match signal {
        "struggle" | "correction" => Ok(signal),
        _ => Err("That is not one of the two suggestion settings.".to_string()),
    }
}

/// "When to suggest the bigger model" - one switch on or off: `POST
/// /api/second-card/suggest {"signal", "enabled"}`.
///
/// NO approval card either way (jarvis_second_card.py's own docstring: this
/// only changes whether Atlas may OFFER "combined" on its own, never what
/// it may do without a person's yes - the same reasoning [`set_manner`] and
/// [`set_humor`] already use). Held on a stale link all the same (rule 4:
/// nothing is sent while the link is stale). Settings window only, like
/// [`get_second_card`]/[`set_second_card`].
#[tauri::command]
pub async fn set_second_card_suggest(
    app: AppHandle,
    signal: String,
    enabled: bool,
) -> Result<serde_json::Value, String> {
    let signal = second_card_suggest_signal(&signal)?;
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err(
            "The connection to Atlas is catching up, so nothing can be sent until it does."
                .to_string(),
        );
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(CAPTURE_TIMEOUT))?
        .post(format!("{base}{SECOND_CARD_SUGGEST_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "signal": signal, "enabled": enabled }))
        .send()
        .await
        .map_err(|e| second_card_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    second_card_change_answer(status, &body)
}

// ---------------------------------------------------------------------------
// "This backend supports": the capabilities GET /api/version reports
// ---------------------------------------------------------------------------

/// Whether one `capabilities` entry means "present" - the phone's
/// `asCapabilityFlag` (ApiModels.kt), so both apps show the same list.
///
/// `true`, a non-empty object (a capability that carries detail, like
/// `power`), or a non-empty string other than "false". Anything else -
/// `false`, `{}`, a number, `null`, a list - is absent: a client that hides
/// what it could have shown is a smaller failure than one that shows what
/// is not there.
pub(crate) fn capability_present(value: &serde_json::Value) -> bool {
    match value {
        serde_json::Value::Bool(b) => *b,
        serde_json::Value::String(s) => !s.is_empty() && !s.eq_ignore_ascii_case("false"),
        serde_json::Value::Object(m) => !m.is_empty(),
        _ => false,
    }
}

/// [`get_backend_capabilities`]'s reading of `GET /api/version`: the
/// server's name, the API number and two sorted lists of capability NAMES -
/// what it has and what it reports not having. Only the names leave here;
/// what a capability carries (`power` carries the mode and quiet hours) is
/// not passed on, because the page shows names only.
pub(crate) fn capabilities_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if !(200..300).contains(&status) {
        if status == 404 {
            return Err(
                "Something answered at that address, but it is not an Atlas server that \
                 reports what it supports."
                    .to_string(),
            );
        }
        return Err(backend_refusal(status, body));
    }
    let version = serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object())
        .ok_or_else(|| "Atlas answered, but not in a way this app can read.".to_string())?;
    let mut on = Vec::new();
    let mut off = Vec::new();
    if let Some(caps) = version.get("capabilities").and_then(|c| c.as_object()) {
        for (name, value) in caps {
            if capability_present(value) {
                on.push(name.clone());
            } else {
                off.push(name.clone());
            }
        }
    }
    on.sort();
    off.sort();
    Ok(serde_json::json!({
        "server": version.get("server").and_then(|s| s.as_str()).unwrap_or(""),
        "api": version.get("api").and_then(|a| a.as_i64()),
        "on": on,
        "off": off,
    }))
}

/// What the quickbar says when the owner turns on a temporary chat and the
/// PC's backend has no such thing (JARVIS-API.md section 18.1). The phone
/// says the same (`TemporaryChat.UNAVAILABLE`).
pub(crate) const TEMPORARY_UNAVAILABLE: &str = "Incognito isn't available on this PC's \
     version of Atlas, so nothing was sent. Run apply-patches.ps1 on the PC to update it.";

/// Whether `GET /api/version`'s answer says the running server has a
/// temporary chat: `capabilities.temporary_chat` present, read the way the
/// phone reads a capability. Anything else - an older server, an unreadable
/// answer, an error status - is "no": a temporary chat that is not one would
/// use, learn from and keep what the owner said.
pub(crate) fn temporary_chat_in_version(status: u16, body: &str) -> bool {
    (200..300).contains(&status)
        && serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .and_then(|v| {
                v.get("capabilities")
                    .and_then(|c| c.get("temporary_chat"))
                    .cloned()
            })
            .is_some_and(|v| capability_present(&v))
}

/// Whether `GET /api/version`'s answer says the backend asks Windows Hello
/// itself for a risky approval made on its own PC: `capabilities.owner_check`
/// is `"backend"` (owner-check.patch, docs/APPROVAL-GAP-DESIGN.md step 1).
/// Anything else - an older backend, an unreadable answer, an error status -
/// is "no", and this app keeps asking Windows Hello itself, as before.
pub(crate) fn owner_check_in_version(status: u16, body: &str) -> bool {
    (200..300).contains(&status)
        && serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .and_then(|v| {
                v.get("capabilities")
                    .and_then(|c| c.get("owner_check"))
                    .and_then(|o| o.as_str().map(str::to_string))
            })
            .is_some_and(|o| o == "backend")
}

/// [`owner_check_in_version`], asked of the running backend. Never an error:
/// a backend that cannot say is one that does not ask.
pub(crate) async fn backend_owner_check(app: &AppHandle) -> bool {
    let base = jarvis_base(app);
    let Ok(client) = jarvis_client(Some(APPROVAL_TIMEOUT)) else {
        return false;
    };
    let Ok(headers) = jarvis_headers(app) else {
        return false;
    };
    match client
        .get(format!("{base}/api/version"))
        .headers(headers)
        .send()
        .await
    {
        Ok(response) => {
            let status = response.status().as_u16();
            let body = response.text().await.unwrap_or_default();
            owner_check_in_version(status, &body)
        }
        Err(_) => false,
    }
}

/// Whether this app talks to the backend on this PC itself: the address in
/// use is loopback (`localhost`, `127.x.x.x`, `::1`). The backend asks
/// Windows Hello only for approvals that reach it from its own PC, so only
/// then may this app leave the asking to it.
pub(crate) fn base_is_this_pc(app: &AppHandle) -> bool {
    base_is_loopback(&jarvis_base(app))
}

/// The backend's own sentence for an Approve it refused on the owner-check
/// (owner-check.patch): a 403 or 503 whose body carries `owner_check` and an
/// `error`. It is shown as it is - "Windows Hello is not set up on this PC,
/// ..." - rather than inside "the server answered HTTP 403". A 409 keeps the
/// usual form, which the windows read as "no longer waiting".
pub(crate) fn owner_check_refusal(status: u16, body: &str) -> Option<String> {
    if !matches!(status, 403 | 503) {
        return None;
    }
    let v = serde_json::from_str::<serde_json::Value>(body).ok()?;
    v.get("owner_check")?;
    v.get("error")
        .and_then(|e| e.as_str())
        .map(str::trim)
        .filter(|e| !e.is_empty())
        .map(str::to_string)
}

/// The PC's words when an approval was only the FIRST of the two yeses the
/// owner asked for (`202`, `owner_check: "second_confirmation"`,
/// `jarvis_owner_check.SECOND_YES`). The card is still waiting. `None` for
/// every other answer. The pages match on [`FIRST_YES_WORDS`]' opening.
pub(crate) fn first_yes_of_two(status: u16, body: &str) -> Option<String> {
    if status != 202 {
        return None;
    }
    let v = serde_json::from_str::<serde_json::Value>(body).ok()?;
    if v.get("owner_check")?.as_str()? != "second_confirmation" {
        return None;
    }
    Some(FIRST_YES_WORDS.to_string())
}

/// `jarvis_owner_check.SECOND_YES`, word for word (the phone says the same).
pub(crate) const FIRST_YES_WORDS: &str = "That is your first yes. Approve the card once more \
     to confirm - nothing has been approved yet.";

#[cfg(test)]
mod first_yes_tests {
    use super::{first_yes_of_two, FIRST_YES_WORDS};

    #[test]
    fn only_the_first_of_two_yeses_is_held_back() {
        let first = r#"{"ok":false,"owner_check":"second_confirmation","first_yes":true}"#;
        assert_eq!(
            first_yes_of_two(202, first).as_deref(),
            Some(FIRST_YES_WORDS)
        );
        assert_eq!(first_yes_of_two(200, r#"{"ok":true}"#), None);
        assert_eq!(first_yes_of_two(202, r#"{"ok":true}"#), None);
        assert_eq!(first_yes_of_two(200, first), None);
    }
}

async fn temporary_chat_supported(app: &AppHandle) -> Result<bool, String> {
    let base = jarvis_base(app);
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .get(format!("{base}/api/version"))
        .headers(jarvis_headers(app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    Ok(temporary_chat_in_version(status, &body))
}

/// Can this PC hold a temporary chat? The quickbar asks when the owner turns
/// one on, and says [`TEMPORARY_UNAVAILABLE`] rather than pretend. Read only.
#[tauri::command]
pub async fn temporary_chat_available(app: AppHandle) -> Result<bool, String> {
    temporary_chat_supported(&app).await
}

/// What the quickbar says when the owner turns on Incognito and the PC's
/// backend has no such thing (JARVIS-API.md section 156). Nothing is sent.
/// The mode's name in the bar is "Incognito" (owner, 2026-10-27); the
/// command and the capability it checks are unchanged.
pub(crate) const PRIVATE_UNAVAILABLE: &str = "Incognito isn't available on this PC's \
     version of Atlas, so nothing was sent. Run apply-patches.ps1 on the PC to update it.";

/// Whether `GET /api/version`'s answer says the running server has a private
/// chat: `capabilities.private_chat` present, read the strict way the
/// temporary capability is. Anything else - an older server, an unreadable
/// answer, an error status - is "no": a private turn that is not one would
/// run tools and write to disk.
pub(crate) fn private_chat_in_version(status: u16, body: &str) -> bool {
    (200..300).contains(&status)
        && serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .and_then(|v| {
                v.get("capabilities")
                    .and_then(|c| c.get("private_chat"))
                    .cloned()
            })
            // Stricter than `capability_present`: a private turn is a write
            // promise, so ONLY JSON `true` counts; a name-shaped or garbage
            // string is not a capability this app may trust.
            .is_some_and(|v| v.as_bool() == Some(true))
}

async fn private_chat_supported(app: &AppHandle) -> Result<bool, String> {
    let base = jarvis_base(app);
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .get(format!("{base}/api/version"))
        .headers(jarvis_headers(app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    Ok(private_chat_in_version(status, &body))
}

/// Can this PC hold a private chat? The quickbar asks when the owner turns one
/// on, and says [`PRIVATE_UNAVAILABLE`] rather than pretend. Read only.
#[tauri::command]
pub async fn private_chat_available(app: AppHandle) -> Result<bool, String> {
    private_chat_supported(&app).await
}

/// What the Atlas server says it supports: `GET /api/version`'s
/// `capabilities`, as two lists of names - the list the phone shows under
/// "This backend". Read only.
///
/// Settings window only (permissions/surfaces.toml, `settings-surface`). The
/// token goes out in `X-Jarvis-Token` through [`jarvis_headers`], with
/// `X-Jarvis-Client: hud`, like every other call to Atlas, and is never
/// logged or put in an error.
#[tauri::command]
pub async fn get_backend_capabilities(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .get(format!("{base}/api/version"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    capabilities_answer(status, &body)
}

#[cfg(test)]
mod capabilities_tests {
    use super::{
        base_is_loopback, capabilities_answer, capability_present, owner_check_in_version,
        owner_check_refusal,
    };
    use serde_json::json;

    #[test]
    fn only_a_backend_that_says_backend_asks_windows_hello_itself() {
        let say = |v: serde_json::Value| v.to_string();
        let with = say(json!({"capabilities": {"owner_check": "backend"}}));
        assert!(owner_check_in_version(200, &with));
        // Anything else: this app keeps asking itself, as before.
        assert!(!owner_check_in_version(500, &with));
        assert!(!owner_check_in_version(
            200,
            &say(json!({"capabilities": {"owner_check": false}}))
        ));
        assert!(!owner_check_in_version(
            200,
            &say(json!({"capabilities": {"owner_check": true}}))
        ));
        assert!(!owner_check_in_version(
            200,
            &say(json!({"capabilities": {}}))
        ));
        assert!(!owner_check_in_version(200, "not json"));
    }

    #[test]
    fn only_a_loopback_address_is_this_pc() {
        for yes in [
            "http://127.0.0.1:4719",
            "http://localhost:4719",
            "http://LOCALHOST:4719/",
            "http://[::1]:4719",
            "http://127.0.0.2:4719",
        ] {
            assert!(base_is_loopback(yes), "{yes}");
        }
        for no in [
            "http://100.64.0.5:4719",
            "http://my-pc.tail1234.ts.net:4719",
            "http://192.168.1.20:4719",
            "not a url",
            "",
        ] {
            assert!(!base_is_loopback(no), "{no}");
        }
    }

    #[test]
    fn the_backends_own_refusal_is_shown_as_it_is() {
        let body = json!({"ok": false, "owner_check": "not_set_up",
                          "error": "Windows Hello is not set up on this PC"})
        .to_string();
        assert_eq!(
            owner_check_refusal(403, &body).as_deref(),
            Some("Windows Hello is not set up on this PC")
        );
        assert!(owner_check_refusal(503, &body).is_some());
        // A 409 keeps "the server answered HTTP 409", which the windows read
        // as "no longer waiting"; other bodies are the usual error.
        assert!(owner_check_refusal(409, &body).is_none());
        assert!(owner_check_refusal(403, &json!({"error": "bad token"}).to_string()).is_none());
        assert!(owner_check_refusal(403, "not json").is_none());
    }

    #[test]
    fn present_means_what_it_means_on_the_phone() {
        for yes in [
            json!(true),
            json!({"mode": "active"}),
            json!("on"),
            json!("yes"),
        ] {
            assert!(capability_present(&yes), "{yes} should count");
        }
        for no in [
            json!(false),
            json!({}),
            json!(""),
            json!("false"),
            json!("FALSE"),
            json!(1),
            json!(null),
            json!([true]),
        ] {
            assert!(!capability_present(&no), "{no} should not count");
        }
    }

    #[test]
    fn names_only_sorted_in_two_lists() {
        let body = json!({
            "api": 1,
            "server": "jarvis_hud",
            "capabilities": {
                "voice": true,
                "approvals": true,
                "power": {"mode": "quiet", "why": "you set it", "quiet_hours": "22-7"},
                "appearance": false,
                "second_card": {},
                "models": "true"
            }
        })
        .to_string();
        let got = capabilities_answer(200, &body).expect("reads");
        assert_eq!(got["on"], json!(["approvals", "models", "power", "voice"]));
        assert_eq!(got["off"], json!(["appearance", "second_card"]));
        assert_eq!(got["server"], "jarvis_hud");
        assert_eq!(got["api"], 1);
        // What a capability carries does not leave: names only.
        assert!(!got.to_string().contains("quiet_hours"));
    }

    #[test]
    fn the_rebuilt_hello_reads_as_the_phone_would_read_it() {
        // backend/rebuilt/jarvis_events.hello()'s `capabilities`, run on
        // 2026-09-24 with none of the owner's own modules present (so most
        // are false); `power` and `voice` shortened, their shape kept.
        let body = json!({"api": 1, "server": "jarvis-hud", "capabilities": {
            "approvals": false, "memory": true, "models": false, "skills": false,
            "power": {"mode": "active", "why": "startup", "quiet_hours": false},
            "voice": {"enabled": true, "mode": "owner", "enrolled": false},
            "persona": false, "appearance": false, "connectors": {}
        }})
        .to_string();
        let got = capabilities_answer(200, &body).expect("reads");
        assert_eq!(got["on"], json!(["memory", "power", "voice"]));
        assert_eq!(
            got["off"],
            json!([
                "appearance",
                "approvals",
                "connectors",
                "models",
                "persona",
                "skills"
            ])
        );
    }

    #[test]
    fn an_old_or_odd_answer_is_a_sentence() {
        let bare = capabilities_answer(200, r#"{"api": 1}"#).expect("reads");
        assert_eq!(bare["on"], json!([]));
        assert_eq!(bare["off"], json!([]));
        assert!(capabilities_answer(200, "<html>").is_err());
        let gone = capabilities_answer(404, "").unwrap_err();
        assert!(gone.contains("not an Atlas server"), "{gone}");
        let refused = capabilities_answer(401, r#"{"error": "token required"}"#).unwrap_err();
        assert_eq!(refused, "Token required");
    }
}

#[cfg(test)]
mod second_card_tests {
    use super::{
        second_card_answer, second_card_change_answer, second_card_feature,
        second_card_third_feature, SECOND_CARD_UPDATE,
    };

    /// The real `status()` output, one per case, made by
    /// `tools/gen_second_card_cases.py` - never hand-written here.
    const CASES: &str = include_str!("../../tests/fixtures/second-card-cases.json");

    fn cases() -> serde_json::Value {
        serde_json::from_str(CASES).expect("second-card-cases.json is JSON")
    }

    #[test]
    fn every_real_status_is_passed_on_unchanged() {
        let doc = cases();
        let all = doc["cases"].as_object().expect("cases");
        assert!(all.len() >= 6, "fewer cases than the fixture promised");
        for (name, status) in all {
            let body = status.to_string();
            let got = second_card_answer(200, &body).unwrap_or_else(|e| panic!("{name}: {e}"));
            assert_eq!(&got, status, "{name}");
        }
    }

    #[test]
    fn an_older_backend_is_told_to_update_not_shown_an_error() {
        // 404: no such route. 503 {"available": false}: the patch is in but
        // jarvis_second_card.py is missing (second-card.patch's own answer).
        for (code, body) in [
            (404, ""),
            (404, "<html>Not Found</html>"),
            (
                503,
                r#"{"available": false, "error": "ModuleNotFoundError: No module named 'jarvis_second_card'"}"#,
            ),
        ] {
            let got = second_card_answer(code, body).expect("not an error");
            assert_eq!(got["available"], false, "{code}");
            assert_eq!(got["why"], SECOND_CARD_UPDATE);
            assert!(!got.to_string().contains("ModuleNotFoundError"));
            assert_eq!(
                second_card_change_answer(code, body).unwrap_err(),
                SECOND_CARD_UPDATE
            );
        }
        assert!(SECOND_CARD_UPDATE.contains("apply-patches.ps1"));
    }

    #[test]
    fn a_refusal_is_the_backends_own_sentence_never_its_json() {
        // jarvis_second_card.request_change's real refusals.
        let busy = r#"{"error": "a card to turn on \"Pictures\" is already waiting - approve or deny that one"}"#;
        assert_eq!(
            second_card_change_answer(409, busy).unwrap_err(),
            "A card to turn on \"Pictures\" is already waiting - approve or deny that one"
        );
        let no_card = r#"{"error": "The second graphics card cannot be turned on: only one graphics card found (the NVIDIA GeForce RTX 2080 SUPER)."}"#;
        let said = second_card_change_answer(503, no_card).unwrap_err();
        assert!(said.starts_with("The second graphics card cannot be turned on"));
        assert_ne!(
            said, SECOND_CARD_UPDATE,
            "a real 503 refusal read as 'update'"
        );
        // No sentence: a plain line, and never the body.
        let odd = second_card_answer(500, "<html>boom</html>").unwrap_err();
        assert!(!odd.contains("<html>") && odd.contains("500"), "{odd}");
        // A 200 that is not status() is not passed on.
        assert!(second_card_answer(200, r#"{"ok": true}"#).is_err());
        assert!(second_card_answer(200, "not json").is_err());
    }

    #[test]
    fn on_is_pending_until_the_card_is_decided() {
        // request_change's real 200 answers.
        let up = r#"{"ok": true, "enabled": false, "pending": true, "message": "Approve the card on your PC or phone to turn it on. Nothing changes until you do."}"#;
        let got = second_card_change_answer(200, up).unwrap();
        assert_eq!(got["pending"], true);
        assert_eq!(got["enabled"], false);
        let off = r#"{"ok": true, "enabled": false, "pending": false, "message": "\"Pictures\" is off."}"#;
        assert_eq!(
            second_card_change_answer(200, off).unwrap()["pending"],
            false
        );
    }

    #[test]
    fn only_a_switch_name_is_sent() {
        let doc = cases();
        for f in doc["cases"]["capable_off"]["features"].as_array().unwrap() {
            let id = f["id"].as_str().unwrap();
            assert_eq!(second_card_feature(id), Ok(id));
        }
        assert_eq!(second_card_feature("master"), Ok("master"));
        let long = "a".repeat(41);
        for bad in ["", "Vision", "vision; rm", "../x", long.as_str()] {
            assert!(second_card_feature(bad).is_err(), "{bad:?} was accepted");
        }
    }

    #[test]
    fn third_card_status_rides_along_and_assign_takes_one_of_the_five_features() {
        // 2026-09-28: status()'s "third" key is purely additive, so the
        // whole-file passthrough test above already covers it. What is new
        // here: the `assign` value sent for feature "third" is checked the
        // same shape-only way `second_card_feature` already checks
        // `feature` - the backend refuses anything else with its own
        // sentence; this only keeps anything else from being sent at all.
        let doc = cases();
        for f in doc["cases"]["capable_off"]["features"].as_array().unwrap() {
            let id = f["id"].as_str().unwrap();
            assert_eq!(second_card_third_feature(id), Ok(id));
        }
        // Unlike second_card_feature, "master"/"combined" name no third-card
        // lane - the Rust side does not know that (the backend refuses them
        // with its own sentence), but the shape check alone still passes
        // them, same as any other lower-case word.
        assert_eq!(second_card_third_feature("master"), Ok("master"));
        for bad in ["", "Vision", "vision; rm", "../x", "a".repeat(41).as_str()] {
            assert!(
                second_card_third_feature(bad).is_err(),
                "{bad:?} was accepted"
            );
        }
    }
}

#[cfg(test)]
mod note_target_tests {
    use super::{note_target, note_targets_answer};

    /// The backend's real answers, written by `backend/test_obsidian_notes.py
    /// --write` from `jarvis_note_capture` itself.
    const FIXTURE: &str =
        include_str!("../../../jarvis-client/app/src/test/resources/contract/note-targets.json");

    fn case(name: &str) -> (u16, String) {
        let all: serde_json::Value = serde_json::from_str(FIXTURE).expect("fixture parses");
        let c = &all[name];
        (
            c["status"].as_u64().expect("status") as u16,
            c["body"].to_string(),
        )
    }

    #[test]
    fn the_real_answers_are_read() {
        let (status, body) = case("all");
        let v = note_targets_answer(status, &body).expect("a list");
        assert_eq!(
            v["targets"],
            serde_json::json!(["logseq", "joplin", "obsidian"])
        );
        let (status, body) = case("none");
        assert_eq!(
            note_targets_answer(status, &body).expect("a list")["targets"],
            serde_json::json!([])
        );
    }

    /// An older backend is said to be older - not read as "nothing set up".
    #[test]
    fn an_older_backend_says_so() {
        let (status, body) = case("older_backend");
        let err = note_targets_answer(status, &body).expect_err("not a list");
        assert!(err.contains("apply-patches"), "{err}");
    }

    #[test]
    fn targets_map_and_an_unknown_one_is_refused() {
        assert_eq!(note_target("OBS"), Ok("obsidian"));
        assert_eq!(note_target("vault"), Ok("obsidian"));
        assert_eq!(note_target("jop"), Ok("joplin"));
        assert_eq!(note_target(" log "), Ok("logseq"));
        assert!(note_target("evernote").is_err());
    }
}

// ---------------------------------------------------------------------------
// The wiki builder - backend/wiki.patch and backend/jarvis_wiki.py
// ---------------------------------------------------------------------------

/// The folder, inside the owner's Obsidian vault, that the wiki builder
/// writes to. The only folder [`wiki_open_folder`] will ever open.
const WIKI_FOLDER_NAME: &str = "Jarvis Wiki";

/// What the wiki builder can do now: `GET /api/wiki`. Whether it can run
/// (it needs the second graphics card's "wiki" lane) and why not, the
/// documents in `Jarvis Wiki/Sources` with their state, the last few log
/// lines, and how many pages there are. Never a page's text.
#[tauri::command]
pub async fn wiki_status(app: AppHandle) -> Result<serde_json::Value, String> {
    let (status, body) = wiki_get(&app, "/api/wiki").await?;
    wiki_answer(status, &body, "/api/wiki")
}

/// "Add to wiki" for one document in `Jarvis Wiki/Sources`:
/// `POST /api/wiki/ingest`. The backend's model reads it and then raises ONE
/// approval card (`wiki_update`); nothing is written before that card is
/// answered. The answer is the job (`state: "reading"`), or an explained
/// refusal (`state: "refused"` with `error`).
///
/// Held while the event stream is stale - rule 4 - for the reason
/// [`decide_approval`] gives: the card it raises should be answered by
/// someone looking at a live queue, and any window holding the capability
/// reaches this command directly, whatever its button shows.
#[tauri::command]
pub async fn wiki_ingest(app: AppHandle, source: String) -> Result<serde_json::Value, String> {
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err(
            "the event stream is stale, so nothing can be added to the wiki \
                    until it reconnects"
                .to_string(),
        );
    }
    let source = source.trim();
    if source.is_empty() {
        return Err("say which document to add to the wiki".to_string());
    }
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .post(format!("{}/api/wiki/ingest", jarvis_base(&app)))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "source": source }))
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {}", jarvis_base(&app))
            } else {
                format!("unable to reach `/api/wiki/ingest`: {e}")
            }
        })?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    wiki_answer(status, &body, "/api/wiki/ingest")
}

/// How one "Add to wiki" is going: `GET /api/wiki/ingest?id=`. `state` is
/// `reading`, `waiting` (the card is up), `writing`, `done`, `refused` or
/// `failed`, with the backend's own sentence in `message`.
#[tauri::command]
pub async fn wiki_ingest_status(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    let id = id.trim();
    if id.is_empty() {
        return Err("that wiki job has no id to look up".to_string());
    }
    let path = format!("/api/wiki/ingest?id={}", encode_path_segment(id));
    let (status, body) = wiki_get(&app, &path).await?;
    wiki_answer(status, &body, "/api/wiki/ingest")
}

/// Opens `Jarvis Wiki` in Explorer. The folder comes from the backend's own
/// answer, read here in Rust - never from the page - and is opened only when
/// the backend is on this PC (a loopback address), the path is absolute,
/// names a folder called exactly "Jarvis Wiki", and that folder is here.
/// A folder, never a file: the same reasoning as [`open_log_folder`].
#[tauri::command]
pub async fn wiki_open_folder(app: AppHandle) -> Result<(), String> {
    require_base_allowed(&app)?;
    if !base_is_loopback(&jarvis_base(&app)) {
        return Err(
            "the wiki folder is on the PC Atlas runs on, not this one - open it there".to_string(),
        );
    }
    let (status, body) = wiki_get(&app, "/api/wiki").await?;
    let answer = wiki_answer(status, &body, "/api/wiki")?;
    let dir = wiki_folder_to_open(&answer)?;

    #[cfg(target_os = "windows")]
    let program = "explorer.exe";
    #[cfg(target_os = "macos")]
    let program = "open";
    #[cfg(all(unix, not(target_os = "macos")))]
    let program = "xdg-open";

    std::process::Command::new(program)
        .arg(dir.as_os_str())
        .spawn()
        .map(|_| ())
        .map_err(|e| format!("could not open {}: {e}", dir.display()))
}

async fn wiki_get(app: &AppHandle, path: &str) -> Result<(u16, String), String> {
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .get(format!("{}{path}", jarvis_base(app)))
        .headers(jarvis_headers(app)?)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {}", jarvis_base(app))
            } else {
                format!("unable to reach the wiki builder: {e}")
            }
        })?;
    let status = response.status().as_u16();
    Ok((status, response.text().await.unwrap_or_default()))
}

/// Reads one of the wiki routes' answers. A JSON object on success is the
/// answer; a refusal the backend explained (`"state": "refused"`, with its
/// sentence in `error`) is an answer too, for the page to show as it is.
/// Everything else becomes a sentence.
pub(crate) fn wiki_answer(
    status: u16,
    body: &str,
    path: &str,
) -> Result<serde_json::Value, String> {
    let parsed = serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object());
    if let Some(v) = parsed.as_ref() {
        if (200..300).contains(&status) || v.get("state").is_some() {
            return Ok(v.clone());
        }
    }
    if status == 404 && path == "/api/wiki/ingest" && parsed.is_some() {
        return Err(
            "Atlas no longer knows this job - it may have restarted. Nothing \
                    is written without an approval card; look in the wiki folder to see."
                .to_string(),
        );
    }
    if status == 404 {
        return Err(
            "this PC's Atlas has no wiki builder yet - copy the new backend \
                    files in (run apply-patches.ps1)"
                .to_string(),
        );
    }
    if (200..300).contains(&status) {
        return Err("the server's answer about the wiki could not be read".to_string());
    }
    Err(server_sentence(status, path, body))
}

/// The folder [`wiki_open_folder`] may open, from `GET /api/wiki`'s answer.
pub(crate) fn wiki_folder_to_open(
    answer: &serde_json::Value,
) -> Result<std::path::PathBuf, String> {
    let folder = answer
        .get("folder")
        .and_then(|f| f.as_str())
        .filter(|f| !f.trim().is_empty())
        .ok_or_else(|| {
            "the wiki folder is not set up yet - make a \"Jarvis Wiki\" folder in your vault"
                .to_string()
        })?;
    let dir = std::path::PathBuf::from(folder);
    if !dir.is_absolute() || dir.file_name() != Some(std::ffi::OsStr::new(WIKI_FOLDER_NAME)) {
        return Err(format!(
            "the backend named {folder}, which is not a \"{WIKI_FOLDER_NAME}\" folder, so it \
             is not opened"
        ));
    }
    if !dir.is_dir() {
        return Err(format!("{} is not a folder on this PC", dir.display()));
    }
    Ok(dir)
}

/// Is the Atlas address this PC (127.x, ::1 or localhost)?
pub(crate) fn base_is_loopback(base: &str) -> bool {
    let Ok(url) = reqwest::Url::parse(base) else {
        return false;
    };
    match url.host_str() {
        Some(h) if h.eq_ignore_ascii_case("localhost") => true,
        Some(h) => h
            .trim_start_matches('[')
            .trim_end_matches(']')
            .parse::<std::net::IpAddr>()
            .map(|ip| ip.is_loopback())
            .unwrap_or(false),
        None => false,
    }
}

#[cfg(test)]
mod wiki_tests {
    use super::{base_is_loopback, wiki_answer, wiki_folder_to_open};

    /// The backend's real answers, written by `tools/gen_wiki_cases.py` from
    /// `jarvis_wiki` itself; `backend/test_wiki.py` fails when it is stale.
    const FIXTURE: &str = include_str!("../../tests/fixtures/wiki-cases.json");

    fn case(name: &str) -> (u16, String, String) {
        let all: serde_json::Value = serde_json::from_str(FIXTURE).expect("fixture parses");
        let c = &all["cases"][name];
        (
            c["status"].as_u64().expect("status") as u16,
            c["body"].to_string(),
            name.to_string(),
        )
    }

    #[test]
    fn the_real_answers_are_read() {
        let (status, body, _) = case("status_ready");
        let v = wiki_answer(status, &body, "/api/wiki").expect("an answer");
        assert_eq!(v["available"], serde_json::json!(true));
        assert!(v["sources"].as_array().is_some_and(|s| s.len() == 5));
        let (status, body, _) = case("ingest_started");
        assert_eq!(status, 202);
        let v = wiki_answer(status, &body, "/api/wiki/ingest").expect("a job");
        assert_eq!(v["state"], serde_json::json!("reading"));
    }

    /// A refusal the backend explained reaches the page as it is.
    #[test]
    fn an_explained_refusal_is_an_answer() {
        for name in [
            "ingest_in_wiki",
            "ingest_busy",
            "ingest_off",
            "ingest_too_big",
        ] {
            let (status, body, _) = case(name);
            let v = wiki_answer(status, &body, "/api/wiki/ingest").expect(name);
            assert_eq!(v["state"], serde_json::json!("refused"), "{name}");
            assert!(v["error"].as_str().is_some_and(|e| !e.is_empty()), "{name}");
        }
    }

    #[test]
    fn an_older_backend_and_a_lost_job_say_so() {
        let err = wiki_answer(404, "", "/api/wiki").expect_err("no route");
        assert!(err.contains("apply-patches"), "{err}");
        let (status, body, _) = case("job_unknown");
        let err = wiki_answer(status, &body, "/api/wiki/ingest").expect_err("lost");
        assert!(err.contains("no longer knows"), "{err}");
    }

    #[test]
    fn only_a_real_jarvis_wiki_folder_is_opened() {
        let dir = std::env::temp_dir().join(format!("jarvis-wiki-open-{}", std::process::id()));
        let wiki = dir.join("Jarvis Wiki");
        std::fs::create_dir_all(&wiki).expect("temp folder");
        let ok = wiki_folder_to_open(&serde_json::json!({ "folder": wiki.to_string_lossy() }));
        assert_eq!(ok.as_deref(), Ok(wiki.as_path()));
        let other = wiki_folder_to_open(&serde_json::json!({ "folder": dir.to_string_lossy() }));
        assert!(other.is_err());
        assert!(wiki_folder_to_open(&serde_json::json!({ "folder": "Jarvis Wiki" })).is_err());
        assert!(wiki_folder_to_open(&serde_json::json!({ "folder": null })).is_err());
        // The fixture's folder is a made-up path, not a folder on this PC.
        let (_, body, _) = case("status_ready");
        let v: serde_json::Value = serde_json::from_str(&body).expect("json");
        assert!(wiki_folder_to_open(&v).is_err());
        let _ = std::fs::remove_dir_all(&dir);
    }

    #[test]
    fn the_folder_opens_only_for_a_backend_on_this_pc() {
        assert!(base_is_loopback("http://127.0.0.1:4719"));
        assert!(base_is_loopback("http://localhost:4719"));
        assert!(base_is_loopback("http://[::1]:4719"));
        assert!(!base_is_loopback("http://100.64.1.2:4719"));
        assert!(!base_is_loopback("http://desktop.tailnet.ts.net:4719"));
        assert!(!base_is_loopback("not a url"));
    }
}

// ---------------------------------------------------------------------------
// The notes editor - the whole Obsidian vault, both apps
//
// The contract is .dsh-scratch/NOTES-EDITOR-2026-10-31/CONTRACT.md: list,
// read and SAVE any .md/.txt note in the owner's vault. Every save raises the
// ordinary gate card (`edit_vault_note`, tier `ask` on this PC); this program
// never approves anything, and the note is not written until the owner's card
// is answered. The backend lane adds the routes; these are the four commands
// the desktop's plate uses, built like the wiki builder's and the note
// capture's above.
// ---------------------------------------------------------------------------

/// How long one notes request may take. A 2 MiB note over loopback is quick;
/// this bounds a PC that has stopped answering, not the normal pace.
const NOTES_TIMEOUT: Duration = Duration::from_secs(20);

/// What a backend without the notes-editor routes is told to do about it.
pub(crate) const NOTES_NOT_INSTALLED: &str =
    "this PC's Atlas has no notes editor yet - copy the new backend \
     files in (run apply-patches.ps1)";

/// Every `.md` or `.txt` note in the Obsidian vault, newest first:
/// `GET /api/notes/list`, with the optional `?q=` search the PC matches
/// against the title and path (case-insensitive, bounded there). The answer
/// never carries note text - only `path`, `title`, `size` and `mtime`.
#[tauri::command]
pub async fn notes_list(app: AppHandle, q: Option<String>) -> Result<serde_json::Value, String> {
    let query = q.map(|q| q.trim().to_string()).filter(|q| !q.is_empty());
    let mut request = jarvis_client(Some(NOTES_TIMEOUT))?
        .get(format!("{}/api/notes/list", jarvis_base(&app)))
        .headers(jarvis_headers(&app)?);
    if let Some(query) = query.as_deref() {
        request = request.query(&[("q", query)]);
    }
    let response = request.send().await.map_err(|e| {
        if e.is_connect() {
            format!("could not reach the Atlas server at {}", jarvis_base(&app))
        } else {
            format!("unable to reach `/api/notes/list`: {e}")
        }
    })?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    notes_answer(status, &body, "/api/notes/list")
}

/// One note's words: `GET /api/notes/read?path=`. The answer carries the text,
/// its SHA-256 and its size; the SHA-256 is what the save is checked against.
#[tauri::command]
pub async fn notes_read(app: AppHandle, path: String) -> Result<serde_json::Value, String> {
    let path = path.trim();
    if path.is_empty() {
        return Err("say which note to open".to_string());
    }
    let response = jarvis_client(Some(NOTES_TIMEOUT))?
        .get(format!("{}/api/notes/read", jarvis_base(&app)))
        .query(&[("path", path)])
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {}", jarvis_base(&app))
            } else {
                format!("unable to reach `/api/notes/read`: {e}")
            }
        })?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    notes_answer(status, &body, "/api/notes/read")
}

/// Saves one note: `POST /api/notes/save`. The card it raises is the ordi-
/// nary gate card for the action `edit_vault_note`; the default answer is
/// `202` with a job id and `state: "waiting"`, and nothing is written before
/// the owner answers. A `409` means the expected hash no longer matches: the
/// answer names the current hash and nothing is overwritten.
///
/// Held while the event stream is stale (rule 4), like the wiki builder's
/// add: the card it raises should be answered by someone looking at a live
/// queue. The page greys Save for the same reason, but any window holding the
/// capability reaches this command directly, whatever its button shows.
#[tauri::command]
pub async fn notes_save(
    app: AppHandle,
    path: String,
    text: String,
    expected_sha256: String,
) -> Result<serde_json::Value, String> {
    let path = path.trim();
    if path.is_empty() {
        return Err("say which note to save".to_string());
    }
    let expected_sha256 = expected_sha256.trim();
    if expected_sha256.is_empty() {
        return Err(
            "open the note before saving it, so the PC can check it has not changed".to_string(),
        );
    }
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err(
            "the event stream is stale, so a save cannot be asked for until it reconnects"
                .to_string(),
        );
    }
    let payload = serde_json::json!({
        "path": path,
        "text": text,
        "expected_sha256": expected_sha256,
    });
    let response = jarvis_client(Some(NOTES_TIMEOUT))?
        .post(format!("{}/api/notes/save", jarvis_base(&app)))
        .headers(jarvis_headers(&app)?)
        .json(&payload)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {}", jarvis_base(&app))
            } else {
                format!("the save could not be sent: {e}")
            }
        })?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    notes_answer(status, &body, "/api/notes/save")
}

/// How one save is going: `GET /api/notes/save?id=`. `state` is `waiting`
/// (the card is up), `saved`, `denied` or `failed`, with the backend's own
/// sentence in `message`; `sha256` is the new hash once it is saved.
#[tauri::command]
pub async fn notes_save_status(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    let id = id.trim();
    if id.is_empty() {
        return Err("that save has no id to look up".to_string());
    }
    let query = format!("/api/notes/save?id={}", encode_path_segment(id));
    let response = jarvis_client(Some(NOTES_TIMEOUT))?
        .get(format!("{}{query}", jarvis_base(&app)))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {}", jarvis_base(&app))
            } else {
                format!("unable to reach `/api/notes/save`: {e}")
            }
        })?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    notes_answer(status, &body, "/api/notes/save")
}

/// Renames ONE note: `POST /api/notes/rename`, body `{"path","title"}`.
/// The PC raises its ONE ordinary `edit_vault_note` card and answers `202`
/// with a job id; the default answer is `waiting`, and nothing is renamed and
/// no link is changed until the owner answers that card. Held on a stale link
/// like Save (rule 4).
#[tauri::command]
pub async fn notes_rename(
    app: AppHandle,
    path: String,
    title: String,
) -> Result<serde_json::Value, String> {
    let path = path.trim();
    let title = title.trim();
    if path.is_empty() {
        return Err("say which note to rename".to_string());
    }
    if title.is_empty() {
        return Err("say the note's new name".to_string());
    }
    notes_change(
        app,
        "/api/notes/rename",
        serde_json::json!({
            "path": path,
            "title": title,
        }),
        "rename",
    )
    .await
}

/// Moves ONE note: `POST /api/notes/move`, body `{"path","folder",
/// "create_folder"}`. `create_folder` must be exactly true to make a missing
/// folder; the folder is never created as a side effect. Same one card and
/// `waiting` answer as a rename.
#[tauri::command]
pub async fn notes_move(
    app: AppHandle,
    path: String,
    folder: String,
    create_folder: bool,
) -> Result<serde_json::Value, String> {
    let path = path.trim();
    let folder = folder.trim();
    if path.is_empty() {
        return Err("say which note to move".to_string());
    }
    notes_change(
        app,
        "/api/notes/move",
        serde_json::json!({
            "path": path,
            "folder": folder,
            "create_folder": create_folder,
        }),
        "move",
    )
    .await
}

/// How a rename or move is going: `GET /api/notes/change?id=`. `state` is
/// `waiting` (the card is up), `saved`, `denied` or `failed`, with the PC's
/// own sentence in `message`; `target` is the new path once it is saved and
/// `receipt` is the ONE undo entry.
#[tauri::command]
pub async fn notes_change_status(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    let id = id.trim();
    if id.is_empty() {
        return Err("that change has no id to look up".to_string());
    }
    let query = format!("/api/notes/change?id={}", encode_path_segment(id));
    let response = jarvis_client(Some(NOTES_TIMEOUT))?
        .get(format!("{}{query}", jarvis_base(&app)))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {}", jarvis_base(&app))
            } else {
                format!("unable to reach `/api/notes/change`: {e}")
            }
        })?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    notes_answer(status, &body, "/api/notes/change")
}

/// POSTs one rename/move to the PC's own route. Kept in one place so both
/// commands have exactly the same stale-link rule, JSON body and answer
/// reading; no approval is possible from here.
async fn notes_change(
    app: AppHandle,
    route: &str,
    payload: serde_json::Value,
    verb: &str,
) -> Result<serde_json::Value, String> {
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err(format!(
            "the event stream is stale, so a {verb} cannot be asked for until it reconnects"
        ));
    }
    let response = jarvis_client(Some(NOTES_TIMEOUT))?
        .post(format!("{}{route}", jarvis_base(&app)))
        .headers(jarvis_headers(&app)?)
        .json(&payload)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {}", jarvis_base(&app))
            } else {
                format!("the {verb} could not be sent: {e}")
            }
        })?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    notes_answer(status, &body, route)
}

/// Reads one of the notes routes' answers.
///
/// * `200`/`202` with a JSON object is the answer: the list, the note, or the
///   save job.
/// * `409` with a JSON object is the **conflict** answer - the page shows its
///   own sentence and the current hash; it is not a transport failure.
/// * anything else becomes the backend's own `error`/`message` sentence (first
///   letter raised, words unchanged, [`server_sentence`]'s rule), or a plain
///   line with the status code.
pub(crate) fn notes_answer(
    status: u16,
    body: &str,
    route: &str,
) -> Result<serde_json::Value, String> {
    let parsed = serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object());
    if let Some(v) = parsed.as_ref() {
        if status == 409 || (200..300).contains(&status) {
            return Ok(v.clone());
        }
    }
    if let Some(said) = body_sentence(body) {
        return Err(said);
    }
    if status == 404 {
        return Err(NOTES_NOT_INSTALLED.to_string());
    }
    if (200..300).contains(&status) {
        return Err("the server's answer about the notes could not be read".to_string());
    }
    Err(server_sentence(status, route, body))
}

/// The backend's own sentence in a failed notes answer: `error` (a string or
/// Ollama's `{"message": ...}` shape) first, then `message`. The first letter
/// is raised and the words are left alone, exactly like [`server_sentence`].
fn body_sentence(body: &str) -> Option<String> {
    let value: serde_json::Value = serde_json::from_str(body).ok()?;
    let said = ["error", "message"].iter().find_map(|key| {
        let field = value.get(*key)?;
        field
            .as_str()
            .or_else(|| field.get("message").and_then(|m| m.as_str()))
    })?;
    let said = said.trim();
    if said.is_empty() {
        return None;
    }
    let mut out = said.to_string();
    if let Some(first) = out.get(0..1) {
        let upper = first.to_uppercase();
        out.replace_range(0..1, &upper);
    }
    Some(out)
}

#[cfg(test)]
mod notes_tests {
    use super::notes_answer;

    /// The notes editor's answers, written from CONTRACT.md: the backend lane
    /// builds the routes against the same file, and CI is the authority on the
    /// real bytes once that lane lands. Kept here so the reading rules are
    /// pinned without a server.
    const FIXTURE: &str = include_str!("../../tests/fixtures/notes-edit-cases.json");

    fn case(name: &str) -> (u16, String) {
        let all: serde_json::Value = serde_json::from_str(FIXTURE).expect("fixture parses");
        let c = &all["cases"][name];
        (
            c["status"].as_u64().expect("status") as u16,
            c["body"].to_string(),
        )
    }

    #[test]
    fn the_real_answers_are_read_as_answers() {
        let (status, body) = case("list_ok");
        let v = notes_answer(status, &body, "/api/notes/list").expect("a list");
        assert_eq!(v["ok"], serde_json::json!(true));
        assert_eq!(v["notes"].as_array().map(|a| a.len()), Some(2));
        assert_eq!(v["notes"][0]["path"], serde_json::json!("Inbox/idea.md"));

        let (status, body) = case("read_ok");
        let v = notes_answer(status, &body, "/api/notes/read").expect("a note");
        assert!(v["text"].as_str().is_some_and(|t| t.contains("idea")));
        assert!(v["sha256"].as_str().is_some_and(|h| h.len() == 64));

        let (status, body) = case("save_waiting");
        assert_eq!(status, 202);
        let v = notes_answer(status, &body, "/api/notes/save").expect("a job");
        assert_eq!(v["state"], serde_json::json!("waiting"));

        let (status, body) = case("status_saved");
        let v = notes_answer(status, &body, "/api/notes/save").expect("a saved job");
        assert_eq!(v["state"], serde_json::json!("saved"));
        assert!(v["sha256"].as_str().is_some_and(|h| !h.is_empty()));
    }

    /// A conflict is an ANSWER the page draws (state + current hash), not a
    /// transport error: turning it into `Err` would lose the current hash.
    #[test]
    fn a_conflict_is_an_answer_the_page_shows() {
        let (status, body) = case("save_conflict");
        assert_eq!(status, 409);
        let v = notes_answer(status, &body, "/api/notes/save").expect("a conflict answer");
        assert_eq!(v["state"], serde_json::json!("conflict"));
        assert!(v["current_sha256"].as_str().is_some_and(|h| !h.is_empty()));
    }

    /// Refusals carry the backend's own sentence, first letter raised.
    #[test]
    fn refusals_carry_the_backends_sentence() {
        for name in [
            "read_outside",
            "read_missing",
            "read_too_big",
            "save_no_vault",
        ] {
            let (status, body) = case(name);
            let err = notes_answer(status, &body, "/api/notes/read").expect_err(name);
            assert!(!err.trim().is_empty(), "{name}");
            assert!(
                err.chars().next().is_some_and(char::is_uppercase),
                "{name}: {err}"
            );
        }
        let (status, body) = case("save_busy");
        let err = notes_answer(status, &body, "/api/notes/save").expect_err("busy");
        assert!(err.contains("waiting"), "{err}");
        let (status, body) = case("read_too_big");
        let err = notes_answer(status, &body, "/api/notes/read").expect_err("too big");
        assert!(err.contains("2 MiB"), "{err}");
    }

    #[test]
    fn an_older_backend_and_a_lost_job_say_so() {
        let err = notes_answer(404, "", "/api/notes/list").expect_err("no route");
        assert!(err.contains("apply-patches"), "{err}");
        let (status, body) = case("status_unknown");
        let err = notes_answer(status, &body, "/api/notes/save").expect_err("lost");
        // The backend's own sentence, first letter raised like every refusal.
        assert!(err.to_lowercase().contains("no save job"), "{err}");
    }

    /// A non-JSON failure is a plain line naming the code and the path, exactly
    /// like [`super::server_sentence`] (which does quote the body it was given).
    #[test]
    fn a_failure_that_is_not_json_becomes_a_plain_line() {
        let err = notes_answer(500, "<html>oops</html>", "/api/notes/list").expect_err("500");
        assert!(err.contains("500"), "{err}");
        assert!(err.contains("/api/notes/list"), "{err}");
    }
}

// ---------------------------------------------------------------------------
// The big model, slow - backend/big-model.patch, backend/jarvis_big_model.py,
// docs/BIG-MODEL.md, JARVIS-API.md section 14
// ---------------------------------------------------------------------------

/// What was found and the three switches: `GET` and `POST`.
pub(crate) const BIG_MODEL_PATH: &str = "/api/big-model";
/// The deep questions and their answers, newest first.
pub(crate) const DEEP_PATH: &str = "/api/deep";
/// Queue one deep question.
pub(crate) const DEEP_ASK_PATH: &str = "/api/deep/ask";

/// The longest question the backend takes, in characters (Unicode code
/// points, as Python's `len` counts them): `jarvis_big_model.MAX_QUESTION_CHARS`,
/// which `GET /api/deep` reports as `limits.question_chars`. A test holds the
/// two together against the real fixture.
pub(crate) const DEEP_QUESTION_CHARS: usize = 4000;

/// The only switch names `POST /api/big-model` knows, in its own words:
/// the main switch, then one per background job.
pub(crate) const BIG_MODEL_SWITCHES: [&str; 3] = ["master", "wiki", "deep_questions"];

/// What a backend without `jarvis_big_model.py` (or without the patch at all)
/// is told to do about it. The page shows this sentence; it never sees a
/// status code or a body.
pub(crate) const BIG_MODEL_UPDATE: &str = "This PC's Atlas does not have the big model part yet. \
     Update the backend by running apply-patches.ps1, then open this again.";

/// [`get_big_model`]'s reading of the server's answer, on its own so it can
/// be tested against `tests/fixtures/big-model-cases.json` (the real
/// `status()` output).
///
/// * 200 with `detected` and `switches` - `status()` itself, passed on as is.
/// * 404, or 503 `{"available": false}` - `{"available": false, "why":
///   "<update the backend>"}`, so the page says what to do rather than error.
/// * anything else - the backend's own sentence, or a plain line.
///
/// The "module missing", refusal and unreachable readings are the second
/// card's ([`second_card_missing`], [`second_card_refusal`],
/// [`second_card_unreachable`]): the same backend shapes, the same words.
pub(crate) fn big_model_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| {
                v.get("detected").is_some_and(|d| d.is_object())
                    && v.get("switches").is_some_and(|s| s.is_array())
            })
            .ok_or_else(|| {
                "Atlas answered, but not in a way this app can read. \
                 Update the backend by running apply-patches.ps1."
                    .to_string()
            });
    }
    if second_card_missing(status, body) {
        return Ok(serde_json::json!({ "available": false, "why": BIG_MODEL_UPDATE }));
    }
    Err(second_card_refusal(status, body))
}

/// [`set_big_model`]'s reading of the server's answer. 200 is the backend's
/// `{"ok", "enabled", "pending", "message"}` as is: `pending: true` means an
/// approval card is up and NOTHING is on yet. Every refusal (409 a card
/// already waits, 400 the main switch is off, 503 not possible here) is the
/// backend's own sentence.
pub(crate) fn big_model_change_answer(
    status: u16,
    body: &str,
) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.is_object())
            .ok_or_else(|| "Atlas answered, but not in a way this app can read.".to_string());
    }
    if second_card_missing(status, body) {
        return Err(BIG_MODEL_UPDATE.to_string());
    }
    Err(second_card_refusal(status, body))
}

/// One of [`BIG_MODEL_SWITCHES`], exactly, or a refusal. Nothing else is
/// ever sent.
pub(crate) fn big_model_switch(name: &str) -> Result<&'static str, String> {
    BIG_MODEL_SWITCHES
        .iter()
        .find(|s| **s == name)
        .copied()
        .ok_or_else(|| "That is not one of the big model's switches.".to_string())
}

/// [`get_deep`]'s reading of the server's answer: `deep_status()` (an object
/// with `available` and a `jobs` list) passed on as is; an older backend is
/// `{"available": false, "why": "<update the backend>"}`, with no `jobs`.
pub(crate) fn deep_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| {
                v.get("available").is_some_and(|a| a.is_boolean())
                    && v.get("jobs").is_some_and(|j| j.is_array())
            })
            .ok_or_else(|| {
                "Atlas answered, but not in a way this app can read. \
                 Update the backend by running apply-patches.ps1."
                    .to_string()
            });
    }
    if second_card_missing(status, body) {
        return Ok(serde_json::json!({ "available": false, "why": BIG_MODEL_UPDATE }));
    }
    Err(second_card_refusal(status, body))
}

/// [`ask_deep`]'s reading of the server's answer. The 202 job, and every
/// refusal the backend explained (`{"ok": false, "state": "refused",
/// "error"}` - empty, too long, three already waiting, not available), are
/// answers for the page to show as they are, like the wiki's. An older
/// backend is the update sentence; anything else a plain line.
pub(crate) fn deep_ask_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    let parsed = serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object());
    if let Some(v) = parsed.as_ref() {
        let refused = v.get("state").and_then(|s| s.as_str()) == Some("refused");
        if (200..300).contains(&status) || refused {
            return Ok(v.clone());
        }
    }
    if second_card_missing(status, body) {
        return Err(BIG_MODEL_UPDATE.to_string());
    }
    if (200..300).contains(&status) {
        return Err("Atlas answered, but not in a way this app can read.".to_string());
    }
    Err(second_card_refusal(status, body))
}

/// The question as the backend will count it: trimmed, Windows line ends
/// made plain (`ask` does both), then at most [`DEEP_QUESTION_CHARS`]
/// characters. Refused here, with a sentence, rather than sent to be refused.
pub(crate) fn deep_question(text: &str) -> Result<String, String> {
    let q = text.trim().replace("\r\n", "\n");
    if q.is_empty() {
        return Err("Type a question first.".to_string());
    }
    let n = q.chars().count();
    if n > DEEP_QUESTION_CHARS {
        return Err(format!(
            "The question is {} characters long; at most {} can be asked. Shorten it and \
             ask again.",
            thousands(n),
            thousands(DEEP_QUESTION_CHARS)
        ));
    }
    Ok(q)
}

/// `4000` as `4,000`, the way the backend writes its own limit.
fn thousands(n: usize) -> String {
    let digits = n.to_string();
    let mut out = String::new();
    for (i, c) in digits.chars().enumerate() {
        if i > 0 && (digits.len() - i).is_multiple_of(3) {
            out.push(',');
        }
        out.push(c);
    }
    out
}

/// What the big model could do on this PC, and which of its switches are on:
/// `GET /api/big-model` (`jarvis_big_model.status()`). Starts nothing.
///
/// Settings window only (permissions/surfaces.toml, `settings-surface`). The
/// answer names folders, drives, memory and disk; it never carries the key
/// colibri is started with (only where it is kept) and never a token. The
/// token goes out in `X-Jarvis-Token` through [`jarvis_headers`], with
/// `X-Jarvis-Client: hud`, the same as every other call to Atlas, and is
/// never logged or put in an error.
#[tauri::command]
pub async fn get_big_model(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .get(format!("{base}{BIG_MODEL_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| second_card_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    big_model_answer(status, &body)
}

/// One big-model switch on or off: `POST /api/big-model` with
/// `{"switch", "enabled"}`, built here from the two typed arguments.
///
/// This approves nothing. ON only raises one approval card on the PC and the
/// phone (action `big_model_enable`, tier `ask`), and the answer says
/// `pending: true` until the owner decides it there. ON is held while the
/// event stream is stale - rule 4, the same one-direction hold as
/// [`resume_task`] and waking from a power mode: that card should be
/// answered by someone looking at a live queue. OFF always goes through,
/// because it only stops things. Settings window only, like
/// [`get_big_model`].
#[tauri::command]
pub async fn set_big_model(
    app: AppHandle,
    switch: String,
    enabled: bool,
) -> Result<serde_json::Value, String> {
    let switch = big_model_switch(&switch)?;
    if enabled && app.state::<crate::stream::StreamState>().link().stale {
        return Err(
            "The connection to Atlas is catching up, so nothing can be turned on until \
             it does. Turning things off still works."
                .to_string(),
        );
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(CAPTURE_TIMEOUT))?
        .post(format!("{base}{BIG_MODEL_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "switch": switch, "enabled": enabled }))
        .send()
        .await
        .map_err(|e| second_card_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    big_model_change_answer(status, &body)
}

/// The deep questions and their answers, newest first: `GET /api/deep`
/// (`jarvis_big_model.deep_status()`). Reads only; starts nothing.
///
/// The Brain window only (`brain-deep`). The answers are the owner's own
/// questions and answers, kept on the PC; the page renders them as text.
#[tauri::command]
pub async fn get_deep(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(APPROVAL_TIMEOUT))?
        .get(format!("{base}{DEEP_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| second_card_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    let answer = deep_answer(status, &body)?;
    // The questions and answers are the owner's own words, like the memory
    // lists and chat history: hidden with them (bug audit 2026-09-26,
    // Gemini finding checked; the phone does the same).
    Ok(if crate::lock::private_hidden(&app) {
        redact_deep(answer)
    } else {
        answer
    })
}

/// A deep-questions list with every question and answer taken out, for
/// while "Hide memory lists and chat history" hides them. States, times and
/// speeds stay (they say nothing about the owner), and so does `why` - the
/// backend's own sentence for a refusal or a failure.
pub(crate) fn redact_deep(mut answer: serde_json::Value) -> serde_json::Value {
    let mut count = 0usize;
    if let Some(obj) = answer.as_object_mut() {
        if let Some(serde_json::Value::Array(jobs)) = obj.get_mut("jobs") {
            for job in jobs.iter_mut() {
                if let Some(o) = job.as_object_mut() {
                    count += 1;
                    o.insert("question".into(), serde_json::json!(""));
                    o.insert("answer".into(), serde_json::json!(""));
                    o.insert("hidden".into(), serde_json::json!(true));
                }
            }
        }
        obj.insert("hidden".into(), serde_json::json!(true));
        obj.insert("hidden_count".into(), serde_json::json!(count));
    }
    answer
}

/// "Ask slowly": `POST /api/deep/ask` with `{"question"}`, built here from
/// the typed text after [`deep_question`] has trimmed and capped it.
///
/// There is no approval card per question (JARVIS-API.md section 14): the
/// switch was approved, and a question acts on nothing - no tools, no memory
/// writes, no web - and nothing leaves the PC. It is still held while the
/// event stream is stale, as that section asks (rule 4). The answer is the
/// queued job (`state: "queued"`) or the backend's explained refusal.
#[tauri::command]
pub async fn ask_deep(app: AppHandle, question: String) -> Result<serde_json::Value, String> {
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err(
            "The connection to Atlas is catching up, so nothing can be asked until it does."
                .to_string(),
        );
    }
    let question = deep_question(&question)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(CAPTURE_TIMEOUT))?
        .post(format!("{base}{DEEP_ASK_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "question": question }))
        .send()
        .await
        .map_err(|e| second_card_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    deep_ask_answer(status, &body)
}

#[cfg(test)]
mod big_model_tests {
    use super::{
        big_model_answer, big_model_change_answer, big_model_switch, deep_answer, deep_ask_answer,
        deep_question, thousands, BIG_MODEL_SWITCHES, BIG_MODEL_UPDATE, DEEP_QUESTION_CHARS,
    };

    /// The backend's real answers, one per case, made by
    /// `tools/gen_big_model_cases.py` from `jarvis_big_model` itself - never
    /// hand-written here.
    const CASES: &str = include_str!("../../tests/fixtures/big-model-cases.json");

    fn cases() -> serde_json::Value {
        serde_json::from_str(CASES).expect("big-model-cases.json is JSON")
    }

    fn named(prefix: &str) -> Vec<(String, serde_json::Value)> {
        cases()["cases"]
            .as_object()
            .expect("cases")
            .iter()
            .filter(|(k, _)| k.starts_with(prefix))
            .map(|(k, v)| (k.clone(), v.clone()))
            .collect()
    }

    #[test]
    fn every_real_status_is_passed_on_unchanged() {
        let all = named("status_");
        assert!(all.len() >= 10, "fewer status cases than the fixture had");
        for (name, status) in all {
            let got = big_model_answer(200, &status.to_string())
                .unwrap_or_else(|e| panic!("{name}: {e}"));
            assert_eq!(got, status, "{name}");
        }
    }

    #[test]
    fn every_real_deep_status_is_passed_on_unchanged() {
        let all = named("deep_");
        assert!(all.len() >= 6, "fewer deep cases than the fixture had");
        for (name, status) in all {
            let got =
                deep_answer(200, &status.to_string()).unwrap_or_else(|e| panic!("{name}: {e}"));
            assert_eq!(got, status, "{name}");
        }
        // status() is not deep_status(), and the other way round.
        let off = cases()["cases"]["status_ready_off"].to_string();
        assert!(deep_answer(200, &off).is_err());
        let deep = cases()["cases"]["deep_done"].to_string();
        assert!(big_model_answer(200, &deep).is_err());
    }

    #[test]
    fn the_question_cap_is_the_backends() {
        for (name, status) in named("deep_") {
            assert_eq!(
                status["limits"]["question_chars"].as_u64(),
                Some(DEEP_QUESTION_CHARS as u64),
                "{name}"
            );
        }
        // The backend's own sentence for one too many names the same number.
        let over = cases()["cases"]["ask_too_long_400"]["body"]["error"]
            .as_str()
            .expect("error")
            .to_string();
        assert!(over.contains(&thousands(DEEP_QUESTION_CHARS)), "{over}");
        assert!(over.contains(&thousands(DEEP_QUESTION_CHARS + 1)), "{over}");
    }

    #[test]
    fn a_question_is_trimmed_and_capped_before_it_is_sent() {
        assert_eq!(
            deep_question("  Why is the sky blue?\r\n").as_deref(),
            Ok("Why is the sky blue?")
        );
        assert_eq!(deep_question("a\r\nb").as_deref(), Ok("a\nb"));
        assert!(deep_question("").is_err());
        assert!(deep_question(" \n\t ").is_err());
        let most = "é".repeat(DEEP_QUESTION_CHARS);
        assert_eq!(deep_question(&most).as_deref(), Ok(most.as_str()));
        let over = format!("{most}x");
        let said = deep_question(&over).unwrap_err();
        assert!(said.contains("4,001") && said.contains("4,000"), "{said}");
        // Counted in characters, as Python's len() counts them, not bytes.
        assert!(most.len() > DEEP_QUESTION_CHARS);
        assert_eq!(thousands(0), "0");
        assert_eq!(thousands(999), "999");
        assert_eq!(thousands(1000), "1,000");
        assert_eq!(thousands(1234567), "1,234,567");
    }

    #[test]
    fn only_the_three_switch_names_are_sent() {
        assert_eq!(BIG_MODEL_SWITCHES, ["master", "wiki", "deep_questions"]);
        for (name, status) in named("status_") {
            for sw in status["switches"].as_array().expect("switches") {
                let id = sw["id"].as_str().expect("id");
                assert_eq!(big_model_switch(id), Ok(id), "{name}");
            }
        }
        assert_eq!(big_model_switch("master"), Ok("master"));
        for bad in [
            "",
            "Master",
            "vision",
            "deep_questions ",
            "master; x",
            "../x",
        ] {
            assert!(big_model_switch(bad).is_err(), "{bad:?} was accepted");
        }
    }

    #[test]
    fn the_switch_answers_are_read() {
        let c = cases();
        let pending = &c["cases"]["post_master_on_pending"];
        let got = big_model_change_answer(
            pending["status"].as_u64().unwrap() as u16,
            &pending["body"].to_string(),
        )
        .unwrap();
        assert_eq!(got["pending"], true);
        assert_eq!(
            got["enabled"], false,
            "ON is not on until the card is approved"
        );
        let off = &c["cases"]["post_master_off"];
        let got = big_model_change_answer(200, &off["body"].to_string()).unwrap();
        assert_eq!(got["pending"], false);
        assert_eq!(got["message"], "The big model is off.");
        let again = &c["cases"]["post_master_on_again_409"];
        let said = big_model_change_answer(409, &again["body"].to_string()).unwrap_err();
        assert_eq!(
            said,
            "A card to turn on the big model is already waiting - approve or deny that one"
        );
    }

    #[test]
    fn an_ask_and_its_refusals_are_answers_the_page_shows() {
        let c = cases();
        let ok = &c["cases"]["ask_accepted"];
        assert_eq!(ok["status"], 202);
        let got = deep_ask_answer(202, &ok["body"].to_string()).unwrap();
        assert_eq!(got["state"], "queued");
        for name in ["ask_empty_400", "ask_refused_off", "ask_too_long_400"] {
            let case = &c["cases"][name];
            let code = case["status"].as_u64().unwrap() as u16;
            let got = deep_ask_answer(code, &case["body"].to_string())
                .unwrap_or_else(|e| panic!("{name}: {e}"));
            assert_eq!(got["state"], "refused", "{name}");
            assert_eq!(got["error"], case["body"]["error"], "{name}");
        }
    }

    #[test]
    fn an_older_backend_is_told_to_update_not_shown_an_error() {
        let missing = r#"{"available": false, "error": "ModuleNotFoundError: No module named 'jarvis_big_model'"}"#;
        for (code, body) in [(404, ""), (404, "<html>Not Found</html>"), (503, missing)] {
            for got in [big_model_answer(code, body), deep_answer(code, body)] {
                let got = got.expect("not an error");
                assert_eq!(got["available"], false, "{code}");
                assert_eq!(got["why"], BIG_MODEL_UPDATE);
                assert!(!got.to_string().contains("ModuleNotFoundError"));
            }
            assert_eq!(
                big_model_change_answer(code, body).unwrap_err(),
                BIG_MODEL_UPDATE
            );
            assert_eq!(deep_ask_answer(code, body).unwrap_err(), BIG_MODEL_UPDATE);
        }
        assert!(BIG_MODEL_UPDATE.contains("apply-patches.ps1"));
        // A real 503 refusal is the backend's sentence, not "update".
        let off = &cases()["cases"]["ask_refused_off"]["body"];
        assert_eq!(
            deep_ask_answer(503, &off.to_string()).unwrap()["error"],
            "The big-model switch is off."
        );
        let no = r#"{"error": "The big model cannot be turned on: Python 3 was not found."}"#;
        let said = big_model_change_answer(503, no).unwrap_err();
        assert!(said.starts_with("The big model cannot be turned on"));
    }

    #[test]
    fn nothing_unreadable_is_passed_on_as_is() {
        for code in [200, 202] {
            assert!(big_model_answer(code, r#"{"ok": true}"#).is_err());
            assert!(deep_answer(code, r#"{"ok": true}"#).is_err());
            assert!(deep_ask_answer(code, "not json").is_err());
            assert!(big_model_change_answer(code, "[1]").is_err());
        }
        let odd = big_model_answer(500, "<html>boom</html>").unwrap_err();
        assert!(!odd.contains("<html>") && odd.contains("500"), "{odd}");
        let odd = deep_ask_answer(500, "<html>boom</html>").unwrap_err();
        assert!(!odd.contains("<html>") && odd.contains("500"), "{odd}");
    }
}

#[cfg(test)]
mod capture_tests {
    use super::{server_sentence, validate_bind_address, validate_external_url};

    /// Stopping one mini agent can never turn into stopping the whole task.
    #[test]
    fn a_stop_names_the_mini_agent_only_when_one_was_pressed() {
        assert_eq!(super::stop_body(Some(2)), serde_json::json!({"agent": 2}));
        assert_eq!(super::stop_body(None), serde_json::json!({}));
    }

    /// The capture routes' refusal wording reaches the person, not raw JSON.
    #[test]
    fn a_task_route_error_is_read_out_of_its_json() {
        assert_eq!(
            server_sentence(
                409,
                "/api/task/stop",
                r#"{"ok":false,"error":"nothing is running or paused"}"#
            ),
            "Nothing is running or paused"
        );
        // CONTROL: no `error` field - the raw body is still shown.
        assert!(server_sentence(500, "/x", "boom").contains("HTTP 500"));
    }

    /// The trick this exists for: the visible text, the apparent host and the
    /// real destination can be three different things.
    #[test]
    fn a_url_with_userinfo_is_refused() {
        assert!(validate_external_url("https://github.com@evil.example/").is_err());
        assert!(validate_external_url("http://user:pass@evil.example").is_err());
        // Backslash folds to `/` in a real URL parser, so a `@`-only check
        // could be stepped around with it.
        assert!(validate_external_url("https://example.com\\@evil.example").is_err());
    }

    /// CONTROL: the ordinary case still opens, or this is just a deny-all.
    #[test]
    fn a_plain_url_still_opens() {
        assert!(validate_external_url("https://github.com/anthropics").is_ok());
        assert!(validate_external_url("http://127.0.0.1:4719/api/status").is_ok());
        // A `@` after the host is a legitimate path character.
        assert!(validate_external_url("https://example.com/users/@someone").is_ok());
    }

    /// Empty clears the setting back to loopback-only — always allowed.
    #[test]
    fn an_empty_bind_address_is_accepted() {
        assert!(validate_bind_address("").is_ok());
    }

    /// The shared table: `jarvis-desktop/tests/bind-address-cases.json`.
    /// The backend's `test_bind_wildcard.py` binds a real socket to every
    /// `every_interface` entry to prove the OS really reads it as 0.0.0.0, so
    /// this list is checked against the operating system, not against itself.
    fn bind_cases(key: &str) -> Vec<String> {
        let table: serde_json::Value =
            serde_json::from_str(include_str!("../../tests/bind-address-cases.json"))
                .expect("bind-address-cases.json is valid JSON");
        table[key]
            .as_array()
            .unwrap_or_else(|| panic!("bind-address-cases.json has no {key} list"))
            .iter()
            .map(|v| v.as_str().expect("every case is a string").to_string())
            .collect()
    }

    /// The one input this exists to stop, in every spelling the OS accepts:
    /// the wildcard would turn a same-tailnet feature into a same-network one.
    #[test]
    fn every_spelling_of_the_wildcard_is_refused_as_the_wildcard() {
        let cases = bind_cases("every_interface");
        assert!(
            cases.iter().any(|c| c == "0"),
            "the table lost the short forms"
        );
        for case in cases {
            let err = validate_bind_address(&case)
                .expect_err(&format!("{case:?} binds every interface and was accepted"));
            assert!(err.contains("every network interface"), "{case:?}: {err}");
        }
    }

    /// Non-canonical numbers, home-network and public addresses, and
    /// anything that is not a bare host.
    #[test]
    fn everything_else_the_table_refuses_is_refused() {
        for case in bind_cases("refused") {
            assert!(
                validate_bind_address(&case).is_err(),
                "{case:?} should have been refused"
            );
        }
    }

    /// CONTROL: the ordinary cases still save, or this is just a deny-all.
    #[test]
    fn the_tables_good_addresses_are_accepted() {
        for case in bind_cases("accepted") {
            let got = validate_bind_address(&case);
            assert!(got.is_ok(), "{case:?} should have been accepted: {got:?}");
        }
    }

    #[test]
    fn a_real_tailscale_address_is_accepted() {
        assert!(validate_bind_address("100.64.12.3").is_ok());
    }

    #[test]
    fn a_path_query_fragment_or_credential_is_refused() {
        assert!(validate_bind_address("100.64.12.3/api").is_err());
        assert!(validate_bind_address("100.64.12.3?x=1").is_err());
        assert!(validate_bind_address("100.64.12.3#frag").is_err());
        assert!(validate_bind_address("user@100.64.12.3").is_err());
    }

    /// The port is the backend's own job via `JARVIS_HUD_PORT`, not this field's.
    #[test]
    fn a_port_is_refused() {
        assert!(validate_bind_address("100.64.12.3:4719").is_err());
    }

    #[test]
    fn whitespace_or_control_characters_are_refused() {
        assert!(validate_bind_address("100.64.12.3 ").is_err());
        assert!(validate_bind_address("100.64.12.3\n").is_err());
    }
}

// ---------------------------------------------------------------------------
// Window control
// ---------------------------------------------------------------------------

/// Hides the spotlight window.
#[tauri::command]
pub fn hide_quickbar(app: AppHandle) -> Result<(), String> {
    windows::hide_quickbar(&app).map_err(|e| e.to_string())
}

/// "Close that" said about Settings, the Brain or the Story desk
/// (screen-control.js): closes the window that asked, never another one. It
/// goes through each window's own close handling, like its X button.
#[tauri::command]
pub fn screen_close_window(window: tauri::WebviewWindow) -> Result<(), String> {
    window.close().map_err(|e| e.to_string())
}

/// Shows, centres and focuses the spotlight window.
#[tauri::command]
pub fn show_quickbar(app: AppHandle) -> Result<(), String> {
    windows::show_quickbar(&app).map_err(|e| e.to_string())
}

/// Toggles the HUD window. Returns its new visibility.
#[tauri::command]
pub fn toggle_hud(app: AppHandle) -> Result<bool, String> {
    windows::toggle_hud(&app).map_err(|e| e.to_string())
}

/// Grows or shrinks the quickbar so the streaming answer card fits underneath
/// the input. The frontend calls this whenever the card's height changes.
#[tauri::command]
pub fn resize_quickbar(app: AppHandle, height: f64) -> Result<Option<f64>, String> {
    windows::resize_quickbar(&app, height).map_err(|e| e.to_string())
}

/// Pins the quickbar open so it survives losing focus — used while the user is
/// reading a long answer or dragging a selection out of the card.
#[tauri::command]
pub fn set_quickbar_pinned(app: AppHandle, pinned: bool) -> bool {
    windows::set_quickbar_pinned(&app, pinned)
}

/// Reports whether the quickbar is currently pinned open.
#[tauri::command]
pub fn is_quickbar_pinned() -> bool {
    windows::is_quickbar_pinned()
}

// ---------------------------------------------------------------------------
// Clipboard, notifications, lifecycle
// ---------------------------------------------------------------------------

/// Copies text to the Windows clipboard (the answer card's copy button).
#[tauri::command]
pub fn write_clipboard(app: AppHandle, text: String) -> Result<(), String> {
    use tauri_plugin_clipboard_manager::ClipboardExt;

    app.clipboard()
        .write_text(text)
        .map_err(|e| format!("unable to write to the clipboard: {e}"))
}

/// "Private copy" (feasibility I114): the same copy as [`write_clipboard`],
/// except the clip is also marked out of Windows Clipboard History and
/// Cloud Clipboard sync - see `clipboard_privacy.rs` for how and why. The
/// Atlas bar's Copy button calls this one, never `write_clipboard`, for an
/// answer; `write_clipboard` stays as it was for anything that is not an
/// answer (nothing else calls it today).
#[tauri::command]
pub fn write_clipboard_private(text: String) -> Result<(), String> {
    crate::clipboard_privacy::write_private(&text)
}

/// Reads text from the Windows clipboard.
#[tauri::command]
pub fn read_clipboard(app: AppHandle) -> Result<String, String> {
    use tauri_plugin_clipboard_manager::ClipboardExt;

    app.clipboard()
        .read_text()
        .map_err(|e| format!("unable to read the clipboard: {e}"))
}

/// Raises a Windows toast from the frontend.
#[tauri::command]
pub fn notify_user(app: AppHandle, title: Option<String>, body: String) {
    notify(&app, title.as_deref().unwrap_or("Atlas"), &body);
}

/// Rejects anything that is not a plain, well-formed http(s) URL.
///
/// Links in the answer card are authored by a language model, so this is
/// untrusted input on its way to a process spawn. `pub(crate)` since
/// 2026-10-27: a reminder's own `open-webpage` target is checked by the same
/// function (`reminder_open.rs`), so there is ONE set of URL rules rather than
/// two that can drift apart.
pub(crate) fn validate_external_url(url: &str) -> Result<(), String> {
    if url.len() > 2_048 {
        return Err("refusing to open an implausibly long URL".to_string());
    }
    if !(url.starts_with("http://") || url.starts_with("https://")) {
        return Err("only http and https URLs can be opened".to_string());
    }
    // Whitespace and control characters are how an argument becomes two.
    if url.chars().any(|c| c.is_whitespace() || c.is_control()) {
        return Err(
            "refusing to open a URL containing whitespace or control characters".to_string(),
        );
    }
    let host = url
        .split_once("//")
        .map(|(_, rest)| rest.split(['/', '?', '#']).next().unwrap_or(""))
        .unwrap_or("");
    if host.is_empty() {
        return Err("that URL has no host".to_string());
    }
    // `https://github.com@evil.example/` has a host of `evil.example`; the
    // part before the `@` is userinfo and is ignored by every resolver. A
    // model that writes `[github.com](https://github.com@evil.example/)`
    // produces a link whose visible text, whose apparent host, and whose
    // actual destination are three different things — and this hands the
    // result to the real browser.
    //
    // `validate_base` forty lines up already refuses `@` for exactly this
    // reason. The two checks guard the same class of trick and disagreed.
    if host.contains('@') {
        return Err("refusing to open a URL that carries credentials before the host".to_string());
    }
    // Backslash is folded to `/` by the URL parser for http(s), so
    // `https://example.com\@evil.example` would slip past a `@`-only check on
    // what this function believes is the host.
    if url.contains('\\') {
        return Err("refusing to open a URL containing a backslash".to_string());
    }
    Ok(())
}

/// Opens an external link in the user's default browser.
///
/// Deliberately *not* `cmd /C start "" <url>`: `cmd.exe` re-parses its command
/// line, and Rust's argument escaping targets the C runtime convention, not
/// cmd's metacharacters. A model that emits `https://example.com/?a=1&calc`
/// would get `&calc` treated as a second command. `rundll32` hands the URL to
/// the protocol handler through `CreateProcess` with no shell in the path, and
/// [`validate_external_url`] rejects anything unusual before we get that far.
#[tauri::command]
pub fn open_external_url(url: String) -> Result<(), String> {
    let url = url.trim();
    validate_external_url(url)?;

    #[cfg(target_os = "windows")]
    return open_with_shell(url);

    #[cfg(target_os = "macos")]
    return spawn_opener("open", url);

    #[cfg(all(unix, not(target_os = "macos")))]
    return spawn_opener("xdg-open", url);
}

/// Opens ONE FILE on this PC in whatever Windows has registered for it.
///
/// A reminder's own action (`jarvis_schedule`'s `open-file`) is the only caller.
/// The path never comes from a page: it comes from the PC's own answer to
/// `GET /api/schedule?id=`, after two checks - the folder allow-list when the
/// reminder was saved AND again when the job was read, and
/// [`crate::reminder_open`]'s extension allow-list at the moment of the tap. So
/// this cannot become "start a program": `.lnk`, `.exe`, `.bat`, `.ps1`,
/// `.html` and `.svg` never reach it.
///
/// `ShellExecuteExW` takes the path as ONE string and parses no shell, which is
/// exactly why it is the right call here and `cmd /C start` is not.
pub(crate) fn open_document(path: &str) -> Result<(), String> {
    if path.is_empty() || path.chars().any(|c| c.is_control() || c == '"') {
        return Err("that is not a file path Atlas will hand to Windows".to_string());
    }
    if !std::path::Path::new(path).is_absolute() {
        return Err("a file to open needs its whole path".to_string());
    }
    #[cfg(target_os = "windows")]
    return open_with_shell(path);

    #[cfg(not(target_os = "windows"))]
    Err("opening a file happens on your PC, not on this one.".to_string())
}

/// Hands a URL to the shell with `ShellExecuteExW`.
///
/// This used to be `rundll32.exe url.dll,FileProtocolHandler`. That works, but
/// it is the wrong tool three times over:
///
/// * `rundll32` with `url.dll,FileProtocolHandler` is a catalogued LOLBin —
///   an execute primitive that Defender ASR, Defender for Endpoint and most
///   third-party EDR alert on. On a managed machine a policy can block it
///   outright, and the user sees a link that silently does nothing.
/// * It is fire-and-forget. `spawn()` discards the exit code, so a refused
///   protocol or a missing handler is invisible.
/// * It starts a whole process to do what one call does.
///
/// `ShellExecuteExW` returns a real error, spawns nothing extra, and is not on
/// anyone's watchlist. `validate_external_url` has already established that the
/// string is an `http`/`https` URL with no whitespace or control characters.
#[cfg(target_os = "windows")]
fn open_with_shell(url: &str) -> Result<(), String> {
    use std::os::windows::ffi::OsStrExt;
    use windows_sys::Win32::UI::Shell::{
        ShellExecuteExW, SEE_MASK_FLAG_NO_UI, SEE_MASK_NOASYNC, SHELLEXECUTEINFOW,
    };
    use windows_sys::Win32::UI::WindowsAndMessaging::SW_SHOWNORMAL;

    /// A NUL-terminated UTF-16 string, kept alive for the duration of the call.
    fn wide(value: &str) -> Vec<u16> {
        std::ffi::OsStr::new(value)
            .encode_wide()
            .chain(std::iter::once(0))
            .collect()
    }

    let verb = wide("open");
    let target = wide(url);

    // SAFETY: the struct is zeroed, `cbSize` is set to its own size as the API
    // requires, and both pointers reference buffers that outlive the call.
    // SEE_MASK_NOASYNC is required because this function returns — and may drop
    // those buffers — before the shell would otherwise finish with them.
    let mut info: SHELLEXECUTEINFOW = unsafe { std::mem::zeroed() };
    info.cbSize = std::mem::size_of::<SHELLEXECUTEINFOW>() as u32;
    info.fMask = SEE_MASK_NOASYNC | SEE_MASK_FLAG_NO_UI;
    info.lpVerb = verb.as_ptr();
    info.lpFile = target.as_ptr();
    info.nShow = SW_SHOWNORMAL;

    let ok = unsafe { ShellExecuteExW(&mut info) };
    if ok == 0 {
        let err = std::io::Error::last_os_error();
        return Err(format!(
            "Windows refused to open {url}: {err}. A policy may be blocking it, \
             or no application is registered for that protocol."
        ));
    }
    Ok(())
}

/// The non-Windows path, kept for developer machines. The product is Windows.
#[cfg(not(target_os = "windows"))]
fn spawn_opener(program: &str, url: &str) -> Result<(), String> {
    std::process::Command::new(program)
        .arg(url)
        .spawn()
        .map(|_| ())
        .map_err(|e| format!("unable to open {url}: {e}"))
}

/// Where the logs are, whether they exist, and how big they have got.
///
/// A read, so Settings can show the path as selectable text even when opening
/// the folder fails — on a locked-down machine the Explorer call can be
/// refused, and a path the owner can copy is the difference between sending a
/// log and giving up.
#[tauri::command]
pub fn get_log_info() -> serde_json::Value {
    let dir = match crate::logfile::dir() {
        Some(d) => d,
        None => {
            return serde_json::json!({
                "available": false,
                "note": "no log directory could be created, so nothing is being \
                         recorded. Start the backend in a terminal to see why it \
                         fails.",
            })
        }
    };
    let describe = |name: &str| {
        let path = dir.join(name);
        match std::fs::metadata(&path) {
            Ok(m) => serde_json::json!({ "path": path.display().to_string(), "bytes": m.len() }),
            // Not an error: backend.log does not exist until the app has
            // started the backend at least once, which is the normal state on
            // a machine where the owner runs it themselves.
            Err(_) => serde_json::json!({ "path": path.display().to_string(), "bytes": 0 }),
        }
    };
    serde_json::json!({
        "available": true,
        "dir": dir.display().to_string(),
        "app": describe("jarvis-desktop.log"),
        "backend": describe("backend.log"),
        "note": "plain text; desktop lines pass a best-effort redactor before they are written, but a pattern list never catches everything. Read it before you send it anywhere.",
    })
}

/// Opens the log folder in Explorer.
///
/// A folder, never a file: opening `backend.log` would hand it to whatever is
/// registered for `.log`, and this function has no say in what that is.
/// Explorer with a directory path is a fixed, known target.
#[tauri::command]
pub fn open_log_folder() -> Result<(), String> {
    let dir = crate::logfile::dir()
        .ok_or_else(|| "there is no log directory on this machine".to_string())?;
    if !dir.is_dir() {
        return Err(format!("{} is not there any more", dir.display()));
    }

    // `#[cfg]` on the `let`, not on a block: an attribute on a trailing block
    // EXPRESSION is still unstable, and this function is the shape that
    // tempts you into writing one.
    #[cfg(target_os = "windows")]
    let program = "explorer.exe";
    #[cfg(target_os = "macos")]
    let program = "open";
    #[cfg(all(unix, not(target_os = "macos")))]
    let program = "xdg-open";

    // `explorer.exe <dir>` rather than ShellExecuteExW: the path comes from
    // Tauri's own resolver, not from a page, so there is no URL to validate,
    // and Explorer is the only handler a directory ever has. Its exit code is
    // famously non-zero on success, so it is never checked - `spawn` failing
    // is the only signal here that means anything.
    std::process::Command::new(program)
        .arg(dir.as_os_str())
        .spawn()
        .map(|_| ())
        .map_err(|e| format!("could not open {}: {e}", dir.display()))
}

/// Does Atlas start when Windows does?
///
/// Read from the registry every time rather than from the settings store. The
/// store would record what we asked for; this reports what is actually there,
/// and the two part company the moment the owner turns it off in Task
/// Manager's Startup tab - which is where most people turn these off.
#[tauri::command]
pub fn get_autostart() -> serde_json::Value {
    serde_json::json!({
        "enabled": crate::autostart::is_enabled(),
        "supported": cfg!(windows),
        "launchedAtLogin": crate::autostart::launched_at_login(),
        "note": "Atlas will be running after a restart. It does not promise to \
                 be first: the Alt+Space hotkey is still claimed on a \
                 first-come basis and other startup programs are racing for it.",
    })
}

/// Turns the Windows startup entry on or off, and reports what it is after.
///
/// The returned value is read back from the registry rather than echoed from
/// the argument, so a write that silently did nothing shows as off in the UI
/// instead of as the success it was not.
#[tauri::command]
pub fn set_autostart(enabled: bool) -> Result<serde_json::Value, String> {
    let now = crate::autostart::set(enabled)?;
    crate::logfile::log(&format!(
        "[jarvis] start with Windows: asked for {enabled}, registry now reads {now}"
    ));
    Ok(serde_json::json!({ "enabled": now, "supported": cfg!(windows) }))
}

/// Shuts the application down for real, releasing the global shortcuts first.
#[tauri::command]
pub fn quit_app(app: AppHandle) {
    #[cfg(desktop)]
    {
        use tauri_plugin_global_shortcut::GlobalShortcutExt;
        let _ = app.global_shortcut().unregister_all();
    }
    // Closing the HUD explicitly stops WebView2 from logging a teardown warning
    // when the process exits while a remote origin is still loaded.
    // Sizes and places first: the window-state plugin's own save runs
    // at exit, when the HUD below is already gone (window_memory.rs).
    crate::window_memory::save_now(&app);
    if let Some(hud) = tauri::Manager::get_webview_window(&app, HUD_LABEL) {
        let _ = hud.destroy();
    }
    app.exit(0);
}

#[cfg(test)]
mod health_tests {
    use super::{
        all_measured_online, explain_model_row, ollama_status, summarise_health, ServiceStatus,
    };

    fn svc(id: &'static str, name: &'static str, online: bool, optional: bool) -> ServiceStatus {
        ServiceStatus {
            id,
            name,
            url: String::new(),
            online,
            model_online: None,
            http_status: None,
            latency_ms: 0,
            detail: String::new(),
            payload: None,
            optional,
        }
    }

    /// The model row, as [`ollama_status`] builds it: the backend's own field,
    /// not a probe of this shell's. `None` counts as answering (nothing said
    /// the model is down) but is not a measurement that it is up.
    fn model_row(state: Option<bool>) -> ServiceStatus {
        let mut row = svc("ollama", "Ollama", state != Some(false), false);
        row.model_online = state;
        row
    }

    #[test]
    fn a_missing_model_and_an_unchecked_one_do_not_read_as_not_running() {
        let body = serde_json::json!({ "ollama_state": "model_missing", "ollama_model": "m:1" });
        let mut row = ollama_status(Some(false), 1);
        explain_model_row(&mut row, Some(&body));
        assert!(row.detail.starts_with("model missing"), "{}", row.detail);
        assert!(row.detail.contains("m:1"), "{}", row.detail);

        let body = serde_json::json!({ "ollama_state": "unknown" });
        let mut row = ollama_status(None, 1);
        explain_model_row(&mut row, Some(&body));
        assert!(row.detail.starts_with("could not check"), "{}", row.detail);

        let mut row = ollama_status(Some(false), 1);
        explain_model_row(&mut row, Some(&serde_json::json!({})));
        assert!(row.detail.starts_with("not running"), "{}", row.detail);
        assert!(row.payload.is_none());
    }

    /// The everyday state: no cloud lane set up. The backend still answers the
    /// probe and says so, but if it is not answering either, that is not
    /// "2/3 online - offline: Cloud model".
    #[test]
    fn a_cloud_lane_that_is_not_set_up_is_not_an_outage() {
        let (online, total, summary) = summarise_health(&[
            svc("jarvis", "Atlas Core", true, false),
            model_row(Some(true)),
            svc("cloud_lane", "Cloud model", false, true),
        ]);
        assert_eq!((online, total), (2, 2));
        assert!(
            summary.starts_with("Atlas is reachable and the model server is answering."),
            "{summary}"
        );
        assert!(!summary.contains("offline"), "{summary}");
        assert!(summary.contains("Cloud model is not running"), "{summary}");
    }

    /// When it does answer, it counts like anything else.
    #[test]
    fn a_cloud_lane_that_answers_is_counted() {
        let (online, total, _) = summarise_health(&[
            svc("jarvis", "Atlas Core", true, false),
            model_row(Some(true)),
            svc("cloud_lane", "Cloud model", true, true),
        ]);
        assert_eq!((online, total), (3, 3));
    }

    /// The owner's complaint, as a control: when the backend knows its model
    /// server is down, the tray says so in plain words and still counts it as
    /// an outage - it never falls back to "all services online".
    #[test]
    fn a_model_server_that_is_down_is_an_outage_in_plain_words() {
        let (online, total, summary) = summarise_health(&[
            svc("jarvis", "Atlas Core", true, false),
            model_row(Some(false)),
            svc("cloud_lane", "Cloud model", false, true),
        ]);
        assert_eq!((online, total), (1, 2));
        assert!(
            summary.contains("Atlas is reachable, the model server is not answering."),
            "{summary}"
        );
        assert!(!summary.contains("services online"), "{summary}");
    }

    /// An older backend answers `/api/status` without the `ollama` field. It
    /// never said the model is fine, so the summary must not either - this is
    /// the exact overclaim the old "All N services online" made.
    #[test]
    fn an_unreported_model_is_unknown_and_never_fine() {
        let (online, total, summary) = summarise_health(&[
            svc("jarvis", "Atlas Core", true, false),
            model_row(None),
            svc("cloud_lane", "Cloud model", false, true),
        ]);
        // Unknown still counts as answering, because nothing said it is down.
        // The counts are unchanged; only the sentence is allowed to say less.
        assert_eq!((online, total), (2, 2));
        assert!(summary.contains("unknown"), "{summary}");
        assert!(!summary.contains("is answering"), "{summary}");
        assert!(!summary.contains("services online"), "{summary}");
    }

    /// CONTROL: no reading of the model produces the old claim, because it was
    /// never what the probes measured.
    #[test]
    fn no_summary_claims_all_services_online() {
        for state in [Some(true), Some(false), None] {
            let (_, _, summary) = summarise_health(&[
                svc("jarvis", "Atlas Core", true, false),
                model_row(state),
                svc("cloud_lane", "Cloud model", false, true),
            ]);
            assert!(
                !summary.to_lowercase().contains("services online"),
                "model {state:?}: {summary}"
            );
            assert!(!summary.starts_with("All "), "model {state:?}: {summary}");
        }
    }

    /// "All online" needs a measured model. An older backend that does not
    /// report the field is unknown, not well.
    #[test]
    fn all_online_needs_a_measured_model() {
        assert!(all_measured_online(2, 2, Some(true)));
        assert!(!all_measured_online(2, 2, Some(false)));
        assert!(
            !all_measured_online(2, 2, None),
            "an unmeasured model is not all-online"
        );
        assert!(!all_measured_online(1, 2, Some(true)));
    }

    /// The owner's own backend field, all three readings of it.
    ///
    /// This is the fix for 2026-10-13 in one place: the app's idea of "the
    /// model is running" now comes from the field the backend sets by asking
    /// the lane the model is really on, not from this shell's own probe of
    /// 11434 (his everyday lane is 11436). It is also the value the summary
    /// carries as `model_online`, which is what makes "unknown" sayable.
    #[test]
    fn the_model_row_follows_the_backends_own_field() {
        let up = ollama_status(Some(true), 12);
        assert!(up.online, "{up:?}");
        assert_eq!(up.model_online, Some(true), "{up:?}");
        assert!(up.detail.contains("online"), "{}", up.detail);

        let down = ollama_status(Some(false), 12);
        assert!(!down.online, "{down:?}");
        assert_eq!(down.model_online, Some(false), "{down:?}");
        assert!(down.detail.contains("not running"), "{}", down.detail);
        // And it says WHICH of the two things is wrong: the PC answered.
        assert!(
            down.detail.contains("the PC is answering"),
            "{}",
            down.detail
        );

        // An older backend with no such field: unknown, counted as answering.
        // Drawing "the model is down" from a field nobody sent is inventing it,
        // and drawing "all services online" from it is inventing the other half.
        let unknown = ollama_status(None, 12);
        assert!(unknown.online, "{unknown:?}");
        assert_eq!(unknown.model_online, None, "{unknown:?}");
        assert!(unknown.detail.contains("unknown"), "{}", unknown.detail);
    }

    /// The row is not a probe, so it must not claim a response code, and its
    /// tooltip must not print an address this shell never asked - the whole
    /// point is that the backend asks a different one.
    #[test]
    fn the_model_row_does_not_invent_a_probe() {
        let row = ollama_status(Some(false), 12);
        assert_eq!(row.http_status, None, "{row:?}");
        assert!(!row.url.contains("11434"), "{}", row.url);
        assert!(!row.url.contains("http"), "{}", row.url);
    }

    /// CONTROL: the two readings that must NOT both be drawn as a warning.
    #[test]
    fn only_a_plain_false_is_a_dead_lane() {
        assert!(!ollama_status(Some(false), 1).online);
        assert!(ollama_status(Some(true), 1).online);
        assert!(ollama_status(None, 1).online, "unknown is not down");
    }
}

#[cfg(test)]
mod token_tests {
    use super::{passes_as_hud_token, pick_backend_token, pick_token, TokenSource};

    fn s(v: &str) -> Option<String> {
        Some(v.to_string())
    }

    /// What `backend_token` hands back: the backend's own token and where
    /// it was found.
    fn file(v: &str) -> Option<(String, TokenSource)> {
        Some((v.to_string(), TokenSource::BackendFile))
    }
    fn backend_cm(v: &str) -> Option<(String, TokenSource)> {
        Some((v.to_string(), TokenSource::BackendCredentialManager))
    }

    /// The lockout: "Clear token" saved "", and "" was taken as the token.
    #[test]
    fn an_empty_saved_token_falls_through_to_the_backend_file() {
        let got = pick_token(s(""), None, None, || file("from-file"));
        assert_eq!(
            got,
            Some(("from-file".to_string(), TokenSource::BackendFile))
        );
        let got = pick_token(s("   "), s(""), None, || file("from-file"));
        assert_eq!(
            got,
            Some(("from-file".to_string(), TokenSource::BackendFile))
        );
    }

    #[test]
    fn an_empty_saved_token_falls_through_to_the_environment() {
        let got = pick_token(s(""), None, s("from-env"), || panic!("not reached"));
        assert_eq!(
            got,
            Some(("from-env".to_string(), TokenSource::Environment))
        );
    }

    #[test]
    fn a_typed_token_wins_and_credential_manager_is_where_it_normally_lives() {
        let got = pick_token(None, s("typed"), s("env"), || file("file"));
        assert_eq!(
            got,
            Some(("typed".to_string(), TokenSource::CredentialManager))
        );
    }

    /// The backend's own token is reported by where it was found, so
    /// Settings can say "kept in Credential Manager" or "still a plain file".
    #[test]
    fn the_backends_own_token_keeps_its_source() {
        let got = pick_token(None, None, None, || backend_cm("made-by-backend"));
        assert_eq!(
            got,
            Some((
                "made-by-backend".to_string(),
                TokenSource::BackendCredentialManager
            ))
        );
        assert_eq!(
            TokenSource::BackendCredentialManager.as_str(),
            "backend-credential-manager"
        );
    }

    /// The settings-file copy exists only when an older version left it and
    /// Credential Manager refused the move, so it is what was typed last.
    #[test]
    fn a_settings_file_copy_beats_an_older_credential_manager_one() {
        let got = pick_token(s("newer"), s("older"), None, || None);
        assert_eq!(got, Some(("newer".to_string(), TokenSource::SettingsFile)));
    }

    #[test]
    fn nothing_anywhere_is_none_not_an_empty_token() {
        assert_eq!(pick_token(s(""), s(""), s(""), || file("")), None);
        assert_eq!(pick_token(s(""), s(""), s(""), || backend_cm("  ")), None);
        assert_eq!(pick_token(None, None, None, || None), None);
    }

    #[test]
    fn values_are_trimmed() {
        let got = pick_token(None, None, None, || file("  tok\n"));
        assert_eq!(got.map(|(t, _)| t), s("tok"));
    }

    /// CONN-3: the backend's own order (jarvis_token_store.resolve) - the
    /// old file wins, because it exists only when an older backend wrote it
    /// after the move into Credential Manager.
    #[test]
    fn the_backends_old_file_beats_its_credential_manager_copy() {
        let got = pick_backend_token(s("from-file"), || s("from-cm"));
        assert_eq!(
            got,
            Some(("from-file".to_string(), TokenSource::BackendFile))
        );
    }

    #[test]
    fn with_no_old_file_the_backends_credential_manager_copy_is_used() {
        for none in [None, s(""), s("  \n")] {
            let got = pick_backend_token(none, || s(" from-cm "));
            assert_eq!(
                got,
                Some(("from-cm".to_string(), TokenSource::BackendCredentialManager))
            );
        }
        assert_eq!(pick_backend_token(None, || None), None);
        assert_eq!(pick_backend_token(s(""), || s("")), None);
    }

    #[test]
    fn credential_manager_is_not_even_read_when_the_old_file_has_a_token() {
        let got = pick_backend_token(s("from-file"), || panic!("not reached"));
        assert_eq!(got.map(|(t, _)| t), s("from-file"));
    }

    /// CONN-7: the order set_api_settings writes in. A model of the two
    /// places a typed token can be - the settings file on disk and
    /// Credential Manager - and of the next start's migration, which moves a
    /// plain copy it finds on disk into Credential Manager.
    mod write_order {
        use super::super::save_file_then_token;
        use std::cell::RefCell;

        #[derive(Clone, Debug, PartialEq)]
        struct World {
            /// The plain `token` key in the settings file ON DISK.
            file: Option<&'static str>,
            credential_manager: Option<&'static str>,
        }

        /// migrate_plain_token at the next start, as plan_migration does it.
        fn next_start(mut w: World) -> World {
            if let Some(plain) = w.file.take() {
                w.credential_manager = Some(plain);
            }
            w
        }

        /// set_api_settings(token = new) against `w`, with the file save and
        /// the Credential Manager write each allowed to fail.
        fn set_token(
            w: World,
            new: &'static str,
            save_ok: bool,
            cm_ok: bool,
        ) -> (World, Result<(), String>, Vec<&'static str>) {
            let disk = RefCell::new(w.file);
            let cm = RefCell::new(w.credential_manager);
            let calls = RefCell::new(Vec::new());
            let before = w.file;
            let result = save_file_then_token(
                || {
                    calls.borrow_mut().push("save file");
                    if save_ok {
                        *disk.borrow_mut() = None; // saved without the token
                        Ok(())
                    } else {
                        Err("disk full".to_string())
                    }
                },
                || {
                    calls.borrow_mut().push("credential manager");
                    if cm_ok {
                        *cm.borrow_mut() = Some(new);
                        Ok(())
                    } else {
                        Err("refused".to_string())
                    }
                },
                || {
                    calls.borrow_mut().push("roll back file");
                    *disk.borrow_mut() = before;
                },
                || calls.borrow_mut().push("restore memory"),
            );
            let world = World {
                file: disk.into_inner(),
                credential_manager: cm.into_inner(),
            };
            (world, result, calls.into_inner())
        }

        /// The bug: an old plain copy on disk, the new token saved to
        /// Credential Manager, then the file save fails - and the next
        /// start put the OLD token back. Now the file goes first, so a
        /// failed save leaves Credential Manager untouched.
        #[test]
        fn a_failed_file_save_never_lets_the_old_token_come_back() {
            let start = World {
                file: Some("old"),
                credential_manager: Some("old"),
            };
            let (w, result, calls) = set_token(start.clone(), "new", false, true);
            assert!(result.unwrap_err().contains("Nothing was changed"));
            assert_eq!(calls, ["save file", "restore memory"]);
            assert_eq!(w, start, "Credential Manager was written before the file");
            // Either way round, what the app reads after a restart is one
            // consistent token, never a new one overwritten by an old one.
            assert_eq!(next_start(w).credential_manager, Some("old"));
        }

        #[test]
        fn a_refused_token_rolls_the_file_back() {
            let start = World {
                file: Some("old"),
                credential_manager: None,
            };
            let (w, result, calls) = set_token(start.clone(), "new", true, false);
            assert!(result.unwrap_err().contains("refused"));
            assert_eq!(calls, ["save file", "credential manager", "roll back file"]);
            assert_eq!(w, start, "a refused token left a half-saved change behind");
        }

        #[test]
        fn a_saved_token_survives_the_next_start() {
            let start = World {
                file: Some("old"),
                credential_manager: Some("old"),
            };
            let (w, result, calls) = set_token(start, "new", true, true);
            assert!(result.is_ok());
            assert_eq!(calls, ["save file", "credential manager"]);
            assert_eq!(w.file, None, "the plain copy is still on disk");
            assert_eq!(next_start(w).credential_manager, Some("new"));
        }
    }

    /// CONN-3: only a token set on purpose is handed to a backend this app
    /// starts. The backend's own token, read back, never is.
    #[test]
    fn only_a_deliberately_set_token_is_passed_as_hud_token() {
        assert!(passes_as_hud_token(TokenSource::CredentialManager));
        assert!(passes_as_hud_token(TokenSource::SettingsFile));
        assert!(passes_as_hud_token(TokenSource::Environment));
        assert!(!passes_as_hud_token(TokenSource::BackendCredentialManager));
        assert!(!passes_as_hud_token(TokenSource::BackendFile));
    }
}

#[cfg(test)]
mod onboarding_tests {
    use super::{walkthrough_is_current, ONBOARDING_VERSION};
    use serde_json::json;

    /// The owner sees the walkthrough again once after it changes: nothing
    /// stored, an older version, or a value of the wrong kind all mean
    /// "show it"; this version or a newer one means "seen".
    #[test]
    fn only_the_current_walkthrough_counts_as_seen() {
        assert_eq!(ONBOARDING_VERSION, 2);
        assert!(!walkthrough_is_current(None));
        assert!(!walkthrough_is_current(Some(&json!(1))));
        assert!(walkthrough_is_current(Some(&json!(2))));
        assert!(walkthrough_is_current(Some(&json!(3))));
        // The old yes/no marker, or a damaged value, is not a version.
        assert!(!walkthrough_is_current(Some(&json!(true))));
        assert!(!walkthrough_is_current(Some(&json!("2"))));
        assert!(!walkthrough_is_current(Some(&json!(-1))));
    }

    /// Closing the current walkthrough once still means it never opens by
    /// itself again until the version is raised. This is the half of the
    /// owner's decision of 2026-10-10 that did NOT change: replaying it on
    /// demand is a separate door, not a second automatic show.
    #[test]
    fn finishing_once_still_means_it_does_not_return_by_itself() {
        let closed = json!(ONBOARDING_VERSION);
        assert!(walkthrough_is_current(Some(&closed)));
        // Raising the version stays the ONE way it comes back unprompted.
        assert!(!walkthrough_is_current(Some(&json!(
            ONBOARDING_VERSION - 1
        ))));
    }

    /// The body of one function in this file, from its `fn` line to the
    /// closing brace at column zero. `commands.rs` is compiled in and read
    /// back, the same source guard `brain/progress.rs` uses: there is no
    /// `AppHandle` in `cargo test`, and the store write that must NOT happen is
    /// exactly the thing worth checking.
    fn fn_body<'a>(src: &'a str, name: &str) -> &'a str {
        let needle = format!("fn {name}(");
        let at = src
            .find(&needle)
            .unwrap_or_else(|| panic!("commands.rs has no `{needle}`"));
        let end = src[at..]
            .find("\n}\n")
            .unwrap_or_else(|| panic!("`{name}` is never closed"));
        &src[at..at + end + 3]
    }

    /// The replay path of 2026-10-10 can never change when the walkthrough
    /// appears by itself.
    ///
    /// `lib.rs` decides that from the versioned marker alone, so the rule that
    /// keeps the two halves apart is: `finish_onboarding` is the only writer,
    /// and `replay_onboarding` writes nothing at all. If someone later clears
    /// the marker from the replay path, the walkthrough would open by itself
    /// on the next start - the one behaviour the owner did not ask to change -
    /// and this test is what says so before it ships.
    #[test]
    fn the_replay_path_can_never_change_the_seen_marker() {
        let src = include_str!("commands.rs");

        let replay = fn_body(src, "replay_onboarding");
        assert!(
            replay.contains("crate::windows::show_onboarding(&app)"),
            "the replay no longer opens the walkthrough's own window: {replay}"
        );
        assert!(
            !replay.contains("WebviewWindowBuilder"),
            "the replay builds its own window instead of reusing the walkthrough's"
        );
        for forbidden in [
            "ONBOARDING_VERSION_KEY",
            "ONBOARDING_VERSION",
            "onboarding_seen",
            ".store(",
            "store.set",
            "store.save",
        ] {
            assert!(
                !replay.contains(forbidden),
                "the replay path touches {forbidden} - playing the intro again must not \
                 change when it appears on its own"
            );
        }

        // And the marker really does still have exactly one writer.
        let finish = fn_body(src, "finish_onboarding");
        assert!(
            finish.contains("store.set(") && finish.contains("ONBOARDING_VERSION_KEY"),
            "finish_onboarding no longer writes the versioned marker"
        );
        // `onboarding_seen` is still the read `lib.rs`'s gate is built on.
        let seen = fn_body(src, "onboarding_seen");
        assert!(
            seen.contains("store.get(ONBOARDING_VERSION_KEY)"),
            "onboarding_seen no longer reads the marker the gate depends on"
        );
    }

    /// Least privilege: the walkthrough's own window is not handed the power
    /// to open itself. Replay belongs to Settings' button, not to the page
    /// being replayed.
    #[test]
    fn the_walkthrough_window_cannot_reopen_itself() {
        let capability = include_str!("../capabilities/onboarding.json");
        assert!(capability.contains("onboarding-surface"));
        assert!(
            !capability.contains("onboarding-replay"),
            "the walkthrough's own page was handed the power to open itself"
        );
        let settings = include_str!("../capabilities/settings.json");
        assert!(
            settings.contains("onboarding-replay"),
            "the Settings window's replay button has no grant, so it would do nothing"
        );
    }
}

#[cfg(test)]
mod theme_tests {
    use super::{effective_theme, normalise_theme, THEMES};

    /// The phone dropped Ember and sends anyone who had it to Reactor; so
    /// does the desktop. An unknown or missing value lands there too.
    #[test]
    fn ember_and_unknown_themes_land_on_reactor() {
        assert!(!THEMES.contains(&"ember"));
        assert_eq!(normalise_theme(Some("ember")), "deep-space");
        assert_eq!(normalise_theme(Some("nonsense")), "deep-space");
        assert_eq!(normalise_theme(None), "deep-space");
        assert_eq!(normalise_theme(Some("paper")), "paper");
        assert_eq!(normalise_theme(Some("high-contrast")), "high-contrast");
    }

    /// Light Windows is Daylight, dark Windows is the remembered dark theme,
    /// and an unreadable Windows mode keeps the theme picked by hand.
    #[test]
    fn following_the_system_picks_daylight_or_the_dark_theme() {
        assert_eq!(
            effective_theme("high-contrast", true, "high-contrast", Some(true)),
            "paper"
        );
        assert_eq!(
            effective_theme("paper", true, "high-contrast", Some(false)),
            "high-contrast"
        );
        assert_eq!(
            effective_theme("high-contrast", true, "deep-space", None),
            "high-contrast"
        );
        assert_eq!(
            effective_theme("deep-space", false, "deep-space", Some(true)),
            "deep-space"
        );
    }
}

#[cfg(test)]
mod turn_tests {
    use super::turn_id_from_route;

    /// Only a real 32-character lower-case hex id gets through; a backend
    /// without feedback.patch sends none and the page shows no mark.
    #[test]
    fn a_turn_id_is_read_only_when_it_is_a_real_one() {
        let good = "0123456789abcdef0123456789abcdef";
        assert_eq!(
            turn_id_from_route(&format!(r#"{{"lane":"qwen3:8b","turn_id":"{good}"}}"#)).as_deref(),
            Some(good)
        );
        assert_eq!(turn_id_from_route(r#"{"lane":"qwen3:8b"}"#), None);
        assert_eq!(turn_id_from_route(r#"{"turn_id":"not-hex"}"#), None);
        assert_eq!(turn_id_from_route(r#"{"turn_id":["a","b"]}"#), None);
        assert_eq!(turn_id_from_route("not json"), None);
    }

    /// The fixture `backend/test_chat_stream_contract.py` writes by RUNNING
    /// the producer: X-Jarvis-Route built from the real router's decision
    /// plus the fields the patches add, and bodies from the real relay.
    const CASES: &str = include_str!("../../tests/fixtures/chat-stream-cases.json");

    fn cases() -> serde_json::Value {
        serde_json::from_str(CASES).expect("chat-stream-cases.json is JSON")
    }

    /// The route line carries lane, where and gate - and never the reason
    /// text or the memory ids. An older backend has no `where`; the page
    /// then reads the gate (only "escalate" is a cloud lane).
    #[test]
    fn an_answers_undo_ids_and_note_job_reach_the_page_and_junk_does_not() {
        let line = super::route_line_from_header(
            r#"{"undo":["rc_0001","../x","rc_0001","rc_0002",7],
                "note_job":"note_0123456789abcdef"}"#,
        )
        .expect("a route line");
        let got: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(got["undo"], serde_json::json!(["rc_0001", "rc_0002"]));
        assert_eq!(got["note_job"], "note_0123456789abcdef");
        for bad in [
            r#"{"lane":"x","undo":["no way"],"note_job":"note_XYZ"}"#,
            r#"{"lane":"x","undo":"rc_0001","note_job":"0123456789abcdef"}"#,
        ] {
            let line = super::route_line_from_header(bad).expect("a route line");
            let got: serde_json::Value = serde_json::from_str(&line).unwrap();
            assert!(got.get("undo").is_none(), "{bad}");
            assert!(got.get("note_job").is_none(), "{bad}");
        }
    }

    #[test]
    fn a_question_with_choices_reaches_the_page_and_junk_does_not() {
        let line = super::route_line_from_header(
            r#"{"choices":[{"id":"1","label":"a.md","description":"d"},
                {"id":"9","label":"no"},{"id":"2","label":"b.md"}]}"#,
        )
        .expect("a route line");
        let got: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(got["choices"].as_array().unwrap().len(), 2);
        assert_eq!(got["choices"][1]["id"], "2");
        assert_eq!(got["choices"][1]["description"], "");
    }

    #[test]
    fn the_route_line_is_built_from_the_real_header() {
        let doc = cases();
        let routes = doc["route_headers"].as_array().expect("route_headers");
        assert!(!routes.is_empty());
        for case in routes {
            let header = case["header"].as_str().unwrap();
            let expect = &case["expect"];
            let line = super::route_line_from_header(header).expect("a route line");
            let got: serde_json::Value = serde_json::from_str(&line).unwrap();
            assert_eq!(got["lane"], expect["lane"], "{}", case["name"]);
            let where_ = got["where"].as_str().unwrap_or_else(|| {
                if got["gate"] == "escalate" {
                    "cloud"
                } else {
                    "local"
                }
            });
            assert_eq!(
                where_,
                expect["where"].as_str().unwrap(),
                "{}",
                case["name"]
            );
            assert!(got.get("reason").is_none() && got.get("injected_ids").is_none());
            assert_eq!(
                turn_id_from_route(header).as_deref(),
                expect["turn_id"].as_str(),
                "{}",
                case["name"]
            );
        }
    }

    /// "open Notion", "open settings", "open Atlas settings" (jarvis_open.py,
    /// the owner's request of 2026-10-10): every field of that answer reaches
    /// the page, an EMPTY `open_place` reaches it too (it means the top of the
    /// Settings window, which is a real answer), and a value of the wrong type
    /// is left out rather than guessed at.
    #[test]
    fn the_route_line_carries_what_open_named() {
        let line = super::route_line_from_header(
            r#"{"lane":"x","quick":"open_app","open_app":"notion","open_app_kind":"app","open_app_built":false}"#,
        )
        .unwrap();
        let got: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(got["quick"], "open_app");
        assert_eq!(got["open_app"], "notion");
        assert_eq!(got["open_app_kind"], "app");
        assert_eq!(got["open_app_built"], serde_json::json!(false));

        let panel = super::route_line_from_header(
            r#"{"lane":"x","quick":"open_app","open_app":"ms-settings:display","open_app_kind":"panel","open_app_built":true,"open_app_note":"That is Windows' own display page."}"#,
        )
        .unwrap();
        let panel: serde_json::Value = serde_json::from_str(&panel).unwrap();
        assert_eq!(panel["open_app"], "ms-settings:display");
        assert_eq!(panel["open_app_kind"], "panel");
        assert_eq!(panel["open_app_built"], serde_json::json!(true));
        assert!(panel["open_app_note"].as_str().unwrap().contains("Windows"));

        // The Atlas kind: `open_place` is the section id, and "" means the
        // top of the window - dropped here, the page would never open it.
        let jarvis = super::route_line_from_header(
            r#"{"lane":"x","quick":"open_app","open_app_kind":"jarvis","open_place":""}"#,
        )
        .unwrap();
        let jarvis: serde_json::Value = serde_json::from_str(&jarvis).unwrap();
        assert_eq!(jarvis["open_app_kind"], "jarvis");
        assert_eq!(jarvis["open_place"], "");
        assert!(jarvis.get("open_app").is_none());

        let section = super::route_line_from_header(
            r#"{"lane":"x","quick":"open_app","open_app_kind":"jarvis","open_place":"web-search"}"#,
        )
        .unwrap();
        let section: serde_json::Value = serde_json::from_str(&section).unwrap();
        assert_eq!(section["open_place"], "web-search");

        // Wrong types are left out: the page then opens nothing for them,
        // which is the safe direction.
        let odd = super::route_line_from_header(
            r#"{"lane":"x","open_app":7,"open_app_kind":true,"open_place":[],"open_app_built":"yes"}"#,
        )
        .unwrap();
        for key in ["open_app", "open_app_kind", "open_place", "open_app_built"] {
            assert!(!odd.contains(key), "{key} should be left out: {odd}");
        }
    }

    /// The private-answer rule needs the gate and the count of remembered
    /// facts: both pass on, from the real headers, and a count that is not a
    /// whole number does not.
    #[test]
    fn the_route_line_carries_the_gate_and_the_count_of_facts() {
        let doc = cases();
        for case in doc["route_headers"].as_array().expect("route_headers") {
            let header = case["header"].as_str().unwrap();
            let real: serde_json::Value = serde_json::from_str(header).unwrap();
            let line = super::route_line_from_header(header).expect("a route line");
            let got: serde_json::Value = serde_json::from_str(&line).unwrap();
            assert_eq!(got["gate"], real["gate"], "{}", case["name"]);
            assert_eq!(
                got["injected_facts"], real["injected_facts"],
                "{}",
                case["name"]
            );
        }
        let odd = super::route_line_from_header(r#"{"lane": "x", "injected_facts": "2"}"#).unwrap();
        assert!(!odd.contains("injected_facts"), "{odd}");
    }

    /// Decision 13: the count of SENSITIVE facts that went in passes on as a
    /// whole number, next to the count of all of them - and a count that is
    /// not one is left out (which the page reads as "may be sensitive").
    #[test]
    fn the_route_line_carries_the_count_of_sensitive_facts() {
        let line = super::route_line_from_header(
            r#"{"lane": "x", "gate": "offer", "injected_facts": 3, "injected_sensitive": 1}"#,
        )
        .unwrap();
        let got: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(got["injected_facts"], 3);
        assert_eq!(got["injected_sensitive"], 1);
        let none = super::route_line_from_header(
            r#"{"lane": "x", "injected_facts": 2, "injected_sensitive": 0}"#,
        )
        .unwrap();
        let none: serde_json::Value = serde_json::from_str(&none).unwrap();
        assert_eq!(none["injected_sensitive"], 0);
        for odd in [r#""1""#, "-1", "1.5", "true", "null"] {
            let header =
                format!(r#"{{"lane": "x", "injected_facts": 2, "injected_sensitive": {odd}}}"#);
            let line = super::route_line_from_header(&header).unwrap();
            assert!(!line.contains("injected_sensitive"), "{odd}: {line}");
        }
    }

    /// "Close that", "scroll down", "type ..." reach the page: known fields
    /// only, three at most, nothing over length.
    #[test]
    fn the_route_line_carries_screen_actions() {
        let header = r#"{"lane":"x","screen_control":[{"action":"type","text":"Hello there","extra":"no"},
                {"action":"scroll","dir":"down"},{"text":"no action"},{"action":"back"}]}"#;
        let line = super::route_line_from_header(header).unwrap();
        let got: serde_json::Value =
            serde_json::from_str(line.trim_start_matches(super::ROUTE_LINE_PREFIX)).unwrap();
        let actions = got["screen_control"].as_array().unwrap();
        assert_eq!(actions.len(), 2, "{line}");
        assert_eq!(actions[0]["text"], "Hello there");
        assert!(actions[0].get("extra").is_none(), "{line}");
        let long = format!(
            r#"{{"screen_control":[{{"action":"type","text":"{}"}}]}}"#,
            "a".repeat(301)
        );
        let line = super::route_line_from_header(&long).unwrap();
        assert!(!line.contains("aaaa"), "{line}");
    }

    /// The settings this computer keeps reach the page (2026-12-24): they were
    /// dropped, so "turn off the floating face" changed nothing.
    #[test]
    fn the_route_line_carries_this_computers_own_settings() {
        let line = super::route_line_from_header(
            r#"{"lane":"x","app_setting":{"key":"floating_face","value":"off"},
                "menu_visibility":{"action":"hide","target":"finance"},
                "wellbeing":"crisis","show_words":true}"#,
        )
        .unwrap();
        let got: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(got["app_setting"]["key"], "floating_face");
        assert_eq!(got["app_setting"]["value"], "off");
        assert_eq!(got["menu_visibility"]["target"], "finance");
        assert_eq!(got["wellbeing"], "crisis");
        assert_eq!(got["show_words"], true);
        for odd in [
            r#""floating_face""#,
            r#"{"key":"floating_face"}"#,
            r#"{"key":"floating_face","value":true}"#,
            r#"{"key":"a b","value":"off"}"#,
        ] {
            let header = format!(r#"{{"lane":"x","app_setting":{odd}}}"#);
            let line = super::route_line_from_header(&header).unwrap();
            assert!(!line.contains("app_setting"), "{odd}: {line}");
        }
    }

    /// "Forget a time frame" (2026-09-28): `open_brain` reaches the page, as a
    /// string only - main.js opens the Brain there. Nothing else rides on it.
    #[test]
    fn the_route_line_carries_open_brain_as_a_string_only() {
        let line = super::route_line_from_header(
            r#"{"lane": "x", "quick": "forget_range", "open_brain": "forget-range"}"#,
        )
        .unwrap();
        let got: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(got["open_brain"], "forget-range");
        assert_eq!(got["quick"], "forget_range");
        let odd = super::route_line_from_header(r#"{"lane": "x", "open_brain": 3}"#).unwrap();
        assert!(!odd.contains("open_brain"), "{odd}");
    }

    /// "open the second brain" / "open history" / "open tutorials" / "open my
    /// notes" (2026-10-31): the fast path answers with `open_brain` naming the
    /// WINDOW place, so the route carries it to the page - and Rust starts
    /// NOTHING for it, exactly as the `jarvis` kind is the Settings window's
    /// door and not a program. BITE: make `open_app_target_from_route` return
    /// the place as a target and `open_app.rs` would look "brain" up on the
    /// Start menu while the page opened the Brain - two doors, one wrong.
    #[test]
    fn a_brain_place_route_is_the_windows_own_door_and_starts_no_program() {
        for place in ["brain", "history", "tutorials", "projects"] {
            let header = format!(r#"{{"lane":"x","quick":"open_app","open_brain":"{place}"}}"#);
            let line = super::route_line_from_header(&header).expect("a route line");
            let got: serde_json::Value = serde_json::from_str(&line).unwrap();
            assert_eq!(got["open_brain"], place, "{line}");
            assert!(got.get("open_app").is_none(), "{line}");
            assert!(
                super::open_app_target_from_route(&header).is_none(),
                "{header} must start no program"
            );
        }
        let jarvis = r#"{"lane":"x","quick":"open_app","open_app_kind":"jarvis","open_place":""}"#;
        assert!(
            super::open_app_target_from_route(jarvis).is_none(),
            "{jarvis}"
        );
    }

    /// The kinds that DO start a program answer with exactly what to start;
    /// nothing else does - a Brain place, a Settings section, the honest
    /// answer-only sentence, a model answer and wrong types all name no
    /// program, so no client may start one for them.
    #[test]
    fn only_the_program_kinds_are_started_from_a_route() {
        for (kind, target, built) in [
            ("app", "notion", false),
            ("app", "notepad.exe", true),
            ("panel", "ms-settings:", false),
            ("other", "explorer.exe", false),
        ] {
            let header = format!(
                r#"{{"lane":"x","quick":"open_app","open_app_kind":"{kind}","open_app":"{target}","open_app_built":{built}}}"#
            );
            let got = super::open_app_target_from_route(&header).expect("a program");
            assert_eq!(got.0, kind);
            assert_eq!(got.1, target);
            assert_eq!(got.2, built);
        }
        for header in [
            // A model answer, not the fast path at all.
            r#"{"lane":"x"}"#,
            // The honest fallback (2026-10-31): a sentence, no target.
            r#"{"lane":"x","quick":"open_app"}"#,
            // The Brain place: a window, not a program.
            r#"{"lane":"x","quick":"open_app","open_brain":"brain"}"#,
            // A settings section: a page jump, not a program.
            r#"{"lane":"x","quick":"settings_open","open_settings":"web-search"}"#,
            // Wrong types are left out, never guessed.
            r#"{"lane":"x","quick":"open_app","open_app_kind":7,"open_app":"notion"}"#,
        ] {
            assert!(
                super::open_app_target_from_route(header).is_none(),
                "{header}"
            );
        }
    }

    /// Topic controls (2026-09-30): `open_brain: "topics"` opens the picker for
    /// `topic_id`, and `topics_left_out` is the "Left out N facts" count. Both
    /// pass on as whole numbers (the id and the count carry no name); anything
    /// else is left out.
    #[test]
    fn the_route_line_carries_the_topic_fields_as_numbers_only() {
        let line = super::route_line_from_header(
            r#"{"lane": "x", "quick": "topic_picker", "open_brain": "topics", "topic_id": 3, "topics_left_out": 2}"#,
        )
        .unwrap();
        let got: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(got["open_brain"], "topics");
        assert_eq!(got["topic_id"], 3);
        assert_eq!(got["topics_left_out"], 2);
        for odd in [r#""3""#, "-3", "1.5", "true", "null"] {
            let header = format!(
                r#"{{"lane": "x", "open_brain": "topics", "topic_id": {odd}, "topics_left_out": {odd}}}"#
            );
            let line = super::route_line_from_header(&header).unwrap();
            let got: serde_json::Value = serde_json::from_str(&line).unwrap();
            assert!(got.get("topic_id").is_none(), "{odd}: {line}");
            assert!(got.get("topics_left_out").is_none(), "{odd}: {line}");
        }
        // An id is a small whole number from 1; a count may be 0.
        for odd in ["0", "1000000"] {
            let header = format!(r#"{{"lane": "x", "open_brain": "topics", "topic_id": {odd}}}"#);
            let line = super::route_line_from_header(&header).unwrap();
            assert!(!line.contains("topic_id"), "{odd}: {line}");
        }
    }

    /// "Label my chat about the boiler as Home" (2026-09-30): `file_under` and
    /// `history_q` reach the page as strings beside `open_brain: "history"`.
    #[test]
    fn the_route_line_carries_the_older_chat_tag_fields_as_strings() {
        let line = super::route_line_from_header(
            r#"{"lane": "x", "quick": "chat_tag", "open_brain": "history", "file_under": "3", "history_q": "boiler"}"#,
        )
        .unwrap();
        let got: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(got["open_brain"], "history");
        assert_eq!(got["file_under"], "3");
        assert_eq!(got["history_q"], "boiler");
        // The contract sends the tag id as a whole number; it arrives as digits.
        let num = super::route_line_from_header(
            r#"{"lane": "x", "open_brain": "history", "file_under": 3, "history_q": "boiler"}"#,
        )
        .unwrap();
        let num: serde_json::Value = serde_json::from_str(&num).unwrap();
        assert_eq!(num["file_under"], "3");
        for odd in [r#""a&b""#, "-3", "1.5", "true", "null", r#""""#, "1234567"] {
            let header = format!(
                r#"{{"lane": "x", "open_brain": "history", "file_under": {odd}, "history_q": null}}"#
            );
            let line = super::route_line_from_header(&header).unwrap();
            assert!(
                !line.contains("file_under") && !line.contains("history_q"),
                "{odd}: {line}"
            );
        }
    }

    /// "How sharp is the face?" needs this computer's own settings; anything
    /// that is not that short line is left out rather than sent.
    #[test]
    fn only_the_face_settings_line_becomes_a_header() {
        let line = "q=high;f=120;s=0.75;a=0;z=medium";
        assert_eq!(
            super::face_facts_header(line).unwrap().to_str().unwrap(),
            line
        );
        for bad in ["", "Q=High", "q=high\r\nx: y", "q=high f=1"] {
            assert!(super::face_facts_header(bad).is_none(), "{bad:?}");
        }
        assert!(super::face_facts_header(&"a".repeat(121)).is_none());
    }

    /// Temporary chat and "Used in this answer" (2026-09-25): the two marks
    /// pass on as booleans, and the facts an answer used as ids alone -
    /// "mem:<id>" as a number, each once, in order - never "fact:<n>",
    /// never a word, never the raw `injected_ids`.
    /// "Make the animal sharper" (2026-09-28): the page applies
    /// `face_tuning` to this computer, so it must survive this filter - as a
    /// string only, like `open_settings`.
    #[test]
    fn the_route_line_carries_face_tuning() {
        let line = super::route_line_from_header(
            r#"{"quick": "animal_device", "face_tuning": "sharper", "lane": "no AI model"}"#,
        )
        .unwrap();
        let got: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(got["face_tuning"], "sharper");
        let odd = super::route_line_from_header(r#"{"lane": "x", "face_tuning": 3}"#).unwrap();
        let got: serde_json::Value = serde_json::from_str(&odd).unwrap();
        assert!(got.get("face_tuning").is_none());
    }

    #[test]
    fn the_route_line_carries_temporary_and_the_ids_of_the_facts_used() {
        let line = super::route_line_from_header(
            r#"{"lane": "x", "gate": "offer", "injected_facts": 4,
                "injected_ids": ["mem:12", "fact:3", "mem:7", "mem:12", "mem:0", "mem:-2",
                                 "mem:1e3", "mem:٣", 5],
                "temporary": false, "remember_off": true}"#,
        )
        .unwrap();
        let got: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(got["memory_ids"], serde_json::json!([12, 7]));
        assert_eq!(got["temporary"], false);
        assert_eq!(got["remember_off"], true);
        assert!(got.get("injected_ids").is_none());
        let t = super::route_line_from_header(
            r#"{"lane": "x", "temporary": true, "injected_facts": 0, "injected_ids": []}"#,
        )
        .unwrap();
        let t: serde_json::Value = serde_json::from_str(&t).unwrap();
        assert_eq!(t["temporary"], true);
        assert!(t.get("memory_ids").is_none(), "no ids, no list: {t}");
        let odd = super::route_line_from_header(r#"{"lane": "x", "temporary": "yes"}"#).unwrap();
        assert!(!odd.contains("temporary"), "{odd}");
        let many: Vec<String> = (1..=150).map(|i| format!("mem:{i}")).collect();
        let header = serde_json::json!({ "lane": "x", "injected_ids": many }).to_string();
        let capped: serde_json::Value =
            serde_json::from_str(&super::route_line_from_header(&header).unwrap()).unwrap();
        assert_eq!(
            capped["memory_ids"].as_array().unwrap().len(),
            crate::brain::used::USED_MAX
        );
    }

    /// Only a server that says it has a temporary chat gets one.
    #[test]
    fn a_temporary_chat_needs_the_capability() {
        use super::temporary_chat_in_version as has;
        assert!(has(200, r#"{"capabilities": {"temporary_chat": true}}"#));
        for (status, body) in [
            (200, r#"{"capabilities": {"temporary_chat": false}}"#),
            (200, r#"{"capabilities": {"memory": true}}"#),
            (200, r#"{"capabilities": {"temporary_chat": "false"}}"#),
            (200, r#"{"api": 1}"#),
            (200, "not json"),
            (503, r#"{"capabilities": {"temporary_chat": true}}"#),
        ] {
            assert!(!has(status, body), "{status} {body}");
        }
        assert!(super::TEMPORARY_UNAVAILABLE.contains("isn't available"));
    }

    /// Only a server that says it has a private chat gets one.
    #[test]
    fn a_private_chat_needs_the_capability() {
        use super::private_chat_in_version as has;
        assert!(has(200, r#"{"capabilities": {"private_chat": true}}"#));
        for (status, body) in [
            (200, r#"{"capabilities": {"private_chat": false}}"#),
            (200, r#"{"capabilities": {"temporary_chat": true}}"#),
            (200, r#"{"capabilities": {"private_chat": "true"}}"#),
            (200, r#"{"capabilities": {"private_chat": "garbage"}}"#),
            (200, r#"{"capabilities": {"private_chat": 1}}"#),
            (200, r#"{"api": 1}"#),
            (200, ""),
            (200, "not json"),
            (503, r#"{"capabilities": {"private_chat": true}}"#),
        ] {
            assert!(!has(status, body), "{status} {body}");
        }
        assert!(super::PRIVATE_UNAVAILABLE.contains("isn't available"));
        assert!(super::PRIVATE_UNAVAILABLE.contains("nothing was sent"));
    }

    /// The `project` field rides only as a well-formed id, and never beside
    /// `private` (an Incognito chat uses nothing from memory).
    #[test]
    fn chat_project_is_sent_only_as_a_good_id_and_never_when_private() {
        let id = "0123456789abcdef0123456789abcdef";
        let mut body = serde_json::Map::new();
        super::add_chat_project(&mut body, Some(id), false);
        assert_eq!(body["project"], serde_json::json!(id));
        for odd in ["", "ABCDEF0123456789abcdef0123456789", "../etc", "0123"] {
            let mut b = serde_json::Map::new();
            super::add_chat_project(&mut b, Some(odd), false);
            assert!(!b.contains_key("project"), "{odd:?} must not be sent");
        }
        let mut none = serde_json::Map::new();
        super::add_chat_project(&mut none, None, false);
        assert!(
            none.is_empty(),
            "no project: the body is exactly what it was"
        );
        let mut private = serde_json::Map::new();
        super::add_chat_project(&mut private, Some(id), true);
        assert!(private.is_empty(), "never beside Incognito");
    }

    /// A private body carries `private: true` and NEVER `temporary: true`
    /// (the server implies the temporary half); a temporary body carries only
    /// its own flag; the cloud yes rides beside either.
    #[test]
    fn chat_mode_flags_send_private_only_when_private() {
        let mut private = serde_json::Map::new();
        super::add_chat_mode_flags(&mut private, true, true, false);
        assert_eq!(private["private"], serde_json::json!(true));
        assert!(!private.contains_key("temporary"), "{private:?}");

        let mut temporary = serde_json::Map::new();
        super::add_chat_mode_flags(&mut temporary, true, false, true);
        assert_eq!(temporary["temporary"], serde_json::json!(true));
        assert!(!temporary.contains_key("private"), "{temporary:?}");
        assert_eq!(temporary["cloud_yes"], serde_json::json!(true));
        assert_eq!(temporary["cloud_tap"], serde_json::json!(true));

        let mut ordinary = serde_json::Map::new();
        super::add_chat_mode_flags(&mut ordinary, false, false, false);
        assert!(ordinary.is_empty(), "{ordinary:?}");
    }

    /// The quiet offer's tap (2026-12-12): the failed local answer rides ONLY
    /// beside the cloud yes, trimmed by characters, never mid-character.
    #[test]
    fn local_answer_rides_only_beside_the_cloud_yes() {
        let mut without = serde_json::Map::new();
        super::add_chat_local_answer(&mut without, false, Some("I don't know."));
        assert!(without.is_empty(), "no cloud yes: nothing sent {without:?}");

        let mut with = serde_json::Map::new();
        super::add_chat_local_answer(&mut with, true, Some("I don't know."));
        assert_eq!(with["local_answer"], serde_json::json!("I don't know."));

        let mut absent = serde_json::Map::new();
        super::add_chat_local_answer(&mut absent, true, None);
        assert!(absent.is_empty(), "an ordinary tap sends nothing extra");

        let long = "é".repeat(super::LOCAL_ANSWER_MAX_CHARS + 5);
        let mut trimmed = serde_json::Map::new();
        super::add_chat_local_answer(&mut trimmed, true, Some(&long));
        let kept = trimmed["local_answer"].as_str().unwrap_or_default();
        assert_eq!(kept.chars().count(), super::LOCAL_ANSWER_MAX_CHARS);
    }

    /// "Think harder and try again": `think` rides only when true.
    #[test]
    fn think_rides_only_when_asked() {
        let mut yes = serde_json::Map::new();
        super::add_chat_think(&mut yes, true);
        assert_eq!(yes["think"], serde_json::json!(true));
        let mut no = serde_json::Map::new();
        super::add_chat_think(&mut no, false);
        assert!(no.is_empty(), "{no:?}");
    }

    /// The app may know the PC treated the turn as private: the header's
    /// `private: true` reaches the page; a non-boolean does not.
    #[test]
    fn the_route_line_carries_private() {
        let line =
            super::route_line_from_header(r#"{"lane": "x", "temporary": true, "private": true}"#)
                .unwrap();
        let got: serde_json::Value = serde_json::from_str(&line).unwrap();
        assert_eq!(got["private"], serde_json::json!(true));
        assert_eq!(got["temporary"], serde_json::json!(true));
        let odd = super::route_line_from_header(r#"{"lane": "x", "private": "yes"}"#).unwrap();
        assert!(!odd.contains("private"), "{odd}");
    }

    /// A turn the second graphics card answered. `chat-stream-cases.json` has
    /// no such header yet (its producer, test_chat_stream_contract.py, does
    /// not build one), so this starts from its REAL local header and makes
    /// exactly the two changes second-card.patch makes to `route_header`:
    /// `lane` becomes the model really answering and `second_card` the
    /// feature (`route_header["lane"] = _lane2.model`,
    /// `route_header["second_card"] = _lane2.feature`); `where` stays.
    #[test]
    fn the_route_line_carries_second_card_when_the_second_card_answered() {
        let doc = cases();
        let local = doc["route_headers"]
            .as_array()
            .unwrap()
            .iter()
            .find(|c| c["expect"]["where"] == "local")
            .expect("a local header");
        let mut header: serde_json::Value =
            serde_json::from_str(local["header"].as_str().unwrap()).unwrap();
        assert!(
            header.get("second_card").is_none(),
            "an ordinary turn has no second_card"
        );
        let plain = super::route_line_from_header(&header.to_string()).unwrap();
        assert!(!plain.contains("second_card"));
        for (model, feature) in [("qwen3:14b", "long_context"), ("qwen2.5vl:7b", "vision")] {
            header["lane"] = serde_json::json!(model);
            header["second_card"] = serde_json::json!(feature);
            let line = super::route_line_from_header(&header.to_string()).unwrap();
            let got: serde_json::Value = serde_json::from_str(&line).unwrap();
            assert_eq!(got["lane"], model);
            assert_eq!(got["where"], "local");
            assert_eq!(got["second_card"], feature);
            assert!(got.get("reason").is_none() && got.get("injected_ids").is_none());
        }
        // Not a string: not passed on.
        header["second_card"] = serde_json::json!(true);
        let line = super::route_line_from_header(&header.to_string()).unwrap();
        assert!(!line.contains("second_card"));
    }

    /// A failed /api/chat shows the server's sentence, not its JSON.
    #[test]
    fn a_failed_turn_shows_the_servers_sentence() {
        use super::error_text_from_body;
        assert_eq!(
            error_text_from_body(
                r#"{"error": "The local model is not running.", "route": {"lane": "x"}}"#
            )
            .as_deref(),
            Some("The local model is not running.")
        );
        assert_eq!(
            error_text_from_body(
                r#"{"error": {"message": "model not found", "type": "not_found_error"}}"#
            )
            .as_deref(),
            Some("model not found")
        );
        assert_eq!(error_text_from_body("<html>502</html>"), None);
        assert_eq!(error_text_from_body(r#"{"error": ""}"#), None);
    }

    /// Chat history (JARVIS-API.md section 18): a well-formed id and a known
    /// device go on at the top level; anything else is left out, never sent.
    #[test]
    fn chat_history_fields_go_on_only_when_well_formed() {
        use super::chat_extras;
        let id = "3f2c9a1e-7b4d-4c1a-9e2f-0a1b2c3d4e5f";
        let both = chat_extras(Some(id), Some("desktop"));
        assert_eq!(both["conversation_id"], id);
        assert_eq!(both["device"], "desktop");
        assert_eq!(chat_extras(None, Some("hud"))["device"], "hud");
        for bad in [
            "short",
            "has space in it",
            "slash/es/aren't/ok",
            &"x".repeat(65),
        ] {
            assert!(
                chat_extras(Some(bad), None).is_empty(),
                "{bad:?} was passed on"
            );
        }
        // Phone is the phone's to say; nothing else is a device at all.
        for bad in ["phone", "Desktop", "", "desktop "] {
            assert!(chat_extras(None, Some(bad)).is_empty(), "{bad:?}");
        }
        assert!(chat_extras(None, None).is_empty());
    }
}

#[cfg(test)]
mod chat_attachment_tests {
    use super::{
        add_chat_attachment, attach_size_words, chat_attachment_problem, ChatAttachment,
        CHAT_ATTACH_KINDS, CHAT_ATTACH_MAX_BYTES,
    };
    use serde_json::json;

    fn file(name: &str, size: u64) -> ChatAttachment {
        ChatAttachment {
            name: name.into(),
            mime: "application/pdf".into(),
            size,
            data: "aGVsbG8=".into(),
        }
    }

    /// The command's own body, built by the function it really calls: the file
    /// rides the NEWEST user message only, `has_file` sits at the top level
    /// beside `has_image`, and the question itself is unchanged. This is the
    /// HUD's shape (JARVIS-API.md section 163.1), built in Rust because the
    /// quick bar's chat is posted from here.
    #[test]
    fn the_file_rides_the_newest_user_message_and_sets_has_file() {
        let mut body = json!({
            "messages": [
                {"role": "user", "content": "earlier"},
                {"role": "assistant", "content": "an answer"},
                {"role": "user", "content": "what does this say?"}
            ],
            "has_image": false,
            "stream": true,
            "auto": true,
        });
        add_chat_attachment(&mut body, file("tenancy.pdf", 12_000)).unwrap();
        assert_eq!(body["has_file"], true);
        assert_eq!(body["messages"][2]["attachment"]["name"], "tenancy.pdf");
        assert_eq!(body["messages"][2]["attachment"]["mime"], "application/pdf");
        assert_eq!(body["messages"][2]["attachment"]["size"], 12_000);
        assert_eq!(body["messages"][2]["attachment"]["data"], "aGVsbG8=");
        assert_eq!(body["messages"][2]["content"], "what does this say?");
        for i in [0, 1] {
            assert!(
                body["messages"][i].get("attachment").is_none(),
                "message {i} carries the file too"
            );
        }
        // Everything else in the body is exactly as it was.
        assert_eq!(body["has_image"], false);
        assert_eq!(body["messages"].as_array().unwrap().len(), 3);
        assert!(body.get("temporary").is_none() && body.get("private").is_none());
    }

    /// The sentence a refusal uses names both sizes in the page's own words,
    /// so the two windows cannot describe the same cap differently.
    #[test]
    fn the_size_words_are_the_pages_own() {
        assert_eq!(attach_size_words(1_200_000), "1.2 MB");
        assert_eq!(attach_size_words(CHAT_ATTACH_MAX_BYTES), "2.5 MB");
        assert_eq!(attach_size_words(640_000), "640 KB");
        assert_eq!(attach_size_words(12), "12 bytes");
        assert_eq!(attach_size_words(1), "1 byte");
    }

    /// The eight kinds are the list, case does not hide a kind, a picture and
    /// an unknown type are refused before anything is built, and the cap is
    /// inclusive at exactly 2,500,000 bytes.
    #[test]
    fn a_file_the_pc_cannot_read_is_refused_before_the_body_is_built() {
        for kind in CHAT_ATTACH_KINDS {
            let ok = file(&format!("notes{kind}"), 12);
            assert!(chat_attachment_problem(&ok).is_none(), "{kind}");
            let upper = file(&format!("NOTES{}", kind.to_uppercase()), 12);
            assert!(chat_attachment_problem(&upper).is_none(), "{kind}");
        }
        assert!(chat_attachment_problem(&file("holiday.png", 10))
            .unwrap()
            .contains("picture"));
        assert!(chat_attachment_problem(&file("song.mp3", 10)).is_some());
        // A name with no extension (or a dot at the start, like `.env`) has
        // no kind at all.
        for nameless in ["README", ".env", ""] {
            assert!(
                chat_attachment_problem(&file(nameless, 10)).is_some(),
                "{nameless}"
            );
        }
        assert!(chat_attachment_problem(&file("at-the-cap.pdf", CHAT_ATTACH_MAX_BYTES)).is_none());
        let over = chat_attachment_problem(&file("big.pdf", 4_400_000)).unwrap();
        assert!(over.contains("That file is 4.4 MB"), "{over}");
        assert!(
            over.contains("Files up to 2.5 MB can be attached"),
            "{over}"
        );
        assert!(over.contains("folder Atlas may look in"), "{over}");
        // A zero-byte file, and bytes the page said it could not read.
        assert!(chat_attachment_problem(&file("empty.pdf", 0)).is_some());
        let mut blank = file("notes.txt", 10);
        blank.data = String::new();
        assert!(chat_attachment_problem(&blank).is_some());
    }

    /// A refused attachment never reaches the body, and a file is never hung
    /// on an assistant's answer or on a body with no question at all.
    #[test]
    fn a_refused_file_leaves_the_body_alone() {
        let mut body = json!({"messages": [{"role": "user", "content": "hello"}]});
        assert!(add_chat_attachment(&mut body, file("song.mp3", 10)).is_err());
        assert!(body.get("has_file").is_none());
        assert!(body["messages"][0].get("attachment").is_none());

        let mut answer = json!({"messages": [{"role": "assistant", "content": "hi"}]});
        assert!(add_chat_attachment(&mut answer, file("notes.txt", 10)).is_err());
        assert!(answer.get("has_file").is_none());

        let mut none = json!({"messages": []});
        assert!(add_chat_attachment(&mut none, file("notes.txt", 10)).is_err());
        assert!(none.get("has_file").is_none());
    }
}

#[cfg(test)]
mod deep_hidden_tests {
    use super::redact_deep;

    #[test]
    fn hidden_deep_questions_keep_their_state_and_lose_their_words() {
        let out = redact_deep(serde_json::json!({
            "available": true,
            "jobs": [
                {"id": "d1", "question": "Is my rash serious?", "state": "done",
                 "answer": "It may be...", "seconds": 90},
                {"id": "d2", "question": "Plan my budget", "state": "failed",
                 "why": "The big model stopped."}
            ]
        }));
        let text = out.to_string();
        for private in ["rash", "It may be", "budget"] {
            assert!(!text.contains(private), "{private} is still in {text}");
        }
        assert_eq!(out["hidden"], true);
        assert_eq!(out["hidden_count"], 2);
        assert_eq!(out["jobs"][0]["state"], "done");
        assert_eq!(out["jobs"][0]["seconds"], 90);
        assert_eq!(out["jobs"][1]["why"], "The big model stopped.");
    }
}

#[cfg(test)]
mod toast_words_tests {
    use super::*;

    #[test]
    fn a_failure_toast_never_carries_the_raw_error() {
        let body = failure_body(false, "The Brain could not open.", Details::Log);
        assert!(!body.contains("os error"), "{body}");
        assert!(body.starts_with("The Brain could not open."), "{body}");
        assert!(body.ends_with(DETAILS_IN_LOG), "{body}");
        assert!(failure_body(false, "x", Details::CrashNotes).contains("crash notes"));
        assert_eq!(failure_body(false, "", Details::Log), DETAILS_IN_LOG);
    }

    #[test]
    fn under_app_lock_a_toast_says_nothing_specific() {
        let body = failure_body(true, "The Brain could not open.", Details::Log);
        assert_eq!(body, LOCKED_TOAST_BODY);
        assert_eq!(
            guarded_body(true, "Stopped the task called Taxes.", None),
            LOCKED_TOAST_BODY
        );
        assert_eq!(
            guarded_body(
                true,
                "Stopped the task called Taxes.",
                Some(STOP_LOCKED_BODY)
            ),
            STOP_LOCKED_BODY
        );
        assert_eq!(guarded_body(false, "Stopped.", None), "Stopped.");
        assert!(!STOP_LOCKED_BODY.contains("task called"));
    }
}

#[cfg(test)]
mod stop_everything_tests {
    use super::*;

    #[test]
    fn the_pcs_own_sentence_follows_stopped_speaking() {
        let said = stop_everything_words(Ok(serde_json::json!({
            "ok": true,
            "message": "Stopped everything. The paused task was forgotten."
        })));
        assert_eq!(
            said,
            "Stopped speaking. Stopped everything. The paused task was forgotten."
        );
    }

    #[test]
    fn an_older_backend_is_told_apart_from_a_dead_link() {
        let old = stop_everything_words(Err(
            "this Atlas backend has no `/api/stop_all` route - apply the backend patches \
             (task-control.patch) to turn it on"
                .to_string(),
        ));
        assert!(old.contains("stop-all.patch"), "{old}");
        assert!(old.starts_with("Stopped speaking."), "{old}");
        let down = stop_everything_words(Err(crate::plain_errors::unreachable_words(true, false)));
        assert_eq!(
            down,
            format!(
                "Stopped speaking. Nothing else could be stopped. {}",
                crate::plain_errors::unreachable_words(true, false)
            )
        );
        assert!(!down.contains("127.0.0.1"), "{down}");
        let refused = stop_everything_words(Err("atlas's address is refused".to_string()));
        assert!(
            refused.ends_with("Nothing else could be stopped. Atlas's address is refused."),
            "{refused}"
        );
    }

    #[test]
    fn a_reply_without_words_still_says_something() {
        let said = stop_everything_words(Ok(serde_json::json!({"ok": true})));
        assert!(said.starts_with("Stopped speaking. "), "{said}");
        assert!(said.len() > "Stopped speaking. ".len());
    }
}

#[cfg(test)]
mod own_network_tests {
    use super::{
        base_from, own_network_host, own_network_message, own_network_problem, validate_base,
        DEFAULT_BASE, OWN_NETWORK_MESSAGE,
    };

    #[test]
    fn a_refused_address_means_nothing_is_used_not_this_pc() {
        assert_eq!(base_from(Some("https://abc123.ngrok-free.app".into())), "");
        assert_eq!(base_from(Some("http://203.0.113.9:4719".into())), "");
        assert_eq!(
            base_from(Some("http://192.168.1.20:4719".into())),
            "http://192.168.1.20:4719"
        );
        assert_eq!(base_from(None), DEFAULT_BASE);
        // An empty base cannot be dialled: the URL is refused while it is
        // built, before anything touches the network.
        assert!(reqwest::Url::parse(&format!(
            "{}/api/version",
            base_from(Some("https://abc123.ngrok-free.app".into()))
        ))
        .is_err());
    }

    /// The backend's real verdicts, written by `tools/gen_own_network_cases.py`
    /// from `backend/jarvis_local_http.py`; `backend/test_own_network_cases.py`
    /// fails when it is stale. The phone's OwnNetworkTest reads the same file.
    const FIXTURE: &str = include_str!("../../tests/fixtures/own-network-cases.json");

    fn cases() -> serde_json::Value {
        serde_json::from_str(FIXTURE).expect("fixture parses")
    }

    fn rows(all: &serde_json::Value, list: &str) -> Vec<(String, bool)> {
        all[list]
            .as_array()
            .expect("a list")
            .iter()
            .map(|c| {
                let text = c["host"].as_str().or_else(|| c["url"].as_str());
                (
                    text.expect("host or url").to_string(),
                    c["own"].as_bool().expect("own"),
                )
            })
            .collect()
    }

    #[test]
    fn the_words_are_the_shared_ones() {
        assert_eq!(cases()["message"].as_str(), Some(OWN_NETWORK_MESSAGE));
        assert_eq!(
            cases()["message_unshown"].as_str(),
            Some(own_network_message("http://me:pw@evil.com").as_str())
        );
    }

    /// Every host, exactly as the backend's `_own_network` judges it.
    #[test]
    fn every_host_is_judged_as_the_backend_judges_it() {
        let all = cases();
        let hosts = rows(&all, "hosts");
        assert!(hosts.len() > 40, "the table lost its hosts");
        for (host, own) in hosts {
            assert_eq!(own_network_host(&host), own, "{host:?}");
        }
    }

    /// Every whole address the way the owner types it: the same verdict,
    /// and a refusal in exactly the shared words.
    #[test]
    fn every_origin_is_judged_the_same_and_a_refusal_says_why() {
        let all = cases();
        let message = all["message"].as_str().expect("message");
        for (url, own) in rows(&all, "origins") {
            let got = validate_base(&url);
            if own {
                assert_eq!(got, Ok(()), "{url}");
            } else {
                assert_eq!(got, Err(message.replace("{address}", &url)), "{url}");
            }
        }
    }

    /// Odd shapes: nothing the backend refuses gets through. This app may
    /// refuse more (a path, a bad port), because it checks the shape too.
    #[test]
    fn nothing_the_backend_refuses_is_accepted() {
        for (url, own) in rows(&cases(), "tricky") {
            if !own {
                assert!(validate_base(&url).is_err(), "{url} was accepted");
            }
        }
    }

    /// The tunnels CLAUDE.md names, and https:// to the open internet: it is
    /// about where the key goes, not whether the line is scrambled.
    #[test]
    fn public_tunnels_are_refused_even_over_https() {
        for url in [
            "https://abc123.ngrok-free.app",
            "https://my-jarvis.trycloudflare.com",
            "https://jarvis.example.com",
        ] {
            let why = own_network_problem(url).expect(url);
            assert!(why.contains("not on your own networks"), "{why}");
            assert!(why.contains(url), "{why}");
        }
    }

    /// A user name or password written into an address is never repeated
    /// back in the message.
    #[test]
    fn a_password_in_the_address_is_not_echoed() {
        let said = own_network_message("http://me:hunter2@evil.com:4719");
        assert!(!said.contains("hunter2"), "{said}");
        assert!(
            said.starts_with("Atlas's address is not on your own networks"),
            "{said}"
        );
    }

    /// CONTROL: empty still means "use the default, this PC".
    #[test]
    fn empty_still_means_this_pc() {
        assert_eq!(validate_base(""), Ok(()));
        assert_eq!(validate_base(super::DEFAULT_BASE), Ok(()));
    }

    /// CONTROL: the shape errors still come first, in their own words.
    #[test]
    fn the_shape_is_still_checked_first() {
        assert_eq!(
            validate_base("http://me@127.0.0.1:4719"),
            Err("the base URL must not carry credentials".to_string())
        );
        assert!(validate_base("ftp://127.0.0.1").is_err());
    }
}

/// Page 7's promise, at the rule the decision command uses: "refusing is never
/// held, approving can be" (features.json, "When the connection is catching
/// up"). These test the whole matrix the rule is over - an explicit polarity
/// and the stream's staleness - not a source-text pin: the command calls this
/// exact function.
#[cfg(test)]
mod stale_approval_answers {
    use super::{stale_answer_refusal, STALE_APPROVE_HELD};

    #[test]
    fn a_stale_stream_holds_approving() {
        assert_eq!(
            stale_answer_refusal(true, true),
            Some(STALE_APPROVE_HELD),
            "approving on a queue that cannot be confirmed must wait"
        );
    }

    #[test]
    fn a_stale_stream_never_holds_denying() {
        assert_eq!(
            stale_answer_refusal(false, true),
            None,
            "a deny must be sent on a stale link - the owner must be able to say no"
        );
    }

    #[test]
    fn control_a_live_stream_holds_neither_answer() {
        assert_eq!(stale_answer_refusal(true, false), None);
        assert_eq!(stale_answer_refusal(false, false), None);
    }

    /// The words are part of the behaviour: a person reading the refusal must
    /// be told the path that still works, and the old "nothing can be
    /// answered" sentence must not creep back.
    #[test]
    fn the_refusal_names_approving_and_says_deny_still_works() {
        assert!(
            STALE_APPROVE_HELD.contains("approving waits"),
            "{STALE_APPROVE_HELD}"
        );
        assert!(
            STALE_APPROVE_HELD.contains("Deny still works"),
            "{STALE_APPROVE_HELD}"
        );
        assert!(
            !STALE_APPROVE_HELD.contains("nothing can be answered"),
            "the old sentence is false for Deny now: {STALE_APPROVE_HELD}"
        );
    }
}

/// "Open the card" requests two surfaces for two callers on purpose (the
/// Lead's decision, 2026-10-17). A window cannot exist in a test, so the tests
/// call the decision the command calls - `card_open_target` - rather than
/// reading source text.
#[cfg(test)]
mod card_open_tests {
    use super::{card_open_target, CardOpen};

    /// card-link.js's deliberate "show me the card" click: the full HUD.
    #[test]
    fn a_card_link_click_targets_the_hud() {
        assert_eq!(card_open_target(Some("hud")), Ok(CardOpen::Hud));
    }

    /// THE CONTROL THAT MATTERS: the widget's redirect sends no target, so it
    /// keeps the Atlas bar - the surface that carries `heavy-approve.js`'s
    /// delay-and-scroll gate. Routing this to the HUD would remove that gate
    /// while looking like a simplification.
    #[test]
    fn the_widget_redirect_keeps_the_gate_surface() {
        assert_eq!(card_open_target(None), Ok(CardOpen::Quickbar));
        assert_eq!(card_open_target(Some("bar")), Ok(CardOpen::Quickbar));
        assert_eq!(card_open_target(Some("  ")), Ok(CardOpen::Quickbar));
        assert_ne!(card_open_target(None), Ok(CardOpen::Hud));
    }

    /// A caller that says something else is refused, not guessed into a
    /// different window.
    #[test]
    fn an_unknown_target_is_refused() {
        assert!(card_open_target(Some("hud2")).is_err());
        assert!(card_open_target(Some("quickbar")).is_err());
    }
}

#[cfg(test)]
mod second_factor_tests {
    use super::*;

    #[test]
    fn a_base_or_a_token_change_asks_a_person() {
        assert!(
            !connection_change_needs_hello(false, false),
            "a port-only change cannot redirect a token"
        );
        assert!(
            connection_change_needs_hello(true, false),
            "repointing the base must ask"
        );
        assert!(
            connection_change_needs_hello(false, true),
            "changing the token must ask"
        );
        assert!(connection_change_needs_hello(true, true));
    }
}

#[cfg(test)]
mod surface_header_tests {
    use super::*;

    /// The owner's requirement of 2026-10-31: the desktop program says so, so
    /// Atlas can tailor its answers. The header itself is what the backend
    /// reads; `X-Jarvis-Client` is unchanged beside it.
    #[test]
    fn the_desktop_sends_its_surface_header() {
        let mut headers = reqwest::header::HeaderMap::new();
        insert_surface_header(&mut headers);
        assert_eq!(
            headers
                .get(JARVIS_SURFACE_HEADER)
                .and_then(|value| value.to_str().ok()),
            Some(JARVIS_SURFACE),
            "every desktop request must carry its surface"
        );
        assert_eq!(JARVIS_SURFACE_HEADER, "X-Jarvis-Surface");
        assert_eq!(JARVIS_SURFACE, "desktop");
        assert_eq!(
            headers
                .get("X-Jarvis-Client")
                .and_then(|value| value.to_str().ok()),
            None,
            "the surface helper adds only its own header"
        );
    }

    /// One place, and it is the function every desktop call already uses.
    #[test]
    fn the_one_headers_function_inserts_the_surface() {
        let source = include_str!("commands.rs");
        assert!(
            source.contains("pub fn jarvis_headers(app: &AppHandle)"),
            "jarvis_headers must still be the single headers builder"
        );
        assert!(
            source.contains("insert_surface_header(&mut headers);"),
            "jarvis_headers must insert the surface header"
        );
    }
}

// ==========================================================================
//   Wave 10 (2026-11-08): the wrong-answer sheet's body, without a network
// ==========================================================================
//
// The sheet's five reasons and its optional one-line correction reach the PC
// through the same `mark_answer` command every other mark uses. These tests
// hold the backward-compatible half (the old body, byte for byte) and the new
// half (the two fields, the five-value vocabulary and the 500-character bound)
// to the words the HUD and docs use.
#[cfg(test)]
mod wave10_mark_answer_tests {
    use super::*;

    const TURN: &str = "0123456789abcdef0123456789abcdef";

    #[test]
    fn a_plain_mark_is_exactly_the_old_body() {
        let got = mark_answer_body(TURN, "wrong", None, None, None).unwrap();
        assert_eq!(got, serde_json::json!({"turn_id": TURN, "mark": "wrong"}));
        // Taking a mark back and a Right mark are the same shape.
        assert_eq!(
            mark_answer_body(TURN, "none", None, None, None).unwrap(),
            serde_json::json!({"turn_id": TURN, "mark": "none"})
        );
        assert_eq!(
            mark_answer_body(TURN, "right", None, None, None).unwrap(),
            serde_json::json!({"turn_id": TURN, "mark": "right"})
        );
        // The optional conversation id is still there, and only when valid.
        let with_cid = mark_answer_body(TURN, "wrong", Some("conv-12345678"), None, None).unwrap();
        assert_eq!(with_cid["conversation_id"], "conv-12345678");
        let bad_cid = mark_answer_body(TURN, "wrong", Some("no"), None, None).unwrap();
        assert!(bad_cid.get("conversation_id").is_none());
    }

    #[test]
    fn the_sheet_body_carries_the_reason_and_correction() {
        let got = mark_answer_body(
            TURN,
            "wrong",
            None,
            Some("wrong_fact".to_string()),
            Some("  I run a 2060, not a 2080.  ".to_string()),
        )
        .unwrap();
        assert_eq!(got["reason"], "wrong_fact");
        // The line is trimmed; the PC bounds it again, this is not the only guard.
        assert_eq!(got["correction"], "I run a 2060, not a 2080.");
        assert_eq!(got.as_object().unwrap().len(), 4);
    }

    #[test]
    fn an_empty_reason_or_correction_is_sent_as_an_empty_string() {
        let got = mark_answer_body(
            TURN,
            "wrong",
            None,
            Some(String::new()),
            Some(String::new()),
        )
        .unwrap();
        assert_eq!(got["reason"], "");
        assert_eq!(got["correction"], "");
    }

    #[test]
    fn only_the_five_reasons_are_accepted() {
        for reason in MARK_REASONS {
            assert!(
                mark_answer_body(TURN, "wrong", None, Some(reason.to_string()), None).is_ok(),
                "{reason} was refused"
            );
        }
        for bad in ["wrong", "too long", "WRONG_FACT", "fact_wrong", "1"] {
            assert!(
                mark_answer_body(TURN, "wrong", None, Some(bad.to_string()), None).is_err(),
                "{bad} was accepted as a reason"
            );
        }
    }

    #[test]
    fn the_saved_mark_read_is_one_validated_id() {
        let base = "http://127.0.0.1:4719";
        assert_eq!(
            feedback_mark_path(base, TURN).unwrap(),
            format!("{base}/api/feedback/mark?turn_id={TURN}")
        );
        for bad in [
            "",
            "not-an-id",
            "0123456789abcdef0123456789abcde",
            "0123456789ABCDEF0123456789ABCDEF",
            "0123456789abcdef0123456789abcdef0",
            "0123456789abcdef0123456789abcde'",
        ] {
            assert!(
                feedback_mark_path(base, bad).is_err(),
                "{bad:?} was accepted as an id to read a mark for"
            );
        }
    }

    #[test]
    fn a_correction_over_500_characters_is_refused_before_the_pc_is_asked() {
        let max = "x".repeat(MARK_CORRECTION_MAX);
        assert!(mark_answer_body(TURN, "wrong", None, None, Some(max)).is_ok());
        let too_long = "x".repeat(MARK_CORRECTION_MAX + 1);
        assert!(mark_answer_body(TURN, "wrong", None, None, Some(too_long)).is_err());
        // Characters, not bytes: 300 two-byte characters are 300 characters.
        let unicode = "\u{e9}".repeat(MARK_CORRECTION_MAX);
        assert!(mark_answer_body(TURN, "wrong", None, None, Some(unicode)).is_ok());
    }
}

#[cfg(test)]
mod test_draft_tests {
    use super::*;

    const TURN: &str = "0123456789abcdef0123456789abcdef";

    #[test]
    fn a_draft_body_is_the_id_and_the_question_and_only_words_that_exist() {
        let body = test_draft_body(TURN, "  what is 2+2? ", None, Some("  ".into())).unwrap();
        assert_eq!(
            body,
            serde_json::json!({ "turn_id": TURN, "question": "what is 2+2?" })
        );
        let full = test_draft_body(TURN, "q", Some(" 5 ".into()), Some("4".into())).unwrap();
        assert_eq!(full["answer"], "5");
        assert_eq!(full["wanted"], "4");
    }

    #[test]
    fn a_bad_id_no_question_or_too_many_words_never_leaves_the_app() {
        assert!(test_draft_body("nope", "q", None, None).is_err());
        assert!(test_draft_body(TURN, "   ", None, None).is_err());
        let long = "x".repeat(TEST_DRAFT_MAX + 1);
        assert!(test_draft_body(TURN, &long, None, None).is_err());
        assert!(test_draft_body(TURN, "q", Some(long), None).is_err());
        assert!(test_draft_body(TURN, &"x".repeat(TEST_DRAFT_MAX), None, None).is_ok());
    }
}
