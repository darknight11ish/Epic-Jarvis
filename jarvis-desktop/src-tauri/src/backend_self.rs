//! The version handshake between this desktop build and the backend on this PC.
//!
//! The owner's ask of 2026-11-03: *"when i click update on the jarvis hud i
//! want it linked to the back end so both are always updated at the same
//! time"*. The update itself is `update.rs`'s `update_both` - backend half
//! first, this executable second - and the Settings card now presses that one
//! command instead of the desktop-only `install_update`. This module answers
//! the other half of the ask: after an update, and whenever Settings is open,
//! the two halves are READ BACK from both sides and the result is said in
//! words.
//!
//! # Where the two versions come from
//!
//! * This executable: `app.package_info().version`, the version the installer
//!   put there. The same number the tray row and the Updates card show.
//! * The backend: `GET /api/self`'s `backend.version` (the endpoint the F6
//!   interface introduces; `hud_proxy.rs`'s allowlist carries the same route so
//!   the HUD page can read it too). An older backend answers 404 - and that is
//!   itself the honest answer: a backend without `/api/self` predates what this
//!   build needs, so it is reported as OLDER, never as "fine".
//!
//! # The rules this file keeps
//!
//! * **Never "up to date" while the two differ.** [`SyncState::InSync`] is
//!   reachable only when both sides parse to the same version.
//! * **A different numbering scheme is not a sync claim.** If one side is
//!   `0.2.0` and the other is a date build id, the answer is
//!   [`SyncState::Different`] and the words say the two cannot be compared -
//!   never a made-up "in sync".
//! * **Unreachable is its own answer.** Nothing crashes, no window waits on
//!   this: the read has a short timeout and every failure maps to
//!   [`SyncState::Unreachable`] with the reason in words.
//! * **A newer backend is not an error.** It means the backend can do more
//!   than this desktop build knows about; the desktop must keep working (the
//!   route is additive), and the words say so.
//!
//! The pure part - parsing both versions and choosing the state and words -
//! is [`compare`] / [`words`], tested without a network or a window. The one
//! network read is [`read`], which goes through the same base/token helpers
//! every other backend call uses.

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Manager};

/// The endpoint this handshake reads. One spelling, also in
/// `hud_proxy.rs`'s allowlist so the HUD page may read the same route.
pub const SELF_PATH: &str = "/api/self";

/// The backend's cheap identity block alone (`jarvis_self_portrait.VERSION_PATH`).
/// The handshake reads THIS first (2026-12-01): `/api/self` builds the whole
/// portrait - settings, abilities, tools, plugins, stores - which measured
/// about 7 s on an empty config and longer on the owner's PC, so the 5-second
/// read timed out and a healthy backend was reported "unreachable" on the real
/// PC right after an update. `/api/self/version` answers the same
/// `version_block()` the portrait embeds, in milliseconds.
pub const VERSION_PATH: &str = "/api/self/version";

/// The older route's own timeout, used only when the backend has no
/// `/api/self/version` (a 404): it builds the whole portrait.
const SELF_TIMEOUT: std::time::Duration = std::time::Duration::from_secs(30);

/// How long the handshake read may take. Short on purpose: it is a sentence
/// on a card and a start-up line, not a gate on anything.
const TIMEOUT: std::time::Duration = std::time::Duration::from_secs(5);

/// Which half is ahead, as far as the two version strings can say.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "kebab-case")]
pub enum SyncState {
    /// Both sides name the same version.
    InSync,
    /// The backend is older than this desktop build (including a backend that
    /// has no `/api/self` at all).
    BackendOlder,
    /// The backend is newer than this desktop build.
    BackendNewer,
    /// Both answered, but the two strings are not one numbering scheme (or one
    /// of them has no version), so no sync claim can be made.
    Different,
    /// The backend answered, but without a version this build can read.
    Unavailable,
    /// Nothing was listening, or the read failed.
    Unreachable,
}

/// The answer the Settings card and the HUD's start-up line are drawn from.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct VersionSync {
    /// The version this executable is running.
    pub desktop: String,
    /// `backend.version`, when the backend answered with one.
    pub backend: Option<String>,
    pub state: SyncState,
    /// `true` while a backend half is being run on this PC by this app - the
    /// automatic finish at start-up, or an "Update everything" press. The
    /// Updates card draws its "finishing the backend half now" state from this
    /// rather than from the stale mismatch: a card opened DURING a run was
    /// reading the versions the run was in the middle of changing (the owner's
    /// 2026-11-21 report), and `update.rs` is the one place that knows a run is
    /// live. It is a fact about the process, not a promise: the versions either
    /// side of it are still whatever the read really found.
    pub running: bool,
    /// One plain sentence for the owner. Always says what is true of each half
    /// it knows about, and never says "up to date" unless it is.
    pub words: String,
}

/// A parsed numeric version: `0.2.0`, `v1.2`, `2026.11.03` -> its numbers.
/// `None` when the string is not one (a commit hash, a date with letters, an
/// empty string).
pub fn parse_version(raw: &str) -> Option<Vec<u64>> {
    let raw = raw.trim();
    let raw = raw
        .strip_prefix('v')
        .or_else(|| raw.strip_prefix('V'))
        .unwrap_or(raw);
    // The first whitespace-delimited word, so "0.2.0 (abc123)" still parses.
    let first = raw.split_whitespace().next()?;
    let core = first
        // A build suffix like `0.2.0-beta` or `0.2.0+abc`: compare the numeric
        // core only. A suffix says how a release was built, not when it came.
        .split(['-', '+'])
        .next()?;
    if core.is_empty() {
        return None;
    }
    let mut parts = Vec::new();
    for part in core.split('.') {
        if part.is_empty() || !part.bytes().all(|b| b.is_ascii_digit()) {
            return None;
        }
        parts.push(part.parse::<u64>().ok()?);
    }
    // A version is at least one number; `1` and `1.2` are both real versions.
    (!parts.is_empty()).then_some(parts)
}

/// Compares two versions numerically, treating `1` and `1.0` as the same.
fn order(a: &[u64], b: &[u64]) -> std::cmp::Ordering {
    let len = a.len().max(b.len());
    for i in 0..len {
        let x = a.get(i).copied().unwrap_or(0);
        let y = b.get(i).copied().unwrap_or(0);
        if x != y {
            return x.cmp(&y);
        }
    }
    std::cmp::Ordering::Equal
}

/// The state, given the two version strings and whether the backend answered
/// at all. Pure: every branch is testable.
pub fn state_for(desktop: &str, backend: Option<&str>, reachable: bool) -> SyncState {
    if !reachable {
        return SyncState::Unreachable;
    }
    let Some(backend) = backend.map(str::trim).filter(|b| !b.is_empty()) else {
        // It answered, and did not say a version this build can read.
        return SyncState::Unavailable;
    };
    let (Some(mine), Some(theirs)) = (parse_version(desktop), parse_version(backend)) else {
        return SyncState::Different;
    };
    match order(&mine, &theirs) {
        std::cmp::Ordering::Equal => SyncState::InSync,
        std::cmp::Ordering::Less => SyncState::BackendNewer,
        std::cmp::Ordering::Greater => SyncState::BackendOlder,
    }
}

/// The sentence for one state. Plain words, one line, what to do next.
pub fn words(desktop: &str, backend: Option<&str>, state: SyncState) -> String {
    let named = backend
        .map(str::trim)
        .filter(|b| !b.is_empty())
        .map(|b| format!("backend {b}"))
        .unwrap_or_else(|| "no version".to_string());
    match state {
        SyncState::InSync => format!("Jarvis Desktop {desktop} and the {named} - IN SYNC."),
        SyncState::BackendOlder => format!(
            "MISMATCH: the {named}, but this HUD expects {desktop}. The update runs both \
             halves - Jarvis finishes the backend half automatically after a desktop-only \
             update, so this usually clears on its own. If it does not, Finish the backend \
             update - Settings, then Updates, and press Update everything there (that one \
             press updates both halves)."
        ),
        SyncState::BackendNewer => format!(
            "The {named} is newer than Jarvis Desktop {desktop}, so the two halves are \
             out of step. If Settings, then Updates, offers a newer version, press Update \
             everything there to finish. Otherwise the next desktop release gets them in \
             step."
        ),
        SyncState::Different => format!(
            "Jarvis Desktop {desktop} and the {named} are different kinds of version, so \
             they cannot be compared. Check both in Settings, then Updates."
        ),
        SyncState::Unavailable => format!(
            "Jarvis Desktop {desktop}: the backend answered but did not report which version \
             it is. It may be older than this build. Run the backend update from Settings, \
             then Updates."
        ),
        SyncState::Unreachable => format!(
            "Jarvis Desktop {desktop}: backend unreachable, so the two versions cannot be \
             compared. Nothing was changed."
        ),
    }
}

/// The sentence while a backend half is being finished on this PC.
///
/// The owner's report of 2026-11-21: a MISMATCH line stayed on screen after the
/// backend half had finished, and a card opened during a run was reading the
/// versions the run was in the middle of changing. So a read taken WHILE the run
/// is live says what is happening - "Finishing the backend half now" - and names
/// the two versions it found, without pretending they are the final pair (the
/// run re-reads them when it ends).
pub fn finishing_words(desktop: &str, backend: Option<&str>) -> String {
    let named = backend
        .map(str::trim)
        .filter(|b| !b.is_empty())
        .map(|b| format!("the backend is {b}"))
        .unwrap_or_else(|| "the backend does not report its version".to_string());
    format!(
        "Finishing the backend half now - Jarvis Desktop {desktop} is installed and \
         {named}. The two versions are re-read when the run ends."
    )
}

/// The one sentence a [`VersionSync`] carries: the running line while a backend
/// half is really being run, the plain state sentence otherwise. Pure, so the
/// "a run in flight says so" rule is a test rather than a comment.
pub fn words_for(desktop: &str, backend: Option<&str>, state: SyncState, running: bool) -> String {
    if running && state == SyncState::BackendOlder {
        finishing_words(desktop, backend)
    } else {
        words(desktop, backend, state)
    }
}

/// The backend's own version, out of a `/api/self` answer. Tolerant of the
/// shape because the endpoint is being built beside this code: the contract
/// wraps a version OBJECT (`version.app_version`), with flat `version`/`app`
/// shapes accepted too so an older or plainer route still answers.
///
/// The object shape matters and is not a guess: the backend answers
/// `"version": version_block()` = `{app_version, app_version_source,
/// api_version, server, started_at, deploy{...}}`, so a plain `.as_str()` on
/// `/version` would find nothing and this handshake would call a healthy
/// backend "unavailable" (integration gap found by f6-docs, 2026-11-03).
pub fn backend_version(self_doc: &serde_json::Value) -> Option<String> {
    // The deployed app version first: that is the number a desktop release is
    // installed over and the one the Update click moves. `api_version` is the
    // route contract's own number and is deliberately NOT used here - it does
    // not change when the desktop half updates.
    for pointer in [
        "/version/app_version",
        // `/api/self/version` answers `version_block()` itself, flat.
        "/app_version",
        "/backend/version",
        "/version",
        "/app/version",
        "/hud_version",
    ] {
        if let Some(v) = self_doc.pointer(pointer).and_then(|v| v.as_str()) {
            if !v.trim().is_empty() {
                return Some(v.trim().to_string());
            }
        }
    }
    None
}

/// Reads `GET /api/self` and compares it with this executable.
///
/// Every failure is a [`VersionSync`] with words, not an error: the callers
/// draw a card line and a chat line, neither of which may fail because the
/// backend is down.
pub async fn read(app: &AppHandle) -> VersionSync {
    let desktop = app.package_info().version.to_string();
    let running = crate::update::backend_half_running();
    let Ok(base) = commands_base(app) else {
        return VersionSync {
            desktop: desktop.clone(),
            backend: None,
            state: SyncState::Unreachable,
            running,
            words: words_for(&desktop, None, SyncState::Unreachable, running),
        };
    };
    let client = match reqwest::Client::builder()
        .timeout(TIMEOUT)
        .connect_timeout(TIMEOUT)
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .build()
    {
        Ok(client) => client,
        Err(_) => {
            return VersionSync {
                desktop: desktop.clone(),
                backend: None,
                state: SyncState::Unreachable,
                running,
                words: words_for(&desktop, None, SyncState::Unreachable, running),
            }
        }
    };
    let headers = crate::commands::jarvis_headers(app).ok();
    let get = |path: &str, timeout: std::time::Duration| {
        let url = format!("{base}{path}");
        let request = client.get(&url).timeout(timeout);
        match &headers {
            Some(h) => request.headers(h.clone()),
            None => request,
        }
    };
    // The cheap route first; only a backend that does not have it (a 404)
    // is asked for the whole portrait, with the longer timeout that needs.
    let first = get(VERSION_PATH, TIMEOUT).send().await;
    let answer = match first {
        Ok(response) if response.status().as_u16() == 404 => {
            get(SELF_PATH, SELF_TIMEOUT).send().await
        }
        other => other,
    };
    // Why a read failed, in words (2026-12-01): on the owner's PC 0.2.545 still
    // said "backend unreachable" with the cheap route in place, and nothing
    // said whether it was a refusal, a timeout or no answer at all. The reason
    // is a status number or an error KIND - never a URL, header or token.
    let why: Option<String> = match &answer {
        Ok(response) if response.status().is_success() => None,
        Ok(response) if response.status().as_u16() == 404 => None,
        Ok(response) => Some(format!(
            "the backend answered HTTP {}",
            response.status().as_u16()
        )),
        Err(e) if e.is_timeout() => Some("the backend took too long to answer".to_string()),
        Err(e) if e.is_connect() => Some("nothing answered at the backend's address".to_string()),
        Err(_) => Some("the request failed before an answer came back".to_string()),
    };
    let (backend, reachable) = match answer {
        Ok(response) if response.status().is_success() => {
            match response.json::<serde_json::Value>().await {
                // It answered; the version may still be missing (an older
                // backend with a partial route), which is `Unavailable`.
                Ok(doc) => (backend_version(&doc), true),
                Err(_) => (None, true),
            }
        }
        // A 404 is an ANSWER: a backend without `/api/self` is older than this
        // build needs, and that is reported as such rather than as a network
        // problem. `reachable = true`, `backend = None` -> Unavailable... but
        // an older backend is the OLDER story, so pin it at the call site.
        Ok(response) if response.status().as_u16() == 404 => (Some(String::new()), true),
        Ok(_) | Err(_) => (None, false),
    };
    let state = state_for(&desktop, backend.as_deref(), reachable);
    // A 404 is not "unavailable": the backend predates the endpoint, so it IS
    // older than this HUD needs. The empty string above keeps `state_for`
    // honest for the other shapes; this branch is the one that knows more.
    let state = if reachable && backend.as_deref() == Some("") {
        SyncState::BackendOlder
    } else {
        state
    };
    let backend = backend.filter(|b| !b.is_empty());
    let mut words = words_for(&desktop, backend.as_deref(), state, running);
    if state == SyncState::Unreachable {
        if let Some(why) = why {
            words.push_str(&format!(" Reason: {why}."));
        }
    }
    VersionSync {
        words,
        desktop,
        backend,
        state,
        running,
    }
}

/// The command Settings calls: the version handshake, on demand, never an
/// update. It reads one route and writes nothing.
#[tauri::command]
pub async fn shell_version_sync(app: AppHandle) -> Result<VersionSync, String> {
    Ok(read(&app).await)
}

/// One read at start-up, so a desktop newer than its backend says so once, in
/// the HUD's own chat log, instead of pretending all is well.
///
/// Only the OLDER answer is spoken: "in sync" on every launch is noise, and a
/// backend that is down is already the page's own standing line.
///
/// **Since the owner's standing rule of 2026-11-20 21:12 PT** (*"when I update
/// Jarvis the HUD and backend should always update at the same time"*), the
/// OLDER answer is also where the backend half of a desktop-only update gets
/// finished: [`crate::update::finish_backend_if_desktop_ahead`] runs the SAME
/// backend update the "Update everything" press runs, at the default pace, and
/// says what it is doing and what happened. It is the owner's own update action
/// continuing - it raises no card, approves nothing and changes no setting - and
/// it tries once per mismatch, never when the two versions are equal or the
/// backend is newer. The handshake is still only a READ; this one continuation
/// lives in `update.rs`, where the rest of the update action lives.
pub fn spawn_startup_handshake(app: &AppHandle) {
    let handle = app.clone();
    tauri::async_runtime::spawn(async move {
        // Give the one stream a moment: its hello is the first real backend
        // contact, and a read that loses that race would say "unreachable"
        // about a backend that is merely still starting.
        tokio::time::sleep(std::time::Duration::from_secs(8)).await;
        let sync = read(&handle).await;
        crate::logfile::log(&format!(
            "[jarvis] version handshake: {} ({:?})",
            sync.words, sync.state
        ));
        if sync.state == SyncState::BackendOlder {
            crate::push_to_hud_main(
                &handle,
                "version",
                &VersionLine {
                    state: "older".to_string(),
                    words: sync.words.clone(),
                },
            );
        }
        // The card may be open already, and the state is worth having even if
        // no one asked: remember the last answer for the next Settings open.
        if let Some(state) = handle.try_state::<LastSync>() {
            if let Ok(mut slot) = state.0.lock() {
                *slot = Some(sync.clone());
            }
        }
        // The owner's standing rule: a desktop-only update finishes its backend
        // half automatically, once, right here. The same runner the button uses;
        // it says what it is doing and what happened, and a blocked attempt says
        // exactly why and claims nothing.
        crate::update::finish_backend_if_desktop_ahead(&handle, &sync).await;
    });
}

/// How often the two versions are read again while the app is running.
const WATCH_EVERY: std::time::Duration = std::time::Duration::from_secs(300);

/// Whether a half-done update should be said on the main screen. A backend
/// that is behind is always one. A backend that is AHEAD is one only when a
/// newer desktop version is really on offer - without that there is nothing to
/// press, and it is not a fault.
pub fn worth_saying(state: SyncState, newer_on_offer: bool) -> bool {
    match state {
        SyncState::BackendOlder => true,
        SyncState::BackendNewer => newer_on_offer,
        _ => false,
    }
}

/// Whether the phone and this PC are on the same Atlas, as the backend heard it
/// from the phone (`jarvis_match.py`, docs/JARVIS-API.md section 285).
pub const MATCH_PATH: &str = "/api/match";

/// The sentence to show from a `GET /api/match` answer; `None` when the two
/// agree, or the answer says nothing readable.
pub fn match_words(doc: &serde_json::Value) -> Option<String> {
    let words = doc.get("words")?.as_str()?.trim();
    (!words.is_empty()).then(|| words.to_string())
}

/// One read of `GET /api/match`. Any failure (including a backend too old to
/// have the route) is `None`: the handshake above already speaks about that.
async fn read_match(app: &AppHandle) -> Option<serde_json::Value> {
    let base = commands_base(app).ok()?;
    let headers = crate::commands::jarvis_headers(app).ok()?;
    let client = reqwest::Client::builder()
        .timeout(TIMEOUT)
        .connect_timeout(TIMEOUT)
        .no_proxy()
        .redirect(reqwest::redirect::Policy::none())
        .build()
        .ok()?;
    let response = client
        .get(format!("{base}{MATCH_PATH}"))
        .headers(headers)
        .send()
        .await
        .ok()?;
    if !response.status().is_success() {
        return None;
    }
    response.json::<serde_json::Value>().await.ok()
}

/// Keeps reading the two versions while the app runs. The start-up read alone
/// missed the case that happened (2026-12-25): the backend was updated from the
/// phone while this app stayed open. Reads only: it approves, starts and
/// installs nothing.
pub fn spawn_step_watch(app: &AppHandle) {
    let handle = app.clone();
    tauri::async_runtime::spawn(async move {
        let mut said = false;
        // The phone sentence last shown: a Windows notification the owner
        // closes stays closed until the sentence changes.
        let mut phone_said = None::<String>;
        loop {
            tokio::time::sleep(WATCH_EVERY).await;
            if let Some(doc) = read_match(&handle).await {
                let words = match_words(&doc);
                if let Some(words) = words.as_ref().filter(|w| phone_said.as_ref() != Some(*w)) {
                    crate::commands::notify(&handle, "Atlas versions don't match", words);
                    crate::push_to_hud_main(
                        &handle,
                        "notice",
                        &serde_json::json!({ "words": words }),
                    );
                }
                phone_said = words;
            }
            let sync = read(&handle).await;
            // A run in flight, or no answer, changes nothing on screen.
            if sync.running
                || !matches!(
                    sync.state,
                    SyncState::InSync | SyncState::BackendOlder | SyncState::BackendNewer
                )
            {
                continue;
            }
            // The release check is asked only when it decides something, and
            // `look` honours offline mode itself.
            let offered = sync.state == SyncState::BackendNewer
                && crate::update::check_on_start(&handle)
                && crate::update::look(&handle).await.available.is_some();
            let say = worth_saying(sync.state, offered);
            if say || (said && sync.state == SyncState::InSync) {
                crate::push_to_hud_main(
                    &handle,
                    "version",
                    &VersionLine {
                        state: if say { "out-of-step" } else { "ok" }.to_string(),
                        words: sync.words.clone(),
                    },
                );
                said = say;
            }
        }
    });
}

/// The last handshake this process ran. Settings may read it on open instead
/// of asking again on the same second as the start-up read.
#[derive(Default)]
pub struct LastSync(pub std::sync::Mutex<Option<VersionSync>>);

/// One line for the HUD's chat log, on the feed's `version` channel.
#[derive(Debug, Clone, Serialize)]
pub struct VersionLine {
    /// `older` - the only state spoken at start-up.
    pub state: String,
    pub words: String,
}

/// `commands::jarvis_base`, behind a `Result` so this module's failure path is
/// one shape. A refused base (a public bind address) is not reachable.
fn commands_base(app: &AppHandle) -> Result<String, String> {
    crate::commands::require_base_allowed(app)?;
    Ok(crate::commands::jarvis_base(app))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_phone_notice_is_said_only_when_there_are_words() {
        let older = serde_json::json!({"ok": true, "which": "phone_older", "words": "Update it."});
        assert_eq!(match_words(&older).as_deref(), Some("Update it."));
        let same = serde_json::json!({"ok": true, "which": "", "words": ""});
        assert_eq!(match_words(&same), None);
        assert_eq!(match_words(&serde_json::json!({"ok": true})), None);
    }

    #[test]
    fn ordinary_versions_parse_with_or_without_a_leading_v() {
        assert_eq!(parse_version("0.2.0"), Some(vec![0, 2, 0]));
        assert_eq!(parse_version("v0.2.0"), Some(vec![0, 2, 0]));
        assert_eq!(parse_version(" 1.2 "), Some(vec![1, 2]));
        assert_eq!(parse_version("2026.11.03"), Some(vec![2026, 11, 3]));
    }

    #[test]
    fn half_an_update_is_said_in_either_direction_but_only_when_it_can_be_acted_on() {
        assert!(worth_saying(SyncState::BackendOlder, false));
        assert!(worth_saying(SyncState::BackendNewer, true));
        assert!(!worth_saying(SyncState::BackendNewer, false));
        assert!(!worth_saying(SyncState::InSync, true));
        assert!(!worth_saying(SyncState::Unreachable, true));
    }

    #[test]
    fn a_build_suffix_does_not_change_the_ordering() {
        assert_eq!(parse_version("0.2.0-beta.1"), Some(vec![0, 2, 0]));
        assert_eq!(parse_version("0.2.0+abc123"), Some(vec![0, 2, 0]));
    }

    #[test]
    fn a_string_that_is_not_a_version_returns_none() {
        assert_eq!(parse_version(""), None);
        assert_eq!(parse_version("main"), None);
        assert_eq!(parse_version("abc.def"), None);
        assert_eq!(parse_version("0.2.x"), None);
    }

    #[test]
    fn the_two_versions_in_step_is_the_only_in_sync_case() {
        assert_eq!(state_for("0.2.0", Some("0.2.0"), true), SyncState::InSync);
        // `1` and `1.0` are the same release.
        assert_eq!(state_for("1", Some("1.0.0"), true), SyncState::InSync);
    }

    #[test]
    fn a_backend_on_a_lower_version_is_older() {
        assert_eq!(
            state_for("0.3.0", Some("0.2.9"), true),
            SyncState::BackendOlder
        );
        assert_eq!(
            state_for("2026.12.01", Some("2026.11.03"), true),
            SyncState::BackendOlder
        );
    }

    #[test]
    fn a_backend_ahead_of_this_build_is_newer_and_not_an_error() {
        assert_eq!(
            state_for("0.2.0", Some("0.3.0"), true),
            SyncState::BackendNewer
        );
    }

    #[test]
    fn two_numbering_schemes_are_different_and_never_in_sync() {
        assert_eq!(
            state_for("0.2.0", Some("release-main"), true),
            SyncState::Different
        );
        assert_eq!(
            state_for("main-build", Some("0.2.0"), true),
            SyncState::Different
        );
    }

    #[test]
    fn unreachable_and_no_version_are_their_own_answers() {
        assert_eq!(
            state_for("0.2.0", Some("0.2.0"), false),
            SyncState::Unreachable
        );
        assert_eq!(state_for("0.2.0", None, true), SyncState::Unavailable);
        assert_eq!(state_for("0.2.0", Some(""), true), SyncState::Unavailable);
    }

    #[test]
    fn only_the_in_sync_sentence_says_in_sync() {
        let states = [
            SyncState::InSync,
            SyncState::BackendOlder,
            SyncState::BackendNewer,
            SyncState::Different,
            SyncState::Unavailable,
            SyncState::Unreachable,
        ];
        for state in states {
            let sentence = words("0.2.0", Some("0.2.0"), state);
            assert!(!sentence.is_empty(), "{state:?}");
            let claims_sync = sentence.contains("IN SYNC");
            assert_eq!(
                claims_sync,
                state == SyncState::InSync,
                "{state:?}: {sentence}"
            );
            // The desktop's own version is always named, so a card can never
            // show a sentence that belongs to another build.
            assert!(sentence.contains("0.2.0"), "{state:?}: {sentence}");
        }
    }

    #[test]
    fn the_older_sentence_says_what_to_do() {
        let sentence = words("0.3.0", Some("0.2.9"), SyncState::BackendOlder);
        assert!(sentence.starts_with("MISMATCH"));
        assert!(sentence.contains("0.2.9"));
        assert!(sentence.contains("0.3.0"));
        // MEASURED 2026-11-20: this used to say "press Install" and the Updates
        // page has no Install button on that path - the backend half is updated
        // by "Update everything" (the desktop half's own button says Install).
        // The owner read the instruction and could not follow it.
        assert!(sentence.contains("Update everything"), "{sentence}");
        assert!(!sentence.contains("press Install"), "{sentence}");
        // The owner's standing rule of 2026-11-20 21:12 PT: the update moves
        // BOTH halves, and a desktop-only update now finishes the backend half
        // by itself - the MISMATCH sentence says both, so the card cannot read
        // as "only the backend moved".
        assert!(sentence.contains("both halves"), "{sentence}");
        assert!(
            sentence.contains("finishes the backend half automatically"),
            "{sentence}"
        );
        // ...and it still says the manual door for the case the automatic pass
        // could not finish (a stale program folder, a broken patcher, a lock).
        assert!(sentence.contains("Finish the backend update"), "{sentence}");
    }

    /// The three states rule 4 of the 2026-11-20 work names, as three different
    /// sentences: equal, backend behind (updating/finishing automatically), and
    /// backend newer (safe, the next desktop release gets them in step).
    #[test]
    fn the_three_version_states_say_three_different_things() {
        let in_sync = words("0.2.486", Some("0.2.486"), SyncState::InSync);
        assert!(in_sync.contains("IN SYNC"), "{in_sync}");
        assert!(in_sync.contains("Jarvis Desktop 0.2.486"), "{in_sync}");

        let behind = words("0.2.486", Some("0.2.484"), SyncState::BackendOlder);
        assert!(behind.contains("MISMATCH"), "{behind}");
        assert!(
            behind.contains("0.2.484") && behind.contains("0.2.486"),
            "{behind}"
        );
        assert!(behind.contains("Update everything"), "{behind}");
        assert!(
            behind.contains("finishes the backend half automatically"),
            "{behind}"
        );

        let newer = words("0.2.486", Some("0.2.490"), SyncState::BackendNewer);
        assert!(newer.contains("out of step"), "{newer}");
        assert!(newer.contains("next desktop release"), "{newer}");
        assert!(
            newer.contains("0.2.490") && newer.contains("0.2.486"),
            "{newer}"
        );
        // Never one state in another's clothes: the three sentences differ, and
        // only the equal one claims IN SYNC or asks for an update.
        assert_ne!(in_sync, behind);
        assert_ne!(in_sync, newer);
        assert_ne!(behind, newer);
        for (said, claims_sync) in [(&in_sync, true), (&behind, false), (&newer, false)] {
            assert_eq!(said.contains("IN SYNC"), claims_sync, "{said}");
        }
        assert!(!newer.contains("MISMATCH"), "{newer}");
    }

    #[test]
    fn the_backend_version_is_read_out_of_every_shape_this_code_can_meet() {
        // The REAL shape (f6-docs, 2026-11-03): `version` is the backend's
        // version BLOCK, an object, and the deployed app version lives in
        // `version.app_version`. Reading only strings at `/version` made a
        // healthy backend report "did not report which version it is".
        let real = serde_json::json!({
            "version": {
                "app_version": "0.2.320",
                "app_version_source": "deploy",
                "api_version": 3,
                "server": "jarvis_hud.py",
                "started_at": 1,
                "deploy": {"commit": "abc1234"}
            }
        });
        assert_eq!(backend_version(&real), Some("0.2.320".to_string()));
        // `/api/self/version` (2026-12-01): the same block, flat - the route
        // the handshake reads first because `/api/self` is slow to build.
        let flat = serde_json::json!({
            "app_version": "0.2.543",
            "app_version_source": "deploy",
            "api_version": 1,
            "server": "jarvis-hud"
        });
        assert_eq!(backend_version(&flat), Some("0.2.543".to_string()));
        let contract = serde_json::json!({"backend": {"version": "0.2.0", "started_at": 1}});
        assert_eq!(backend_version(&contract), Some("0.2.0".to_string()));
        assert_eq!(
            backend_version(&serde_json::json!({"version": "0.2.1"})),
            Some("0.2.1".to_string())
        );
        assert_eq!(
            backend_version(&serde_json::json!({"app": {"version": " v9.9 "}})),
            Some("v9.9".to_string())
        );
        assert_eq!(backend_version(&serde_json::json!({"backend": {}})), None);
        assert_eq!(
            backend_version(&serde_json::json!({"version": {"api_version": 3}})),
            None
        );
        assert_eq!(backend_version(&serde_json::json!("nonsense")), None);
    }

    /// The owner's 2026-11-21 report: a MISMATCH line stayed on screen while the
    /// backend half was being finished, and a card opened during a run read the
    /// versions that were changing underneath it. A read taken DURING the run
    /// says so instead; every other state keeps its own sentence.
    #[test]
    fn a_run_in_flight_says_finishing_the_backend_half_now_not_a_stale_mismatch() {
        let running = words_for("0.2.492", Some("0.2.491"), SyncState::BackendOlder, true);
        assert!(
            running
                .to_lowercase()
                .contains("finishing the backend half now"),
            "{running}"
        );
        assert!(
            running.contains("0.2.492") && running.contains("0.2.491"),
            "{running}"
        );
        // It is a sentence about what is happening NOW, not a claim about the
        // end: the run re-reads the two versions when it ends.
        assert!(running.contains("re-read when the run ends"), "{running}");
        assert!(!running.contains("MISMATCH"), "{running}");
        assert!(!running.contains("IN SYNC"), "{running}");

        // The same pair, read when no run is live, is the unchanged mismatch.
        let idle = words_for("0.2.492", Some("0.2.491"), SyncState::BackendOlder, false);
        assert!(idle.starts_with("MISMATCH"), "{idle}");
        assert!(!idle.contains("Finishing"), "{idle}");

        // A run flag never manufactures a sentence about a state that is not
        // being fixed: equal halves do not become "finishing", and a newer
        // backend is not being written by this app.
        for (state, backend, expected) in [
            (SyncState::InSync, Some("0.2.492"), "IN SYNC"),
            (
                SyncState::BackendNewer,
                Some("0.2.500"),
                "next desktop release",
            ),
        ] {
            let said = words_for("0.2.492", backend, state, true);
            assert_eq!(said, words("0.2.492", backend, state));
            assert!(said.contains(expected), "{said}");
            assert!(!said.contains("Finishing"), "{said}");
        }
    }

    #[test]
    fn the_real_shape_reads_back_as_a_decision_after_an_update() {
        // The owner's requirement, walked end to end without a network: after
        // the desktop half moved to 0.2.320 and the backend block reports the
        // same, the handshake says IN SYNC; one behind, it says MISMATCH and
        // what to do.
        let doc =
            |app: &str| serde_json::json!({"version": {"app_version": app, "api_version": 3}});
        let read = backend_version(&doc("0.2.320"));
        assert_eq!(
            state_for("0.2.320", read.as_deref(), true),
            SyncState::InSync
        );
        let behind = backend_version(&doc("0.2.310"));
        let state = state_for("0.2.320", behind.as_deref(), true);
        assert_eq!(state, SyncState::BackendOlder);
        let sentence = words("0.2.320", behind.as_deref(), state);
        assert!(sentence.starts_with("MISMATCH"), "{sentence}");
        assert!(sentence.contains("0.2.310"), "{sentence}");
        assert!(sentence.contains("0.2.320"), "{sentence}");
    }

    #[test]
    fn the_handshake_reads_the_cheap_version_route_first() {
        // 2026-12-01, the owner's PC right after an update: `/api/self`
        // builds the whole portrait and took longer than the 5-second read,
        // so a healthy backend was called "unreachable". The cheap route is
        // asked first; the full portrait only when it 404s.
        let src = include_str!("backend_self.rs");
        let read = &src[src.find("pub async fn read(").unwrap()..];
        let read = &read[..read.find("\n}\n").unwrap()];
        let cheap = read
            .find("get(VERSION_PATH, TIMEOUT)")
            .expect("cheap route read");
        let full = read
            .find("get(SELF_PATH, SELF_TIMEOUT)")
            .expect("fallback read");
        assert!(cheap < full, "the cheap route must be asked first");
        // 2026-12-01: an unreachable answer says WHY, in words, and never the URL.
        assert!(read.contains("Reason: {why}."));
        assert!(read.contains("e.is_timeout()") && read.contains("e.is_connect()"));
        assert!(!read.contains("Reason: {base}"));
        assert_eq!(VERSION_PATH, "/api/self/version");
        assert!(SELF_TIMEOUT > TIMEOUT);
    }
}
