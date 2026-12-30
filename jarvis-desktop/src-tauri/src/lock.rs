//! Windows Hello: the app lock, the check before an approval, and "Show" for
//! the Brain's private lists.
//!
//! The desktop half of the phone's fingerprint check
//! (`jarvis-client/.../ui/approval/BiometricGate.kt`). Windows Hello is
//! whatever this PC has - a Windows PIN, a fingerprint reader or a face
//! camera - asked through `UserConsentVerifier`, the same system prompt
//! Windows itself uses. It is **not** a second authorisation layer: the
//! pairing token is still what authorises every request. It only decides
//! whether the person at the keyboard gets to send one.
//!
//! ## The four settings (Settings, "Security")
//!
//! * **App lock** - off by default. On: opening the Atlas bar, the Brain,
//!   Settings or the HUD needs Windows Hello, and so does coming back to one
//!   of them after being away longer than "Lock again after" (straight away,
//!   1, 5 or 15 minutes; 1 minute by default). One of them left open on
//!   screen is hidden once that time is up ([`spawn_watch`]). The widget
//!   stays on the desktop, but while the lock is on its approval card shows
//!   only the notice's title, and its Approve opens the Atlas bar - behind
//!   the lock - instead of approving (`commands::answer_approval`,
//!   `open_approval_in_quickbar`; apps security audit M3, the owner's
//!   decision 2026-09-25). Deny still works from the widget, as on the phone.
//! * **Windows Hello for approvals** - "Risky only" (the default, and the
//!   phone's rule: [`is_risky`]) or "Every approval". There is no third
//!   value below "Risky only", so the type itself cannot express "never".
//!   Since the approval gap's step 1 (docs/APPROVAL-GAP-DESIGN.md) an
//!   up-to-date backend asks Windows Hello itself for a risky approval from
//!   this PC, and this app then leaves those to it ([`check_approval`]), so
//!   the owner is asked once. A PC with no Windows Hello refuses a risky
//!   approval whatever the settings say ([`NO_HELLO_NO_RISKY`]).
//! * **Windows Hello for memory lists and chat history** - off by default. On: the Brain's
//!   memory lists come back from [`crate::brain::brain_read`] with the
//!   entries taken out ([`redact_private`]) until Show passes Windows Hello,
//!   and so do its chat history list (`brain/history.rs`, which also will
//!   not open a conversation until then) and its "Saved automatically" list
//!   (`brain/auto_learn.rs`).
//!
//! The rules themselves - which approvals are risky, what counts as
//! loosening, what Windows' answers mean - are in `lock/rules.rs`, with no
//! Tauri in them, so their tests run anywhere.
//!
//! ## Where each decision is made
//!
//! Here, in Rust, before anything is sent - never in a page script. A page
//! can call `decide_approval` directly, skipping every button, and the check
//! still runs, because it is inside the command. The settings live in the
//! app's settings store, which no window can write: no capability grants the
//! store plugin, so the only way to change them is
//! [`set_security_settings`], which asks Windows Hello before anything is
//! loosened. Tightening is instant, and Deny is never held up by anything
//! here: refusing costs a retry, approving the wrong thing is what this is
//! for.

use std::collections::HashSet;
use std::sync::atomic::{AtomicBool, AtomicUsize, Ordering};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use tauri::{AppHandle, Manager, WebviewWindow, WindowEvent};

use crate::commands::SETTINGS_STORE;

mod pin;
mod rules;
pub use rules::*;
use rules::{
    approval_message, LOOSEN_MESSAGE, PIN_MESSAGE, PIN_NEEDS_HELLO, REVEAL_MESSAGE, UNLOCK_MESSAGE,
};

/// Where the four settings live in the settings store.
pub const STORE_KEY: &str = "security";

/// The settings as stored. Read every time rather than cached: the store
/// keeps its own copy in memory, and one source cannot disagree with itself.
pub fn current(app: &AppHandle) -> Security {
    use tauri_plugin_store::StoreExt;

    let read = app
        .store(SETTINGS_STORE)
        .map(|store| store.get(STORE_KEY))
        .map_err(|e| e.to_string());
    let last = *LAST_KNOWN.lock().unwrap_or_else(|p| p.into_inner());
    let (security, fell_back) = resolve_read(read.as_ref().map_err(|_| ()), last);
    if fell_back {
        // Plainly, once: the settings file could not be opened, so the last
        // state this run read is being kept - a lock does not quietly read
        // as OFF because a file was locked by another program for a moment.
        if !WARNED_UNREADABLE.swap(true, Ordering::SeqCst) {
            let why = read.err().unwrap_or_default();
            crate::crash_notes::record(
                "lock",
                "settings-unreadable",
                &format!(
                    "the settings file could not be opened ({why}), so App lock kept its last known state"
                ),
            );
        }
    } else {
        WARNED_UNREADABLE.store(false, Ordering::SeqCst);
        *LAST_KNOWN.lock().unwrap_or_else(|p| p.into_inner()) = Some(security);
    }
    security
}

/// What this run last read successfully. See [`current`].
static LAST_KNOWN: Mutex<Option<Security>> = Mutex::new(None);
/// So the "could not be read" note is written once per outage, not per call.
static WARNED_UNREADABLE: AtomicBool = AtomicBool::new(false);

/// The decision inside [`current`], pure so it can be tested: a store that
/// could not be read keeps the last known state (defaults only if nothing was
/// ever read); a store that read fine is trusted, a missing key meaning the
/// defaults. Returns the settings and whether it fell back.
fn resolve_read(
    read: Result<&Option<serde_json::Value>, ()>,
    last: Option<Security>,
) -> (Security, bool) {
    match read {
        Ok(Some(value)) => (parse_stored(value.clone()), false),
        Ok(None) => (Security::default(), false),
        Err(()) => (last.unwrap_or_default(), true),
    }
}

fn save(app: &AppHandle, security: &Security) -> Result<(), String> {
    use tauri_plugin_store::StoreExt;

    let store = app
        .store(SETTINGS_STORE)
        .map_err(|e| format!("the settings file could not be opened: {e}"))?;
    let value = serde_json::to_value(security)
        .map_err(|e| format!("the security settings could not be written: {e}"))?;
    store.set(STORE_KEY, value);
    store
        .save()
        .map_err(|e| format!("the security settings could not be saved: {e}"))
}

/// The windows the app lock covers.
///
/// The HUD joined on 2026-09-25 (apps security audit M3): it shows the
/// memory galaxy, what was recalled for each answer, and the conversation.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Covered {
    Quickbar,
    Brain,
    Settings,
    Hud,
    Stories,
}

impl Covered {
    /// Every covered window, for the checks that look at all of them.
    const ALL: [Covered; 5] = [
        Covered::Quickbar,
        Covered::Brain,
        Covered::Settings,
        Covered::Hud,
        Covered::Stories,
    ];

    fn from_label(label: &str) -> Option<Self> {
        // An extra chat window (2026-11-03) shows the SAME thing the HUD does -
        // the conversation, what was recalled for each answer, the memory
        // graph - so it is covered by the app lock exactly as the HUD is.
        // `Covered::Hud`'s label is the main HUD, which is the window the lock
        // shows through Windows Hello; a chat window is hidden by the same
        // sweep (see the hide loop in `spawn_watch`).
        if crate::chat_windows::is_chat_window(label) {
            return Some(Self::Hud);
        }
        match label {
            crate::QUICKBAR_LABEL => Some(Self::Quickbar),
            crate::windows::BRAIN_LABEL => Some(Self::Brain),
            crate::windows::SETTINGS_LABEL => Some(Self::Settings),
            crate::HUD_LABEL => Some(Self::Hud),
            crate::windows::STORIES_LABEL => Some(Self::Stories),
            _ => None,
        }
    }

    fn label(self) -> &'static str {
        match self {
            Self::Quickbar => crate::QUICKBAR_LABEL,
            Self::Brain => crate::windows::BRAIN_LABEL,
            Self::Settings => crate::windows::SETTINGS_LABEL,
            Self::Hud => crate::HUD_LABEL,
            Self::Stories => crate::windows::STORIES_LABEL,
        }
    }
}

/// Where [`Covered`] window to open is kept while the lock window is up.
type Pending = Option<(Covered, Option<String>)>;

/// Managed state. Nothing here is saved: a restart starts locked.
#[derive(Default)]
pub struct LockState {
    /// The last moment the owner was known to be using a covered window, or
    /// passed Windows Hello.
    last_seen: Mutex<Option<Instant>>,
    /// Covered windows that got focus while unlocked. Used for one thing
    /// only: whether a window's focus LOSS marks the moment the owner left.
    /// A window that got focus while locked is hidden at once and never
    /// enters this, so hiding it starts no "away" clock. Whether the owner is
    /// here now is asked of the windows themselves ([`covered_focused`]), so
    /// an entry left behind by a missed event cannot hold the lock open.
    present: Mutex<HashSet<&'static str>>,
    /// Show was pressed on the Brain and passed Windows Hello.
    revealed: AtomicBool,
    /// Prompts open that were asked for from inside a covered window. The
    /// prompt takes the focus and hands it back when it closes, and that
    /// hand-back can arrive before the answer does; a window getting its
    /// focus back from its own prompt is the owner coming back, not a
    /// stranger arriving. A prompt asked from anywhere else (the widget)
    /// does not count, or cancelling one would open whatever sat behind it.
    inside_prompts: AtomicUsize,
    /// One Windows Hello prompt at a time.
    prompt: tokio::sync::Mutex<()>,
    /// One settings change at a time, so a change cannot be decided against
    /// a value another change is replacing.
    writing: tokio::sync::Mutex<()>,
    /// The window the owner asked for while the Atlas PIN screen is up.
    pending: Mutex<Pending>,
    /// Wrong PINs in a row, and when the last one was (or when this run first
    /// looked, after a restart). Kept beside the stored count so a store that
    /// refuses the write cannot give unlimited tries. One try at a time.
    pin_tries: tokio::sync::Mutex<(u32, Option<Instant>)>,
}

impl LockState {
    fn touch(&self, now: Instant) {
        *self
            .last_seen
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner()) = Some(now);
    }

    fn last_seen(&self) -> Option<Instant> {
        *self
            .last_seen
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
    }

    fn present(&self) -> std::sync::MutexGuard<'_, HashSet<&'static str>> {
        self.present
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
    }

    /// The owner is here: they were seen within "Lock again after", or a
    /// covered window has focus right now.
    fn fresh(&self, app: &AppHandle, security: &Security, now: Instant) -> bool {
        within(self.last_seen(), security.relock(), now) || covered_focused(app)
    }
}

/// True when the Atlas bar, the Brain, Settings, the HUD, the Story desk or an
/// extra chat window has the keyboard focus. Asked of Windows through Tauri each time,
/// not remembered.
///
/// Two halves on purpose. The first asks [`Covered::ALL`] - the windows
/// this lock knows by name - exactly as it always has, so "the owner is here"
/// is still answered for the windows the security audit named. The second asks
/// about the extra chat windows (2026-11-03), which are the same page showing
/// the same conversation: `Covered::from_label` maps them to `Covered::Hud`,
/// and a focused one must hold the lock open exactly as a focused HUD does, or
/// reading a chat window while App lock is on would start the away-clock and
/// hide it. The lock is per SESSION, not per conversation - Windows Hello
/// unlocks every covered surface at once - so a chat window showing a
/// different conversation from the one the owner last read is not a separate
/// thing to protect: it can only be on screen after the same unlock, and
/// `chat_windows::open_for` refuses to put one up (or focus a hidden one)
/// while the lock is closed. A focused chat window therefore means the owner
/// is here, exactly as a focused HUD does.
fn covered_focused(app: &AppHandle) -> bool {
    let named = Covered::ALL
        .iter()
        .filter_map(|c| app.get_webview_window(c.label()))
        .any(|w| w.is_focused().unwrap_or(false));
    named
        || app.webview_windows().values().any(|w| {
            crate::chat_windows::is_chat_window(w.label()) && w.is_focused().unwrap_or(false)
        })
}

// ---------------------------------------------------------------------------
// Blocking screenshots while the app is locked (the owner's decision, 2026-10-11)
// ---------------------------------------------------------------------------
//
// The desktop half of the phone's `FLAG_SECURE`
// (`jarvis-client/.../data/Security.kt` `blockScreenCapture`), which the owner
// decided for the phone on 2026-09-25 and left undecided here. He said yes on
// 2026-10-11, so this is a decided feature - not a new switch: it follows App
// lock and "Windows Hello for memory lists and chat history", exactly as the
// phone's rule follows App lock and its own hide-lists setting.
//
// Which of the two settings can turn it on was a second decision, made on
// 2026-10-28: "Hide memory lists and chat history" ALONE blocks a capture, as
// the phone's rule does (privacy audit P-2; [`capture_blocked_from`]).
//
// Being honest about what this is worth, because it is easy to overstate:
//
// * It DOES keep Atlas's own windows out of a screen capture made through
//   Windows' own capture APIs (`PrintScreen`, Snipping Tool, the Game Bar, a
//   screen recorder, a screen share) on Windows 10 2004 and newer. Before that
//   build `WDA_EXCLUDEFROMCAPTURE` degrade to `WDA_MONITOR`, where the window
//   still shows - as a black rectangle - rather than leaving the picture. See
//   Microsoft's own page for `SetWindowDisplayAffinity`.
// * It does NOT stop a camera pointed at the screen. Microsoft says so in the
//   same paragraph: "unlike a security feature ... there is no guarantee".
// * It does NOT remove the window from a capture of the WHOLE desktop. On
//   Windows 11 the taskbar's own screenshot tool and most capture programs take
//   the screen as one picture; the exclusion generally still applies to that
//   picture, but the guarantee Microsoft gives is about the window's own
//   content, not about what sits around it. The doc line in
//   `docs/ARCHITECTURE.md` says this plainly rather than implying a wall.
// * It is not what makes the lock safe. The lock itself - hiding a window that
//   was left open, asking Windows Hello before showing one again - is what
//   protects the content. This only closes the cheapest way to copy it.
//
// Not Tauri's `set_content_protected`, which would be the obvious call, and
// `devices.rs` already records why in full: on Windows tao applies it by
// RECREATING the window, which closed Settings the moment a pairing succeeded
// (the owner's report, 2026-10-07). `SetWindowDisplayAffinity` is called
// directly instead - it changes an attribute of a window this app already
// owns, and rebuilds nothing, so the lock can never close a window under the
// owner.

/// The windows a capture is blocked on while the app is locked.
///
/// Every window this app can put Atlas's words in, by Tauri's own label. The
/// four App lock covers (`Covered`) hide themselves once the owner has been
/// away, so this list buys nothing for them in that state - but a window is
/// still on screen between the moment the owner leaves and the moment the
/// watch notices (up to [`WATCH_EVERY`]), and on a second monitor a Brain left
/// open can be photographed... captured, rather than read. Cheap to include,
/// and wrong to leave out. The rest are the windows that stay visible while
/// locked, which is the gap this feature closes.
///
/// `onboarding` is here for the same reason as the rest: it draws Atlas's
/// words, and a one-time window is not a licence to leak them.
///
/// The two badges (`live-badge`, `watch-badge`) are NOT here. They are the
/// small status marks for a Live session and "Watch with me", drawn over
/// whatever else is on screen; their words ("Atlas is watching") are the whole
/// point of them, and blocking them would hide the notice that Atlas is
/// listening or looking - the opposite of what this project wants.
pub const SNAPSHOT_LABELS: [&str; 10] = [
    crate::QUICKBAR_LABEL,
    crate::HUD_LABEL,
    crate::windows::WIDGET_LABEL,
    crate::windows::FLOATING_LABEL,
    crate::windows::BRAIN_LABEL,
    crate::windows::SETTINGS_LABEL,
    crate::windows::FACES_LABEL,
    crate::windows::FEATURES_LABEL,
    crate::windows::ONBOARDING_LABEL,
    crate::windows::STORIES_LABEL,
];

/// Whether a pairing code (or the pairing panel's four words) is on screen.
///
/// The pairing panel used to set the window attribute itself, which made two
/// features write the same attribute without knowing about each other: an
/// unlock [`sweep`] cleared it on every window, and the pairing code - still
/// valid for up to 600 s - became capturable (BUG-AUDIT-2026-10-24 RUST-1).
/// The pairing code is a reason inside [`capture_blocked`] now, so [`sweep`]
/// is the only writer again and one rule decides every window.
static PAIRING_CODE_SHOWN: AtomicBool = AtomicBool::new(false);

/// True while a pairing code or the pairing panel's four words are on screen.
pub fn pairing_code_shown() -> bool {
    PAIRING_CODE_SHOWN.load(Ordering::SeqCst)
}

/// Records that a pairing code is on screen (`on`) or has gone away.
///
/// This records the decision only: the caller follows it with [`sweep`], which
/// is what makes the windows match. `devices.rs` sets it before a code reaches
/// the page, and clears it once the session is inactive or cancelled.
pub fn set_pairing_code_shown(on: bool) {
    PAIRING_CODE_SHOWN.store(on, Ordering::SeqCst);
}

/// True when a screen capture of Atlas's windows must not show their content.
///
/// The rule, in one place: a pairing code is on screen, or the Brain's private
/// lists are hidden (the owner's decision of 2026-10-28: "Hide memory lists and
/// chat history" alone blocks a capture, exactly as the phone's rule does), or
/// App lock is on and the lock would ask for Windows Hello now. The settings
/// decide whether the block is allowed at all; the state decides whether it is
/// on. Unlocked, the owner is looking at those windows, so there is nothing to
/// keep from a capture they asked for themselves - the two states that do NOT
/// yield to that are the pairing code, which is a secret meant for someone
/// else's screen, and the hidden lists, whose whole promise is that their words
/// stay off other screens. Both are in [`capture_blocked_from`] below.
///
/// Deliberately not `current(app).app_lock` alone, which is the phone's shape:
/// the phone must set `FLAG_SECURE` from the setting because Android gives it
/// no "the owner has gone" moment it could react to. Here there is one, and
/// `app_locked` is already it - the same test that ends a Live session and
/// tells talk-to-type to stop listening. One notion of "locked", not a second.
///
/// This is the one rule [`sweep`] asks about every window - the pairing panel's
/// capture guard (`devices.rs`) is one of its reasons now, not a second writer
/// of the same attribute.
pub fn capture_blocked(app: &AppHandle) -> bool {
    // Nothing is hidden unless the owner turned the setting on (2026-12-03).
    current(app).hide_from_capture
        && capture_blocked_from(
            app_locked(app),
            &current(app),
            private_hidden(app),
            pairing_code_shown(),
        )
}

/// The decision inside [`capture_blocked`], pure so every case is testable
/// without a window or an app.
///
/// The pairing code is checked BEFORE the owner-is-here answer, and that is
/// the whole point: a code is shown so a phone can type it, so a screenshot of
/// it is the attack, and the owner standing in front of the screen does not
/// make it safe to capture.
///
/// The hidden lists are checked there too, and that is the owner's decision of
/// 2026-10-28 (privacy audit P-2): "Hide memory lists and chat history" is a
/// promise that those words stay off other screens, so with it on a capture is
/// blocked even while the owner is at the PC - the phone's rule needs no
/// "owner is here" exception either, and this is the same setting. The cost is
/// real and was chosen with it in view: while that setting is on, the state is
/// hidden unless a Show was passed and a covered window still has focus, so
/// desktop captures are blocked nearly all of the time. The alternative - the
/// old rule - made the setting unable to block a capture at all, because
/// `app_locked` is false whenever App lock is off (`app_locked` returns early
/// on `!security.app_lock`), so `owner_here` was always true and the answer
/// was always "not blocked". Every other reason to block still yields to the
/// owner being there.
fn capture_blocked_from(
    app_locked: bool,
    security: &Security,
    private_hidden: bool,
    pairing_shown: bool,
) -> bool {
    if pairing_shown {
        return true;
    }
    // Above the owner-is-here return on purpose: the show has ended, so the
    // lists are hidden even though the owner may be sitting right here.
    if private_hidden {
        return true;
    }
    let owner_here = !app_locked;
    if owner_here {
        // The owner is looking at their own screen. Nothing to keep from them.
        return false;
    }
    security.blocks_capture(owner_here)
}

/// Hides `window` from screen capture (`excluded`), or puts it back.
///
/// The one Win32 call. Nothing outside this module makes it: [`sweep`] is what
/// decides and applies the attribute for every window, so the App lock and the
/// pairing panel's capture guard (`devices.rs`) cannot fight over it. The
/// window must belong to this process and be top level - both true of every
/// window Tauri gives us here.
///
/// A refusal is logged once and otherwise ignored: the owner decided the lock
/// is worth having, and an older Windows that cannot exclude a window must not
/// turn that into a crash or a window that will not open. It is a cheap guard
/// against the easiest copy, not a wall (docs/ARCHITECTURE.md section 3).
pub fn set_affinity(window: &WebviewWindow, excluded: bool) {
    #[cfg(windows)]
    {
        use windows_sys::Win32::UI::WindowsAndMessaging::{
            SetWindowDisplayAffinity, WDA_EXCLUDEFROMCAPTURE, WDA_NONE,
        };
        let Ok(handle) = window.hwnd() else {
            eprintln!(
                "[jarvis] could not read {}'s handle for the capture block",
                window.label()
            );
            return;
        };
        // SAFETY: `handle` is this app's own window handle, read back from
        // Tauri. SetWindowDisplayAffinity only sets an attribute on it - unlike
        // Tauri's set_content_protected, it cannot rebuild the window.
        let ok = unsafe {
            SetWindowDisplayAffinity(
                handle.0 as _,
                if excluded {
                    WDA_EXCLUDEFROMCAPTURE
                } else {
                    WDA_NONE
                },
            )
        };
        if ok == 0 {
            let err = std::io::Error::last_os_error();
            crate::crash_notes::record(
                "lock",
                "capture-block-refused",
                &format!(
                    "Windows refused to keep {} out of screen capture ({err}), so it can be captured while the app is locked",
                    window.label()
                ),
            );
        }
    }
    #[cfg(not(windows))]
    {
        // No equivalent on the platforms this app is not shipped for.
        let _ = (window, excluded);
    }
}

/// What the last [`sweep`] did: the state it was asked for, and the windows it
/// is sure it reached. `None` until the first one.
///
/// [`sweep`] runs from the watch every five seconds for the whole life of the
/// app, so it asks Windows only when the answer has changed or when a window is
/// one it has never set (one built since the last look). Two small values,
/// rather than a call into `user32` per window per tick.
static SWEPT: Mutex<Option<(bool, HashSet<&'static str>)>> = Mutex::new(None);

/// Which windows still need [`set_affinity`] asked of them, returning them and
/// updating `reached` to say that they have now been done.
///
/// `reached` is the set `sweep` remembers between its ticks, so this is what
/// decides both halves of the feature: a window never set is set; every window
/// is set again when the answer has CHANGED - which is the "off" half, and the
/// one that would leave a screen uncapturable for good if it were missing. Pure
/// apart from the set it is handed, so both are testable without a window and
/// without an app.
fn to_set(
    excluded: bool,
    last: Option<bool>,
    reached: &mut HashSet<&'static str>,
    present: &[&'static str],
) -> Vec<&'static str> {
    let changed = last != Some(excluded);
    let mut set = Vec::new();
    // A window that is not there now may be built later, so it is forgotten:
    // when it appears, it is one we have never set.
    for label in SNAPSHOT_LABELS {
        if !present.contains(&label) {
            reached.remove(label);
        }
    }
    for label in present {
        if changed || !reached.contains(label) {
            reached.insert(label);
            set.push(*label);
        }
    }
    set
}

/// Puts every window in [`SNAPSHOT_LABELS`] into the state [`capture_blocked`]
/// asks for, right now.
///
/// Called when the lock turns on (the watch, [`spawn_watch`]), when it turns
/// off (the owner passing Windows Hello, [`start_unlock`]), when the security
/// settings change, once as a window is created - a window built while the
/// lock is on must not sit unprotected until the next tick - and when a
/// pairing code appears or goes away (`devices.rs`), which is the only thing
/// that puts the attribute on the Settings window for a pairing session.
pub fn sweep(app: &AppHandle) {
    let excluded = capture_blocked(app);
    let mut swept = SWEPT.lock().unwrap_or_else(|p| p.into_inner());
    let last = swept.as_ref().map(|(last, _)| *last);
    let mut reached = swept.take().map(|(_, reached)| reached).unwrap_or_default();
    let mut present: Vec<&'static str> = SNAPSHOT_LABELS
        .into_iter()
        .filter(|label| app.get_webview_window(label).is_some())
        .collect();
    // The extra chat windows draw the same words as the HUD, so a capture is
    // kept off them by the same sweep (2026-11-03). Their labels are a fixed
    // `&'static str` set (chat_windows.rs), which is what lets them join this
    // table without changing its type.
    present.extend(
        crate::chat_windows::CHAT_LABELS
            .into_iter()
            .filter(|label| app.get_webview_window(label).is_some()),
    );
    let set = to_set(excluded, last, &mut reached, &present);
    for label in set {
        if let Some(window) = app.get_webview_window(label) {
            // While it hangs about, the face is in no capture (hangout.rs).
            let hidden =
                label == crate::windows::FLOATING_LABEL && crate::hangout::hidden_from_captures();
            set_affinity(&window, excluded || hidden);
        }
    }
    *swept = Some((excluded, reached));
}

// ---------------------------------------------------------------------------
// Asking Windows Hello
// ---------------------------------------------------------------------------

/// Who asked: the window whose page pressed the button, or nothing (a hotkey,
/// the tray). The window is what the prompt is shown over.
struct Asker {
    label: Option<String>,
    hwnd: isize,
}

impl Asker {
    fn window(window: &WebviewWindow) -> Self {
        Self {
            label: Some(window.label().to_string()),
            hwnd: hwnd_of(window),
        }
    }

    /// Asked from the tray, which has no page of its own: the Atlas bar is
    /// created at startup, so it is always this app's window to show the
    /// system prompt over (the same fallback [`owner_for`] makes). `label`
    /// is `None` on purpose - the tray is not a covered window, so a
    /// confirmed answer here must not count as the owner having been inside
    /// one, and only a confirmation touches the lock ([`ask`]).
    fn tray(app: &AppHandle) -> Self {
        Self {
            label: None,
            hwnd: owner_for(app, Covered::Quickbar, None),
        }
    }
}

#[cfg(windows)]
fn hwnd_of(window: &WebviewWindow) -> isize {
    window.hwnd().map(|h| h.0 as isize).unwrap_or(0)
}

#[cfg(not(windows))]
fn hwnd_of(_window: &WebviewWindow) -> isize {
    0
}

/// The window a successful unlock must put back: the one the owner asked for.
///
/// The App lock covers a FAMILY of windows - the HUD and every extra chat
/// window are one `Covered::Hud`, because they show the same conversation and
/// the same recalled facts - so the category alone cannot say which window to
/// bring back. `target` is the clicked/labelled window; `None` means "the
/// category's own window", which is what a hotkey or a tray row that is
/// opening a window which does not exist yet asks for. The main HUD must never
/// steal a chat window's unlock (audit finding, 2026-11-03). An empty label is
/// no target, never a window called "".
fn unlock_target(which: Covered, target: Option<&str>) -> &str {
    match target {
        Some(label) if !label.is_empty() => label,
        _ => which.label(),
    }
}

/// The window the unlock prompt is shown over, when a hotkey or the tray
/// asked to open something: the window being unfolded when it exists, else the
/// category's own window, else the Atlas bar (created at startup, so it always
/// does). All are this app's own - the prompt belongs to this process, which is
/// the one the hotkey or the click just gave the right to come to the front.
fn owner_for(app: &AppHandle, which: Covered, target: Option<&str>) -> isize {
    app.get_webview_window(unlock_target(which, target))
        .or_else(|| app.get_webview_window(which.label()))
        .or_else(|| app.get_webview_window(crate::QUICKBAR_LABEL))
        .map_or(0, |w| hwnd_of(&w))
}

/// Shows one prompt, waiting for any other to finish first, and notes that
/// the owner was here when it confirms - or when it was asked from inside a
/// covered window, where they were already.
async fn ask(app: &AppHandle, asker: &Asker, message: String) -> Outcome {
    let state = app.state::<LockState>();
    let inside = asker
        .label
        .as_deref()
        .and_then(Covered::from_label)
        .is_some();
    let outcome = {
        let _one = state.prompt.lock().await;
        if inside {
            state.inside_prompts.fetch_add(1, Ordering::SeqCst);
        }
        run_check(asker.hwnd, message).await
    };
    if outcome == Outcome::Confirmed || inside {
        state.touch(Instant::now());
    }
    if inside {
        state.inside_prompts.fetch_sub(1, Ordering::SeqCst);
    }
    outcome
}

/// Runs the blocking check on a thread of its own, which it initialises for
/// COM itself rather than trusting a runtime worker's state.
async fn run_check(hwnd: isize, message: String) -> Outcome {
    let (tx, rx) = tokio::sync::oneshot::channel();
    std::thread::spawn(move || {
        let _ = tx.send(hello::verify(hwnd, &message));
    });
    rx.await.unwrap_or(Outcome::Failed)
}

/// What Settings shows about this PC's Windows Hello.
async fn hello_state() -> &'static str {
    let (tx, rx) = tokio::sync::oneshot::channel();
    std::thread::spawn(move || {
        let _ = tx.send(hello::availability());
    });
    match rx.await.unwrap_or(None) {
        None => "not-windows",
        Some(0) => "ready",
        Some(1 | 2) => "not-set-up",
        Some(3) => "blocked",
        Some(_) => "busy",
    }
}

#[cfg(windows)]
mod hello {
    use super::rules::{after_prompt, before_prompt, Attempt, RETRY_DELAY};
    use super::Outcome;
    use ::windows::core::{factory, HSTRING};
    use ::windows::Security::Credentials::UI::{
        UserConsentVerificationResult, UserConsentVerifier,
    };
    use ::windows::Win32::Foundation::HWND;
    use ::windows::Win32::System::Com::{CoInitializeEx, CoUninitialize, COINIT_MULTITHREADED};
    use ::windows::Win32::System::WinRT::IUserConsentVerifierInterop;
    use windows_future::IAsyncOperation;

    /// `UserConsentVerifierAvailability`, by value. `None` only when even
    /// asking failed.
    pub fn availability() -> Option<i32> {
        with_mta(|| {
            UserConsentVerifier::CheckAvailabilityAsync()
                .and_then(|op| op.get())
                .map(|a| a.0)
                .ok()
                // Asking failed: report "busy" (temporary), never "ready".
                .or(Some(4))
        })
    }

    /// At most two tries, and only for temporary failures: a person
    /// dismissing the prompt is an answer and is never asked again.
    pub fn verify(hwnd: isize, message: &str) -> Outcome {
        with_mta(|| {
            for attempt in 0..2 {
                if attempt > 0 {
                    std::thread::sleep(RETRY_DELAY);
                }
                let before =
                    match UserConsentVerifier::CheckAvailabilityAsync().and_then(|op| op.get()) {
                        Ok(a) => before_prompt(a.0),
                        Err(_) => Some(Attempt::Transient),
                    };
                let result = before.unwrap_or_else(|| prompt_once(hwnd, message));
                if let Attempt::Done(outcome) = result {
                    return outcome;
                }
                crate::logfile::log(&format!(
                    "[jarvis] Windows Hello was not available just now (attempt {})",
                    attempt + 1
                ));
            }
            Outcome::Failed
        })
    }

    fn prompt_once(hwnd: isize, message: &str) -> Attempt {
        let message = HSTRING::from(message);
        // The desktop-app form first: the prompt is owned by a real window,
        // so it comes up in front of it rather than behind. If Windows
        // refuses that form, the plain one - the prompt may then open behind
        // other windows, which is still better than no way to answer.
        let over_window =
            || -> ::windows::core::Result<IAsyncOperation<UserConsentVerificationResult>> {
                let interop = factory::<UserConsentVerifier, IUserConsentVerifierInterop>()?;
                // SAFETY: `hwnd` is one of this app's own window handles, read
                // from Tauri a moment ago; the call only reads it, and a window
                // that has since closed is reported as an error, not undefined
                // behaviour.
                unsafe { interop.RequestVerificationForWindowAsync(HWND(hwnd as *mut _), &message) }
            };
        let asked = || -> ::windows::core::Result<i32> {
            let op = match (hwnd != 0).then(over_window) {
                Some(Ok(op)) => op,
                Some(Err(err)) => {
                    crate::logfile::log(&format!(
                        "[jarvis] Windows Hello over a window was refused ({err}); asking without one"
                    ));
                    UserConsentVerifier::RequestVerificationAsync(&message)?
                }
                None => UserConsentVerifier::RequestVerificationAsync(&message)?,
            };
            Ok(op.get()?.0)
        };
        match asked() {
            Ok(code) => after_prompt(code),
            Err(err) => {
                crate::logfile::log(&format!("[jarvis] Windows Hello prompt failed: {err}"));
                Attempt::Transient
            }
        }
    }

    fn with_mta<T>(work: impl FnOnce() -> T) -> T {
        // SAFETY: this thread was spawned for this one check, so nothing else
        // on it has chosen an apartment; it is released below if it was set.
        let init = unsafe { CoInitializeEx(None, COINIT_MULTITHREADED) };
        let out = work();
        if init.is_ok() {
            // SAFETY: balances the successful CoInitializeEx above.
            unsafe { CoUninitialize() };
        }
        out
    }
}

/// Not Windows: this app is built for Windows only, and nothing here pretends
/// otherwise. There is no Windows Hello, so the check is "unavailable".
#[cfg(not(windows))]
mod hello {
    use super::Outcome;

    pub fn availability() -> Option<i32> {
        None
    }

    pub fn verify(_hwnd: isize, _message: &str) -> Outcome {
        Outcome::Unavailable
    }
}

// ---------------------------------------------------------------------------
// Approvals
// ---------------------------------------------------------------------------

/// What `decide_approval` does next, once [`check_approval`] has passed.
pub struct ApprovalSend {
    /// The backend may show its own Windows Hello prompt for this one
    /// (owner-check.patch), so the Approve may wait `wait` for its answer and
    /// the backend's prompt should be let to the front.
    pub backend_may_ask: bool,
    /// How long the Approve request may take.
    pub wait: Duration,
}

/// Holds an approval until Windows Hello says it is the owner, when the
/// settings say this one needs it. Called by `decide_approval` after its own
/// checks and before the request is built. Deny never comes here.
///
/// Since the approval gap's step 1 (docs/APPROVAL-GAP-DESIGN.md) the backend
/// asks Windows Hello itself for a risky approval made on this PC, when its
/// `/api/version` says `capabilities.owner_check: "backend"`. Then this app
/// does not ask as well - the owner is asked once, by the backend, whose
/// prompt names the card the same way - unless "Every approval" wants a
/// card the backend will not ask about ([`approval_needs_local_check`]).
/// Only when this app talks to the backend on this PC (loopback): the
/// backend asks only for approvals that come from this PC, so a desktop
/// pointed anywhere else keeps asking itself. An older backend: as before.
pub async fn check_approval(
    app: &AppHandle,
    window: &WebviewWindow,
    id: &str,
    short: Duration,
) -> Result<ApprovalSend, String> {
    let security = current(app);
    let item = app
        .state::<crate::stream::StreamState>()
        .pending()
        .into_iter()
        .find(|row| crate::stream::approval_id(row).as_deref() == Some(id));
    let backend_checks = crate::commands::backend_owner_check(app).await;
    let backend_asks = backend_checks && crate::commands::base_is_this_pc(app);
    if approval_needs_local_check(security.approvals, item.as_ref(), backend_asks) {
        let outcome = ask(app, &Asker::window(window), approval_message(item.as_ref())).await;
        approval_verdict(outcome, &security)?;
    }
    // A backend with the check asks for a risky card whenever the request
    // reaches it from this PC - also through this PC's own Tailscale
    // address, where this app asked as well - so the wait grows whenever it
    // might ask, not only when this app left the asking to it.
    let backend_may_ask = backend_checks && item.as_ref().is_none_or(is_risky);
    Ok(ApprovalSend {
        backend_may_ask,
        wait: approval_wait(short, backend_may_ask, item.as_ref()),
    })
}

/// Lets the backend's Windows Hello prompt come to the front, just before an
/// Approve it may ask about is sent. Windows gives the right to take the
/// front only to the program the owner is using - this one, since they just
/// pressed Approve - and this passes it on for the next window that asks. It
/// lasts until the owner next clicks or types; it lets a window come
/// forward, nothing more.
pub fn let_backend_prompt_forward() {
    #[cfg(windows)]
    {
        use windows_sys::Win32::UI::WindowsAndMessaging::{AllowSetForegroundWindow, ASFW_ANY};
        // SAFETY: a plain Win32 call with a constant argument; it reads and
        // writes nothing of ours.
        unsafe {
            AllowSetForegroundWindow(ASFW_ANY);
        }
    }
}

// ---------------------------------------------------------------------------
// The app lock
// ---------------------------------------------------------------------------

/// True when `which` may be shown now. Otherwise a Windows Hello check is
/// started (unless one is open) that shows it once the owner confirms, and
/// the caller must not show it.
pub fn may_open(app: &AppHandle, which: Covered) -> bool {
    let security = current(app);
    if !security.app_lock {
        return true;
    }
    let state = app.state::<LockState>();
    let now = Instant::now();
    if state.fresh(app, &security, now) {
        state.touch(now);
        return true;
    }
    start_unlock(app, which, None);
    false
}

/// True for a window the app lock covers.
pub(crate) fn covers(label: &str) -> bool {
    Covered::from_label(label).is_some()
}

/// [`may_open`] for ONE named window. The extra chat windows are `Covered::Hud`
/// but they are NOT the main HUD window, so a successful unlock has to bring
/// back the one the owner asked for - without the label the unlock opened the
/// main HUD and left the clicked chat window hidden (audit finding, 2026-11-03).
///
/// A label the lock does not cover is not a covered window, so there is nothing
/// to unlock: true, and the caller may show it.
pub fn may_open_window(app: &AppHandle, label: &str) -> bool {
    let Some(which) = Covered::from_label(label) else {
        return true;
    };
    let security = current(app);
    if !security.app_lock {
        return true;
    }
    let state = app.state::<LockState>();
    let now = Instant::now();
    if state.fresh(app, &security, now) {
        state.touch(now);
        return true;
    }
    start_unlock(app, which, Some(label.to_string()));
    false
}

/// [`may_open`]'s gate for a sensitive action that opens NO window - the
/// tray's "Update Atlas to <version>" row, which patches the live backend
/// (DEF-045). With App lock on and the owner away it asks Windows Hello with
/// the same words and the same fail-closed verdict as every other gate here,
/// and returns `Ok(())` only once the owner confirmed, so the caller does its
/// work after this returns. App lock off, or the owner still here: `Ok(())`
/// at once and no prompt, exactly as before the gate existed.
///
/// There is no window to open on success, which is why this cannot reuse
/// [`may_open`] itself: that one starts the prompt and then shows a covered
/// window, and the tray's row has nothing to show.
pub async fn require_unlocked(app: &AppHandle) -> Result<(), String> {
    let security = current(app);
    let state = app.state::<LockState>();
    let owner_here = state.fresh(app, &security, Instant::now());
    if !update_needs_unlock(security.app_lock, owner_here) {
        return Ok(());
    }
    let outcome = ask(app, &Asker::tray(app), UNLOCK_MESSAGE.to_string()).await;
    strict_verdict(outcome)
}

/// Asks Windows Hello for a change that can redirect or persist something
/// (the T slice, security audit F3): the same prompt Security settings and
/// Show already use, and the same fail-closed verdict - cancelled, not set up
/// or unable to show all refuse the change. Windows Hello only; the App lock's
/// own Hello prompt gates reaching Settings at all.
pub async fn require_hello(
    app: &AppHandle,
    window: &WebviewWindow,
    message: &str,
) -> Result<(), String> {
    let outcome = ask(app, &Asker::window(window), message.to_string()).await;
    strict_verdict(outcome)
}

/// Talk-to-type (talk_type.rs): true while App lock is on and the owner has
/// been away longer than "Lock again after" - the same test [`may_open`]
/// makes, but it starts no prompt (a prompt would take the keyboard focus
/// from the program the owner wants to type into) and does not count as the
/// owner being here. Talk-to-type then does not listen or type.
pub fn locked_now(app: &AppHandle) -> bool {
    let security = current(app);
    if !security.app_lock {
        return false;
    }
    let state = app.state::<LockState>();
    !state.fresh(app, &security, Instant::now())
}

// ---------------------------------------------------------------------------
// The Atlas PIN (lock/pin.rs)
// ---------------------------------------------------------------------------

/// The stored PIN record, or `None` for none, unreadable or damaged - every
/// one of which means "open with Windows Hello", so a broken store never locks
/// the owner out.
fn pin_record() -> Option<pin::PinRecord> {
    match crate::token_store::read_app_pin() {
        Ok(Some(stored)) => pin::parse(&stored),
        Ok(None) => None,
        Err(e) => {
            eprintln!("[jarvis] the Atlas PIN could not be read: {e}");
            None
        }
    }
}

fn write_pin(record: &pin::PinRecord) -> Result<(), String> {
    let stored = serde_json::to_string(record)
        .map_err(|e| format!("the PIN could not be written: {e}"))?;
    crate::token_store::write_app_pin(&stored).map_err(|e| format!("{e}"))
}

/// Unlock, and open whatever the owner was asking for.
fn finish_unlock(app: &AppHandle) {
    let state = app.state::<LockState>();
    state.touch(Instant::now());
    sweep(app);
    let pending = state.pending.lock().unwrap_or_else(|p| p.into_inner()).take();
    crate::windows::close_unlock(app);
    if let Some((which, target)) = pending {
        open_now(app, which, target.as_deref());
    }
}

/// The lock screen was closed without unlocking: the place a window was asked
/// to open at never happened.
fn forget_unlock(app: &AppHandle) {
    app.state::<LockState>()
        .pending
        .lock()
        .unwrap_or_else(|p| p.into_inner())
        .take();
    crate::windows::forget_pending_places();
}

/// What the lock screen starts with: whether a PIN is set, and how long is
/// still to wait after wrong tries.
#[tauri::command]
pub async fn get_unlock_state(app: AppHandle) -> serde_json::Value {
    let state = app.state::<LockState>();
    let mut tries = state.pin_tries.lock().await;
    let record = pin_record();
    let left = pin_wait(&mut tries, record.as_ref(), Instant::now());
    serde_json::json!({
        "pinSet": record.is_some(),
        "waitSecs": pin::wait_secs(left),
    })
}

/// The wait still to run, taking the stored count of wrong tries into account.
fn pin_wait(
    tries: &mut (u32, Option<Instant>),
    record: Option<&pin::PinRecord>,
    now: Instant,
) -> Duration {
    tries.0 = tries.0.max(record.map_or(0, |r| r.fails));
    if pin::wait_after(tries.0).is_zero() {
        return Duration::ZERO;
    }
    let since = *tries.1.get_or_insert(now);
    pin::wait_left(tries.0, since, now)
}

/// The lock screen's Unlock. Answers `ok`, and when not, what to say.
#[tauri::command]
pub async fn unlock_with_pin(app: AppHandle, pin: String) -> Result<serde_json::Value, String> {
    let state = app.state::<LockState>();
    let mut tries = state.pin_tries.lock().await;
    let Some(mut record) = pin_record() else {
        return Err("No Atlas PIN is set. Use Windows Hello.".to_string());
    };
    let left = pin_wait(&mut tries, Some(&record), Instant::now());
    if !left.is_zero() {
        return Ok(serde_json::json!({
            "ok": false,
            "waitSecs": pin::wait_secs(left),
            "message": format!("Too many wrong tries. Try again in {}.", pin::wait_words(left)),
        }));
    }
    // The slow hash runs off the async threads.
    let checking = record.clone();
    let right = tauri::async_runtime::spawn_blocking(move || pin::matches(&checking, &pin))
        .await
        .unwrap_or(false);
    if right {
        *tries = (0, None);
        record.fails = 0;
        if let Err(why) = write_pin(&record) {
            eprintln!("[jarvis] the wrong-try count was not cleared: {why}");
        }
        finish_unlock(&app);
        return Ok(serde_json::json!({ "ok": true, "waitSecs": 0, "message": "" }));
    }
    let fails = tries.0.saturating_add(1);
    *tries = (fails, Some(Instant::now()));
    record.fails = fails;
    if let Err(why) = write_pin(&record) {
        eprintln!("[jarvis] the wrong-try count was not saved: {why}");
    }
    let left = pin::wait_after(fails);
    Ok(serde_json::json!({
        "ok": false,
        "waitSecs": pin::wait_secs(left),
        "message": pin::wrong_words(fails, left),
    }))
}

/// The lock screen's "Use Windows Hello instead" - the way back from a
/// forgotten PIN, never held up by wrong tries.
#[tauri::command]
pub async fn unlock_with_hello(app: AppHandle, window: WebviewWindow) -> Result<(), String> {
    let outcome = ask(&app, &Asker::window(&window), UNLOCK_MESSAGE.to_string()).await;
    strict_verdict(outcome)?;
    finish_unlock(&app);
    Ok(())
}

/// Settings: set or change the Atlas PIN, and open Atlas with it from now on.
/// Always asks Windows Hello, and needs Windows Hello set up, because that is
/// the way back if the PIN is forgotten.
#[tauri::command]
pub async fn set_app_pin(
    app: AppHandle,
    window: WebviewWindow,
    pin: String,
) -> Result<Security, String> {
    if let Some(why) = pin::refuse(&pin) {
        return Err(why);
    }
    if !matches!(hello_state().await, "ready" | "busy") {
        return Err(PIN_NEEDS_HELLO.to_string());
    }
    let state = app.state::<LockState>();
    let _one = state.writing.lock().await;
    let outcome = ask(&app, &Asker::window(&window), PIN_MESSAGE.to_string()).await;
    strict_verdict(outcome)?;
    let mut salt = [0u8; pin::SALT_BYTES];
    getrandom::getrandom(&mut salt).map_err(|e| format!("Windows gave no random numbers: {e}"))?;
    let record = tauri::async_runtime::spawn_blocking(move || pin::record(&pin, &salt, pin::ROUNDS))
        .await
        .map_err(|e| format!("the PIN could not be set: {e}"))?;
    write_pin(&record)?;
    *state.pin_tries.lock().await = (0, None);
    let mut settings = current(&app);
    settings.unlock_with = UnlockWith::Pin;
    save(&app, &settings)?;
    state.touch(Instant::now());
    sweep(&app);
    crate::emit_all(&app, crate::events::SECURITY_CHANGED, settings);
    Ok(settings)
}

fn start_unlock(app: &AppHandle, which: Covered, target: Option<String>) {
    let app = app.clone();
    tauri::async_runtime::spawn(async move {
        let state = app.state::<LockState>();
        // The Atlas PIN screen, when the PIN is chosen and there is one to
        // check. Anything wrong with either falls through to Windows Hello.
        if current(&app).unlock_with == UnlockWith::Pin && pin_record().is_some() {
            *state.pending.lock().unwrap_or_else(|p| p.into_inner()) =
                Some((which, target.clone()));
            match crate::windows::show_unlock(&app) {
                Ok(()) => return,
                Err(why) => eprintln!("[jarvis] the lock screen would not open: {why}"),
            }
        }
        // A second Alt+Space while the prompt is up does not stack a second
        // prompt behind it.
        let Ok(one) = state.prompt.try_lock() else {
            return;
        };
        let outcome = run_check(
            owner_for(&app, which, target.as_deref()),
            UNLOCK_MESSAGE.to_string(),
        )
        .await;
        drop(one);
        match strict_verdict(outcome) {
            Ok(()) => {
                state.touch(Instant::now());
                // The owner is back and has just proved it, so the windows stop
                // being hidden from capture. `touch` above is what
                // `capture_blocked` reads, so this is the unlock half.
                sweep(&app);
                open_now(&app, which, target.as_deref());
            }
            // Dismissed: the owner's own answer, nothing to say - but the
            // place this window was asked to open at never happened, and a
            // later plain entry must not jump there (Batch C audit, 2026-10-28).
            Err(_) if outcome == Outcome::Cancelled => {
                crate::windows::forget_pending_places();
            }
            Err(why) => {
                crate::windows::forget_pending_places();
                crate::commands::notify(&app, "Atlas is locked", &format!("{why}."));
            }
        }
    });
}

fn open_now(app: &AppHandle, which: Covered, target: Option<&str>) {
    let wanted = unlock_target(which, target);
    // The window the owner asked for comes back. A chat window is a covered
    // `Hud` but is NOT the main HUD window: the match below shows the category's
    // own window, so a chat window's unlock used to put the main HUD in front
    // and leave the clicked window hidden (audit finding, 2026-11-03).
    if wanted != which.label() {
        if let Some(window) = app.get_webview_window(wanted) {
            let shown = window
                .show()
                .and_then(|()| window.unminimize())
                .and_then(|()| window.set_focus());
            if let Err(err) = shown {
                eprintln!("[jarvis] unlocked, but {wanted} would not open: {err}");
            }
            return;
        }
        // No such window any more (closed between the click and the answer):
        // fall through to the category's own window rather than showing
        // nothing at all.
    }
    let shown = match which {
        Covered::Quickbar => crate::windows::show_quickbar_unlocked(app).map(|()| {
            crate::emit_quickbar(app, crate::events::FOCUS_INPUT, ());
        }),
        Covered::Brain => crate::windows::show_brain_unlocked(app),
        Covered::Settings => crate::windows::show_settings_unlocked(app),
        Covered::Hud => crate::windows::show_hud_unlocked(app),
        Covered::Stories => crate::windows::show_stories_unlocked(app),
    };
    if let Err(err) = shown {
        eprintln!(
            "[jarvis] unlocked, but {} would not open: {err}",
            unlock_target(which, target)
        );
    }
}

#[cfg(test)]
mod unlock_target_tests {
    use super::*;

    /// A successful unlock shows the window the owner asked for, and the
    /// category's own window when no label travelled with the request.
    #[test]
    fn a_successful_unlock_shows_the_window_that_asked_for_it() {
        assert_eq!(unlock_target(Covered::Hud, Some("chat-3")), "chat-3");
        assert_eq!(unlock_target(Covered::Hud, None), crate::HUD_LABEL);
        assert_eq!(
            unlock_target(Covered::Brain, Some(crate::windows::BRAIN_LABEL)),
            crate::windows::BRAIN_LABEL
        );
        // An empty label is "no target", never a window called "".
        assert_eq!(unlock_target(Covered::Hud, Some("")), crate::HUD_LABEL);
    }

    /// The gap this closes was a LOST LABEL, not a wrong comparison: the click
    /// handler and `may_open_window` have to pass the window's label through
    /// `start_unlock` to `open_now`, and no pure test can open a window to
    /// prove it. So the wiring is pinned in the source, the same pattern as
    /// `the_window_probe_is_the_only_test_the_opt_out_guards` above.
    #[test]
    fn the_unlock_path_keeps_the_clicked_label_end_to_end() {
        let src = include_str!("lock.rs");
        let body = fn_body(src, "pub fn on_window_event(");
        assert!(
            body.contains("start_unlock(app, which, Some(window.label().to_string()))"),
            "a clicked chat window's label is lost before the unlock starts"
        );
        let body = fn_body(src, "pub fn may_open_window(");
        assert!(
            body.contains("start_unlock(app, which, Some(label.to_string()))"),
            "a named window's label is lost before the unlock starts"
        );
        let body = fn_body(src, "fn open_now(");
        assert!(
            body.contains("app.get_webview_window(wanted)"),
            "the unlock still opens the category's window, not the clicked one"
        );
        let wanted = body
            .find("let wanted = unlock_target(which, target);")
            .expect("open_now no longer resolves the asked-for window");
        let main_hud = body
            .find("Covered::Hud => crate::windows::show_hud_unlocked(app)")
            .expect("the main HUD path is gone");
        assert!(
            wanted < main_hud,
            "the main HUD path is reached before the asked-for window is tried"
        );
    }

    /// One function's body, off its own source text, for the two pins above.
    fn fn_body<'a>(src: &'a str, name: &str) -> &'a str {
        let at = src
            .find(name)
            .unwrap_or_else(|| panic!("{name} is gone from lock.rs"));
        let rest = &src[at..];
        let end = rest
            .find("\n}\n")
            .expect("the function has no closing line");
        &rest[..end]
    }
}

/// Every window's focus changes, from the app-wide handler in lib.rs.
///
/// A covered window that gains focus after the owner has been away longer
/// than "Lock again after" is hidden at once and asks Windows Hello - the
/// Brain left open behind a browser is not a way around the lock. The same
/// moment ends a Show on the Brain's private lists.
pub fn on_window_event(window: &tauri::Window, event: &WindowEvent) {
    if window.label() == crate::windows::UNLOCK_LABEL {
        if matches!(event, WindowEvent::Destroyed) {
            forget_unlock(window.app_handle());
        }
        return;
    }
    let Some(which) = Covered::from_label(window.label()) else {
        return;
    };
    let app = window.app_handle();
    let state = app.state::<LockState>();
    match event {
        WindowEvent::Focused(true) => {
            let security = current(app);
            let now = Instant::now();
            // Not `fresh`: that asks which window has focus, and the answer
            // here is this one - the window being judged.
            let back_from_own_prompt = state.inside_prompts.load(Ordering::SeqCst) > 0;
            if !back_from_own_prompt && !within(state.last_seen(), security.relock(), now) {
                if state.revealed.swap(false, Ordering::SeqCst) {
                    emit_private_hidden(app);
                }
                if security.app_lock {
                    let _ = window.hide();
                    // The clicked window's own label travels with the unlock,
                    // so a chat window comes back instead of the main HUD.
                    start_unlock(app, which, Some(window.label().to_string()));
                    return;
                }
            }
            state.present().insert(which.label());
            state.touch(now);
        }
        WindowEvent::Focused(false) => {
            // Only a window that was in use while unlocked marks the moment
            // the owner left. One hidden by the lock above never entered
            // `present`, so its focus loss starts no "away" clock.
            if state.present().remove(which.label()) {
                state.touch(Instant::now());
            }
        }
        WindowEvent::Destroyed => {
            state.present().remove(which.label());
            if which == Covered::Brain {
                state.revealed.store(false, Ordering::SeqCst);
            }
        }
        _ => {}
    }
}

/// True when App lock is on and would ask Windows Hello before showing a
/// Atlas window now - the owner has been away longer than "Lock again
/// after" and no Atlas window has focus. Atlas Live on this PC ends then,
/// and cannot start (live.rs): someone else at the PC must not be able to
/// talk to Atlas through a session the owner left running. Asks nothing.
pub fn app_locked(app: &AppHandle) -> bool {
    let security = current(app);
    if !security.app_lock {
        return false;
    }
    let state = app.state::<LockState>();
    state.inside_prompts.load(Ordering::SeqCst) == 0 && !state.fresh(app, &security, Instant::now())
}

/// How often [`spawn_watch`] looks. "Lock again after" is honoured to within
/// this much.
const WATCH_EVERY: Duration = Duration::from_secs(5);

/// Locks what was left on screen. Started once, from `setup`.
///
/// The focus check in [`on_window_event`] catches someone clicking an Atlas
/// window after the owner left - but a Brain or Settings window left open and
/// visible on a second screen can be READ without being clicked. So every few
/// seconds: when the owner has been away longer than "Lock again after", the
/// Atlas bar, the Brain, Settings, the HUD and the Story desk are hidden (App lock on), and a Show
/// on the Brain's memory lists ends (private answers on). Opening one again
/// asks Windows Hello, as ever.
pub fn spawn_watch(app: AppHandle) {
    tauri::async_runtime::spawn(async move {
        loop {
            tokio::time::sleep(WATCH_EVERY).await;
            let security = current(&app);
            // Before the two `continue`s below, not after. This is the one
            // place that runs whether the lock is on or off, so it is where
            // the capture block turns on as the owner leaves and off as they
            // come back - including the case where App lock has just been
            // switched off in Settings while this loop was asleep. It writes
            // to the windows only when the answer has changed, so the usual
            // tick does no more than a boolean per window.
            sweep(&app);
            if !security.app_lock && !security.private_answers {
                continue;
            }
            let state = app.state::<LockState>();
            if state.inside_prompts.load(Ordering::SeqCst) > 0
                || state.fresh(&app, &security, Instant::now())
            {
                continue;
            }
            if state.revealed.swap(false, Ordering::SeqCst) {
                emit_private_hidden(&app);
            }
            if security.app_lock {
                for which in Covered::ALL {
                    if let Some(window) = app.get_webview_window(which.label()) {
                        if window.is_visible().unwrap_or(false) {
                            let _ = window.hide();
                        }
                    }
                }
                // The extra chat windows hold the same conversation text as
                // the HUD, so a locked PC hides them by the same rule
                // (2026-11-03). They are a fixed label set for exactly this.
                for label in crate::chat_windows::CHAT_LABELS {
                    if let Some(window) = app.get_webview_window(label) {
                        if window.is_visible().unwrap_or(false) {
                            let _ = window.hide();
                        }
                    }
                }
            }
        }
    });
}

/// Tells every window that the private lists are hidden again.
///
/// ONE broadcast, not a list of labels. It used to be two `emit_to` calls
/// (the Brain and the Atlas bar), and that is what let privacy audit P-1
/// happen: the HUD's memory graph holds the owner's saved fact sentences and
/// the names of the people in them, the reveal that let it read them
/// unredacted ends, and this event is the only thing that can say so - but the
/// HUD was never taught to listen, and nothing in the file it would have to
/// edit said that it needed to. The state cannot be read back either:
/// `get_lock_flags` answers with the two SETTINGS, not with "the reveal has
/// ended", so no poll can substitute.
///
/// The old two-label list is not what caused P-1 on its own: in Tauri 2 a
/// page's global `listen()` registers with the target `Any`, and
/// `match_any_or_filter` lets an `Any` listener through every filter, so
/// `emit_to` one window reaches a global listener in any other (see
/// [`crate::emit_all`]'s own comment, which records that). But a rule that
/// puts the one event which makes a window forget the owner's names behind
/// that subtlety is a rule nobody can read off the call - and a window added
/// tomorrow is covered by construction only if the call is a broadcast. So it
/// is one.
///
/// The event carries no payload, so a window that holds no
/// `core:event:allow-listen` (the Faces and first-run windows) loses nothing by
/// not hearing it.
fn emit_private_hidden(app: &AppHandle) {
    // A tag-suggestion card already on screen loses its chat title now.
    crate::stream::rebroadcast_pending(app);
    crate::emit_all(app, crate::events::PRIVATE_HIDDEN, ());
}

// ---------------------------------------------------------------------------
// Private answers
// ---------------------------------------------------------------------------

/// True while the Brain's private lists must come back without their entries.
pub fn private_hidden(app: &AppHandle) -> bool {
    let security = current(app);
    if !security.private_answers {
        return false;
    }
    let state = app.state::<LockState>();
    if !state.revealed.load(Ordering::SeqCst) {
        return true;
    }
    if state.fresh(app, &security, Instant::now()) {
        return false;
    }
    state.revealed.store(false, Ordering::SeqCst);
    true
}

/// For the commands that hand the facts out in another shape (the "as of"
/// view, the export): refused while the lists are hidden.
pub fn require_private_shown(app: &AppHandle) -> Result<(), String> {
    if private_hidden(app) {
        Err(PRIVATE_STILL_HIDDEN.to_string())
    } else {
        Ok(())
    }
}

/// The Brain's Show button. Only the Brain holds this command.
#[tauri::command]
pub async fn reveal_private_answers(app: AppHandle, window: WebviewWindow) -> Result<bool, String> {
    if !current(&app).private_answers {
        return Ok(true);
    }
    let outcome = ask(&app, &Asker::window(&window), REVEAL_MESSAGE.to_string()).await;
    strict_verdict(outcome)?;
    app.state::<LockState>()
        .revealed
        .store(true, Ordering::SeqCst);
    Ok(true)
}

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------

/// The settings, whether this PC has Windows Hello to back them, and whether
/// an Atlas PIN is set.
#[tauri::command]
pub async fn get_security_settings(app: AppHandle) -> serde_json::Value {
    serde_json::json!({
        "settings": current(&app),
        "hello": hello_state().await,
        "pinSet": pin_record().is_some(),
    })
}

/// Changes the settings. Loosening anything asks Windows Hello first;
/// tightening is instant, but a lock cannot be turned on when this PC has no
/// Windows Hello to unlock it with. Returns what is now stored.
#[tauri::command]
pub async fn set_security_settings(
    app: AppHandle,
    window: WebviewWindow,
    settings: Security,
) -> Result<Security, String> {
    apply_settings(app, Asker::window(&window), settings).await
}

/// "Hide Atlas from screen capture", asked for in chat: acted on when a
/// fast-path answer's `X-Jarvis-Route` says `screen_hiding`. It takes the same
/// road as the switch in Settings, so turning it off asks Windows Hello.
pub fn apply_screen_hiding_from_route(header: &str, app: &AppHandle) {
    let Some(on) = screen_hiding_from_route(header) else {
        return;
    };
    let app = app.clone();
    tauri::async_runtime::spawn(async move {
        let mut settings = current(&app);
        settings.hide_from_capture = on;
        let asker = Asker::tray(&app);
        if let Err(why) = apply_settings(app, asker, settings).await {
            eprintln!("[jarvis] screen hiding not changed from chat: {why}");
        }
    });
}

fn screen_hiding_from_route(header: &str) -> Option<bool> {
    let route: serde_json::Value = serde_json::from_str(header).ok()?;
    if route.get("quick")?.as_str()? != "screen_hiding" {
        return None;
    }
    route.get("screen_hiding")?.as_bool()
}

#[cfg(test)]
mod screen_hiding_route_tests {
    use super::screen_hiding_from_route as read;

    #[test]
    fn only_the_quick_answer_that_names_it_counts() {
        assert_eq!(
            read(r#"{"quick":"screen_hiding","screen_hiding":true}"#),
            Some(true)
        );
        assert_eq!(read(r#"{"screen_hiding":true}"#), None);
        assert_eq!(
            read(r#"{"quick":"screen_hiding","screen_hiding":"yes"}"#),
            None
        );
    }
}

async fn apply_settings(
    app: AppHandle,
    asker: Asker,
    settings: Security,
) -> Result<Security, String> {
    settings.validate()?;
    let state = app.state::<LockState>();
    let _one = state.writing.lock().await;
    let old = current(&app);
    if settings == old {
        return Ok(old);
    }
    if settings.unlock_with == UnlockWith::Pin
        && old.unlock_with != UnlockWith::Pin
        && pin_record().is_none()
    {
        return Err("Set an Atlas PIN first.".to_string());
    }
    if adds_lock(&old, &settings) && !matches!(hello_state().await, "ready" | "busy") {
        return Err(TURN_ON_NEEDS_HELLO.to_string());
    }
    if change_needs_hello(&old, &settings) {
        let outcome = ask(&app, &asker, LOOSEN_MESSAGE.to_string()).await;
        strict_verdict(outcome)?;
    }
    save(&app, &settings)?;
    if old.unlock_with == UnlockWith::Pin && settings.unlock_with == UnlockWith::Hello {
        // Nothing opens with it any more, so it is not kept.
        if let Err(why) = crate::token_store::delete_app_pin() {
            eprintln!("[jarvis] the old Atlas PIN was not removed: {why}");
        }
    }
    if old.private_answers != settings.private_answers {
        state.revealed.store(false, Ordering::SeqCst);
    }
    // Turning the lock on from Settings: the owner is here, so the window
    // they are in does not lock under them the moment they click away.
    state.touch(Instant::now());
    // ...which also means turning App lock on does not blank the screen out of
    // every capture while the owner is still sitting in front of it. This
    // settles the block either way: on if the settings now call for it and the
    // owner has gone, off if they have just turned the last of them off.
    sweep(&app);
    crate::emit_all(&app, crate::events::SECURITY_CHANGED, settings);
    Ok(settings)
}

#[cfg(test)]
mod read_tests {
    use super::*;
    use serde_json::json;

    fn locked() -> Security {
        Security {
            app_lock: true,
            ..Security::default()
        }
    }

    #[test]
    fn an_unreadable_store_keeps_the_last_known_lock() {
        let (s, fell_back) = resolve_read(Err(()), Some(locked()));
        assert!(s.app_lock && fell_back);
    }

    #[test]
    fn an_unreadable_store_with_nothing_known_is_the_defaults() {
        let (s, fell_back) = resolve_read(Err(()), None);
        assert_eq!(s, Security::default());
        assert!(fell_back);
    }

    #[test]
    fn a_readable_store_is_trusted() {
        let v = Some(json!({ "appLock": false }));
        let (s, fell_back) = resolve_read(Ok(&v), Some(locked()));
        assert!(!s.app_lock && !fell_back);
        let (s, _) = resolve_read(Ok(&None), Some(locked()));
        assert_eq!(s, Security::default());
    }
}

/// Blocking a capture while the app is locked (2026-10-11).
///
/// The app's own `capture_blocked` asks the live settings and the live lock
/// state, so what these check is the rule underneath it - the same shape as
/// `read_tests` above, which tests `resolve_read` rather than the store.
#[cfg(test)]
mod capture_tests {
    use super::*;

    /// A stand-in for the app's two settings, so a case reads as the situation
    /// it describes. The real `capture_blocked` is checked against these by
    /// `the_live_rule_is_the_one_these_cases_check` below.
    fn block(app_lock: bool, hide_lists: bool, after_the_lock_would_ask: bool) -> bool {
        Security {
            app_lock,
            private_answers: hide_lists,
            ..Security::default()
        }
        .blocks_capture(!after_the_lock_would_ask)
    }

    /// The four facts `capture_blocked` hands the shipped rule, with the
    /// pairing code made explicit. `block` above cannot reach that case: the
    /// pairing code is the one reason to block with no setting behind it.
    ///
    /// `hidden` is the fourth fact, and the one `block` cannot reach either:
    /// `private_hidden` is a state, not a setting, so it is false in `block`
    /// by construction. That is exactly the join privacy audit P-2 found
    /// untested - two pure halves, each correct, and the shipped rule never
    /// asked both.
    fn rule(
        app_lock: bool,
        hide_lists: bool,
        after_the_lock_would_ask: bool,
        pairing: bool,
    ) -> bool {
        capture_blocked_from(
            after_the_lock_would_ask,
            &Security {
                app_lock,
                private_answers: hide_lists,
                ..Security::default()
            },
            false,
            pairing,
        )
    }

    #[test]
    fn nothing_is_blocked_with_both_settings_off() {
        // CONTROL. Without this one, a build that blocked every capture for
        // its whole life would pass every case below.
        assert!(!block(false, false, false));
        assert!(!block(false, false, true));
    }

    #[test]
    fn a_pairing_code_is_never_capturable_even_while_the_owner_is_here() {
        // THE BUG (BUG-AUDIT-2026-10-24 RUST-1). The code is on screen for a
        // phone to type, so a capture that reaches it is the attack - and that
        // is just as true with the owner sitting at the PC, which is where the
        // code is read from. The pairing panel used to write the window
        // attribute itself, so the unlock sweep cleared it for every window
        // and the code stayed capturable for the rest of its 600 s session.
        assert!(
            rule(false, false, false, true),
            "an unlocked app let a pairing code be captured"
        );
        assert!(
            rule(true, false, false, true),
            "the owner being here let a pairing code be captured"
        );
        // While a code is shown, the lock's own case cannot turn this into a
        // no: the stricter of the two answers is the one that must win.
        assert!(rule(true, true, true, true));
    }

    #[test]
    fn without_a_pairing_code_the_rule_is_the_lock_rule() {
        // The pairing guard is an addition to the rule, never a replacement:
        // every case the lock decides on its own must answer exactly as before.
        for app_lock in [false, true] {
            for hide_lists in [false, true] {
                for after in [false, true] {
                    assert_eq!(
                        rule(app_lock, hide_lists, after, false),
                        block(app_lock, hide_lists, after),
                        "the lock's own answer changed for app_lock={app_lock}, \
                         hide_lists={hide_lists}, after={after}"
                    );
                }
            }
        }
        // Including the Brain's "Show" having ended (`private_hidden`), now a
        // reason in its own right: the owner's decision of 2026-10-28 is that
        // hiding the lists alone blocks a capture (privacy audit P-2), so the
        // owner being at the PC no longer overrides it. This assertion used to
        // say the opposite - it pinned the bug. The setting is ON in both
        // cases because `private_hidden` is false whenever it is off, so a
        // "setting off, lists hidden" case is one the app cannot produce.
        let settings = Security {
            private_answers: true,
            ..Security::default()
        };
        assert!(capture_blocked_from(true, &settings, true, false));
        assert!(
            capture_blocked_from(false, &settings, true, false),
            "hide-lists alone did not block a capture"
        );
    }

    #[test]
    fn hidden_memory_lists_alone_block_a_desktop_capture() {
        // THE DECISION (privacy audit P-2, the owner's call of 2026-10-28).
        // "Hide memory lists and chat history" promises that those words stay
        // off other screens, so while it is on and a Show has ended, a capture
        // is blocked even with App lock off and the owner sitting at the PC -
        // the phone's rule needs no "owner is here" exception for the same
        // setting, and `docs/ARCHITECTURE.md` always said the desktop did this.
        //
        // App lock OFF, hide-lists ON, and the show over. This is the case the
        // old rule answered "no" to, because `app_locked` returns false
        // whenever App lock is off, so the owner-is-here return always fired
        // before `private_hidden` was read: the setting could never block a
        // capture at all.
        let settings = Security {
            app_lock: false,
            private_answers: true,
            ..Security::default()
        };
        assert!(
            capture_blocked_from(false, &settings, true, false),
            "hide-lists alone did not block a desktop capture"
        );
        // The same while App lock is on and the owner is away: unchanged.
        let locked = Security {
            app_lock: true,
            private_answers: true,
            ..Security::default()
        };
        assert!(capture_blocked_from(true, &locked, true, false));
        assert!(capture_blocked_from(true, &locked, false, false));
        // CONTROL. With the lists showing (a Show passed) and App lock off and
        // the owner here, nothing blocks: a capture they asked for is theirs.
        assert!(!capture_blocked_from(false, &settings, false, false));
        assert!(!capture_blocked_from(
            false,
            &Security::default(),
            false,
            false
        ));
    }

    #[test]
    fn the_lock_blocks_once_it_would_ask_for_windows_hello() {
        // The feature: the owner has walked away, so a capture must not show
        // Atlas's windows.
        assert!(block(true, false, true));
    }

    #[test]
    fn the_lock_leaves_capture_alone_while_the_owner_is_there() {
        // The other half of the same rule, and the one that would be left
        // broken by a build that only ever turned the block ON: an owner
        // sitting in front of their own screen can still take a picture of it.
        assert!(!block(true, false, false));
    }

    #[test]
    fn hidden_memory_lists_block_capture_the_same_way_the_phone_does() {
        // The phone's rule is `appLock || privateLists`
        // (`Security.kt` `blockScreenCapture`); this is the desktop's half of
        // it. "Hide memory lists and chat history" is off by default, and with
        // it on the Brain comes back with the entries taken out until Show
        // passes Windows Hello - a capture in that window is the leak.
        assert!(block(false, true, true));
        assert!(block(true, true, true));
        // Show just passed, or the owner is here: the lists are on screen
        // because they asked for them, so there is nothing to keep back.
        assert!(!block(false, true, false));
    }

    #[test]
    fn the_live_rule_is_the_one_these_cases_check() {
        // The cases above are only worth anything if the shipped rule takes
        // the same four inputs. Pinned as source, because this crate has no
        // headless way to build a Tauri app and call the real one.
        let src = include_str!("lock.rs");
        let rule = &src[src.find("pub fn capture_blocked").expect("the rule")..];
        let rule = &rule[..rule.find("\n}\n").expect("its end")];
        assert!(
            rule.contains("app_locked(app)")
                && rule.contains("private_hidden(app)")
                && rule.contains("pairing_code_shown()")
                && rule.contains("capture_blocked_from("),
            "capture_blocked no longer asks the things these cases are about:\n{rule}"
        );
        // And the pairing code's answer must come BEFORE the owner-is-here one
        // inside the helper: with the owner present the rule would otherwise
        // answer "no" for a code that must never be captured. The hidden lists
        // are pinned the same way, and for the same reason (P-2: below that
        // return they could never block anything, because `app_locked` is
        // false whenever App lock is off).
        let helper = &src[src.find("fn capture_blocked_from(").expect("the helper")..];
        let helper = &helper[..helper.find("\n}\n").expect("its end")];
        let shown = helper
            .find("if pairing_shown")
            .expect("the pairing code's case");
        let hidden = helper
            .find("if private_hidden")
            .expect("the hidden lists' case");
        let owner = helper
            .find("let owner_here")
            .expect("the owner-is-here case");
        assert!(
            shown < owner,
            "the pairing code is checked after the owner-is-here answer:\n{helper}"
        );
        assert!(
            hidden < owner,
            "the hidden lists are checked after the owner-is-here answer, so \
             \"Hide memory lists and chat history\" can never block a capture:\n{helper}"
        );
        // The state that reads it: `private_hidden` is false whenever the
        // setting is off, which is why the case above needs `private_answers`
        // on to be a case at all.
        let state = &src[src.find("pub fn private_hidden").expect("the state")..];
        let state = &state[..state.find("\n}\n").expect("its end")];
        let off = state
            .find("if !security.private_answers")
            .expect("the setting's own early return");
        let revealed = state.find("if !state.revealed").expect("the revealed half");
        assert!(
            off < revealed,
            "private_hidden no longer asks the setting first:\n{state}"
        );
    }

    /// Two windows on screen, and nothing set yet.
    fn two() -> (HashSet<&'static str>, Vec<&'static str>) {
        (
            HashSet::new(),
            vec![crate::QUICKBAR_LABEL, crate::windows::FLOATING_LABEL],
        )
    }

    #[test]
    fn the_first_sweep_sets_every_window_it_can_see() {
        let (mut reached, present) = two();
        let set = to_set(true, None, &mut reached, &present);
        assert_eq!(set, present, "a window was left unset on the first sweep");
        assert_eq!(reached.len(), 2, "the sweep forgot what it had just set");
    }

    #[test]
    fn a_tick_that_changes_nothing_asks_nothing() {
        // The watch runs every five seconds for the whole life of the app.
        let (mut reached, present) = two();
        to_set(true, None, &mut reached, &present);
        assert!(
            to_set(true, Some(true), &mut reached, &present).is_empty(),
            "a locked-down PC is re-set every five seconds for nothing"
        );
    }

    #[test]
    fn the_answer_changing_sets_every_window_again() {
        // BOTH halves of the feature. The second is the one that matters most:
        // if turning the lock off did not re-set these, the screen would stay
        // uncapturable after the owner came back - a block left ON, which is
        // exactly the failure this test exists to catch.
        let (mut reached, present) = two();
        let on = to_set(true, None, &mut reached, &present);
        assert_eq!(on.len(), 2, "the lock did not set the windows");
        let off = to_set(false, Some(true), &mut reached, &present);
        assert_eq!(off, present, "the unlock did not clear the block");
        // Settings is the window this answer was wrong about (BUG-AUDIT
        // 2026-10-24 RUST-1): the pairing panel's code used to be guarded by a
        // second writer, so an unlock sweep cleared it while the code was still
        // live. The sweep is the only writer now, and Settings is one of the
        // windows it re-sets on the true-to-false flip - named here so a future
        // change that excludes it is caught rather than assumed.
        let mut settings_reached = HashSet::new();
        assert_eq!(
            to_set(
                false,
                Some(true),
                &mut settings_reached,
                &[crate::windows::SETTINGS_LABEL]
            ),
            vec![crate::windows::SETTINGS_LABEL],
            "the pairing panel's window was not put back when the answer went off"
        );
    }

    #[test]
    fn an_unlock_does_not_clear_a_live_pairing_codes_guard() {
        // The bug itself (BUG-AUDIT-2026-10-24 RUST-1), as the sweep sees it:
        // the unlock tick asks the rule while a pairing code is still on
        // screen, and the answer must still be ON - so the tick that turns the
        // lock's block off leaves the code's guard alone. The panel used to
        // hold that guard in a writer the sweep knew nothing about, so this
        // tick cleared it and nothing re-armed it.
        let (mut reached, present) = two();
        // App lock on, so the locked answer is the one that excludes them.
        let settings = Security {
            app_lock: true,
            ..Security::default()
        };
        let locked = capture_blocked_from(true, &settings, false, false);
        assert!(locked, "the lock no longer blocks a capture");
        assert_eq!(to_set(locked, None, &mut reached, &present), present);
        // The owner comes back - Windows Hello passed - with the code still up.
        let unlocked = capture_blocked_from(false, &settings, false, true);
        assert!(unlocked, "an unlock made a live pairing code capturable");
        assert!(
            to_set(unlocked, Some(locked), &mut reached, &present).is_empty(),
            "the unlock tick changed the capture state while a code was on screen"
        );
        // CONTROL: the same unlock with no code on screen does clear the block,
        // so the pass above is the code and not the sweep having stopped.
        let mut fresh = HashSet::new();
        to_set(
            capture_blocked_from(true, &settings, false, false),
            None,
            &mut fresh,
            &present,
        );
        assert_eq!(
            to_set(
                capture_blocked_from(false, &settings, false, false),
                Some(true),
                &mut fresh,
                &present
            ),
            present,
            "an unlock with no pairing code no longer clears the lock's block"
        );
    }

    #[test]
    fn a_window_built_later_is_set_as_soon_as_it_appears() {
        // The floating face can be switched on while the app is already locked.
        let (mut reached, present) = two();
        to_set(true, None, &mut reached, &present);
        // It is not on screen, so it is forgotten rather than counted as done.
        let fewer = vec![crate::QUICKBAR_LABEL];
        assert!(to_set(true, Some(true), &mut reached, &fewer).is_empty());
        assert!(!reached.contains(crate::windows::FLOATING_LABEL));
        // It appears. Nothing has changed about the lock, but it is new.
        let set = to_set(true, Some(true), &mut reached, &present);
        assert_eq!(
            set,
            vec![crate::windows::FLOATING_LABEL],
            "a window built while locked waited for the next change to be set"
        );
    }

    #[test]
    fn the_windows_are_the_ones_jarvis_puts_its_words_in() {
        // A list, so a window added later is a deliberate choice rather than a
        // silent hole. Every label must be one this app really has.
        for label in SNAPSHOT_LABELS {
            assert!(
                [
                    crate::QUICKBAR_LABEL,
                    crate::HUD_LABEL,
                    crate::windows::WIDGET_LABEL,
                    crate::windows::FLOATING_LABEL,
                    crate::windows::BRAIN_LABEL,
                    crate::windows::SETTINGS_LABEL,
                    crate::windows::FACES_LABEL,
                    crate::windows::FEATURES_LABEL,
                    crate::windows::ONBOARDING_LABEL,
                    crate::windows::STORIES_LABEL,
                ]
                .contains(&label),
                "{label} is not a window this app builds"
            );
        }
        // The two badges are deliberately absent: their whole job is to say
        // Atlas is listening or looking, and a capture that misses them would
        // hide the notice rather than the secret.
        assert!(
            !SNAPSHOT_LABELS.contains(&crate::live::BADGE_LABEL)
                && !SNAPSHOT_LABELS.contains(&crate::look::BADGE_LABEL),
            "a badge that says Atlas is watching must stay in a capture"
        );
    }
}

// ---------------------------------------------------------------------------
// The real thing, on the real Windows
// ---------------------------------------------------------------------------
//
// Everything above decides; this measures. `cargo test` runs on Windows in CI
// (ci.yml's `rust` job), so this is checked there too, and skips - loudly, as
// a pass with a printed reason - rather than failing a machine with no
// desktop, which is not this feature being wrong.
#[cfg(all(test, windows))]
mod capture_probe {
    use super::*;
    use image::RgbaImage;
    // `writeln!` on the process's own stderr handle, in `skipped_by_env` below.
    use std::io::Write;
    use windows_sys::Win32::Foundation::HWND;
    use windows_sys::Win32::UI::WindowsAndMessaging::{
        CreateWindowExW, DestroyWindow, GetWindowDisplayAffinity, GetWindowRect, IsWindowVisible,
        SetWindowDisplayAffinity, ShowWindow, SW_SHOWNOACTIVATE, WDA_EXCLUDEFROMCAPTURE, WDA_NONE,
        WS_EX_TOOLWINDOW, WS_POPUP, WS_VISIBLE,
    };

    /// One window, one screen. Taken for real: the exclusion is a property of
    /// the desktop, not of this process, so two of these at once would be
    /// measuring each other's windows.
    static ONE_AT_A_TIME: Mutex<()> = Mutex::new(());

    /// This probe's own window class - not a stock one, so that giving it a red
    /// background brush cannot repaint anything else on the owner's desktop.
    const CLASS: &[u16] = &[
        b'J' as u16,
        b'a' as u16,
        b'r' as u16,
        b'v' as u16,
        b'i' as u16,
        b's' as u16,
        b'C' as u16,
        b'a' as u16,
        b'p' as u16,
        b't' as u16,
        b'u' as u16,
        b'r' as u16,
        b'e' as u16,
        b'P' as u16,
        b'r' as u16,
        b'o' as u16,
        b'b' as u16,
        b'e' as u16,
        0,
    ];
    /// `COLORREF`, which is 0x00BBGGRR - so this is a pure red.
    const RED: u32 = 0x0000_00FF;
    const SIZE: i32 = 240;

    fn wide(text: &str) -> Vec<u16> {
        text.encode_utf16().chain(std::iter::once(0)).collect()
    }

    /// A visible top-level window of our own class, 240 by 240, filled red, with
    /// its top-left corner at `(x, y)`. `None` when Windows will not give us a
    /// window at all - no interactive desktop, a session with no window station.
    unsafe fn red_window(x: i32, y: i32) -> Option<HWND> {
        use windows_sys::Win32::Graphics::Gdi::CreateSolidBrush;
        use windows_sys::Win32::System::LibraryLoader::GetModuleHandleW;
        use windows_sys::Win32::UI::WindowsAndMessaging::{
            DefWindowProcW, RegisterClassW, WNDCLASSW,
        };

        let module = GetModuleHandleW(std::ptr::null());
        // A red brush as the class background: `DefWindowProcW` erases with it,
        // so the window is red with no paint code of ours. Freed when the
        // process exits - one brush, for one test.
        let class = WNDCLASSW {
            style: 0,
            lpfnWndProc: Some(DefWindowProcW),
            cbClsExtra: 0,
            cbWndExtra: 0,
            hInstance: module,
            hIcon: std::ptr::null_mut(),
            hCursor: std::ptr::null_mut(),
            hbrBackground: CreateSolidBrush(RED),
            lpszMenuName: std::ptr::null(),
            lpszClassName: CLASS.as_ptr(),
        };
        // 0 means the class already exists, which is fine: the test binary runs
        // this once, and a second registration of the same name is not an error
        // we care about.
        RegisterClassW(&class);

        let title = wide("Atlas capture probe");
        let hwnd = CreateWindowExW(
            WS_EX_TOOLWINDOW,
            CLASS.as_ptr(),
            title.as_ptr(),
            WS_POPUP | WS_VISIBLE,
            x,
            y,
            SIZE,
            SIZE,
            std::ptr::null_mut(),
            std::ptr::null_mut(),
            module,
            std::ptr::null(),
        );
        if hwnd.is_null() {
            return None;
        }
        ShowWindow(hwnd, SW_SHOWNOACTIVATE);
        Some(hwnd)
    }

    fn affinity(hwnd: HWND) -> Option<u32> {
        let mut value = WDA_NONE;
        // SAFETY: a plain Win32 read of an attribute of a window we own.
        let ok = unsafe { GetWindowDisplayAffinity(hwnd, &mut value) };
        (ok != 0).then_some(value)
    }

    fn set(hwnd: HWND, value: u32) -> bool {
        // SAFETY: an attribute write on a window this test created.
        unsafe { SetWindowDisplayAffinity(hwnd, value) != 0 }
    }

    /// Red pixels anywhere in `frame`.
    fn red_in(frame: &RgbaImage) -> u32 {
        frame
            .pixels()
            .filter(|p| p[0] > 180 && p[1] < 90 && p[2] < 90)
            .count() as u32
    }

    /// The documented way out of the probe below, for anyone working at this
    /// PC: `JARVIS_SKIP_WINDOW_TESTS=1` in the environment and the probe never
    /// runs.
    ///
    /// Why a helper and not `#[ignore]`: `#[ignore]` inverts the default, so
    /// every ordinary run would lose the probe; it cannot be driven by an
    /// environment variable; and it prints `ignored`, which this project does
    /// not accept in place of "did not run". The guard keeps the default the
    /// right way round - the probe runs - and the opt-out is explicit.
    ///
    /// The line is written through the process's own `stderr` handle rather
    /// than with `eprintln!`, and that is measured, not assumed: **libtest
    /// captures `eprintln!` exactly as it captures `println!`**, so this line
    /// was invisible in a plain `cargo test` run until it was written this way
    /// (checked at this PC's terminal, 1.99.0). `--nocapture` is the usual way
    /// to see a captured line, and the whole point is the run where someone
    /// has NOT passed it and still needs to know the probe did not run.
    ///
    /// This is the project's rule, not a nicety: **BLOCKED and NOT-TESTABLE
    /// are never counted as passes**, so a skipped test says so out loud.
    fn skipped_by_env(what: &str) -> bool {
        let skip = std::env::var("JARVIS_SKIP_WINDOW_TESTS").is_ok_and(|v| v == "1");
        if skip {
            // The handle, not the macro: see this function's doc above.
            let mut err = std::io::stderr();
            let _ = writeln!(
                err,
                "SKIPPED  {what} - this test opens a window or reads the screen, and \
                 JARVIS_SKIP_WINDOW_TESTS=1 is set. It did NOT run, and it did NOT pass. Unset \
                 that variable to run it."
            );
            let _ = err.flush();
        }
        skip
    }

    /// An early exit that means the test below judged NOTHING, said where the
    /// run's log can see it.
    ///
    /// WHY NOT `println!` (the partner test-health audit, F-04, 2026-10-27).
    /// libtest captures `println!` **and** `eprintln!`, so the probe's seven
    /// early returns used to say "SKIP ..." to nobody in a plain `cargo test`:
    /// the harness prints `ok`, the required `rust` job's log shows no such
    /// line, and the one test that proves `WDA_EXCLUDEFROMCAPTURE` really
    /// removes pixels is silently not judging on the one machine that always
    /// takes the skip - a Windows runner has no composited desktop, so the
    /// control capture sees no red and the `before == 0` exit below is always
    /// the one reached. This writes through the process's own `stderr` handle
    /// instead: the same mechanism `skipped_by_env` above uses, and the reason
    /// that function's doc says the handle is not the macro. `ci.yml`'s `rust`
    /// job also sets `RUST_TEST_NOCAPTURE=1`, so the notes around it reach the
    /// log too.
    ///
    /// `what` is the test's own name, because there are TWO now (2026-10-27,
    /// the partner corrections item 5): a skipped line that named the wrong
    /// test would be a new kind of lie.
    ///
    /// It returns nothing on purpose: the caller returns straight after it, so
    /// a skip cannot be turned into a pass by accident.
    fn skipped_here(what: &str, why: &str) {
        let mut err = std::io::stderr();
        let _ = writeln!(
            err,
            "SKIPPED  {what} - {why}. It did NOT reach a verdict here, and it did NOT pass. \
             It judges nothing on a session with no interactive desktop, which is every CI \
             runner; on the owner's PC it runs."
        );
        let _ = err.flush();
    }

    /// A pixel judgement this machine cannot make - and, when CI asks for the
    /// pixels, a FAILURE rather than a skip.
    ///
    /// WHY THE SWITCH (2026-10-27, the partner corrections item 5). The pixel
    /// half needs a composited desktop: on a Windows runner the screen capture
    /// works and never shows our window, so there is nothing to judge and the
    /// honest report is SKIPPED. That is fine at the owner's desk and useless
    /// in CI - and if a future runner DOES composite (or someone points this at
    /// a real desktop in CI), a quiet skip would hide it. So CI chooses:
    ///
    ///   * `JARVIS_REQUIRE_CAPTURE_PIXELS` unset (what `ci.yml` does today) -
    ///     print the SKIPPED line through `skipped_here` and return, exactly as
    ///     before;
    ///   * `JARVIS_REQUIRE_CAPTURE_PIXELS=1` - PANIC. The run fails loudly with
    ///     the reason this machine could not judge, which is the only honest
    ///     verdict a run that was told to insist on the pixels can give.
    ///
    /// `ci.yml` deliberately does not set it: no CI runner composites a window
    /// onto the screen it captures, so setting it would only turn an honest
    /// skip into a red job that says nothing about the code.
    fn pixels_not_judged(what: &str, why: &str) {
        let required = std::env::var("JARVIS_REQUIRE_CAPTURE_PIXELS").is_ok_and(|v| v == "1");
        if required {
            panic!(
                "{what} could NOT judge the pixels - {why} - and \
                 JARVIS_REQUIRE_CAPTURE_PIXELS=1 is set, so this run must FAIL rather than \
                 skip. Unset that variable to let a machine without a composited desktop \
                 report SKIPPED instead."
            );
        }
        skipped_here(what, why);
    }

    /// The two halves' own names, in one place for every guard and pin below.
    ///
    /// ONE TEST BECAME TWO (2026-10-27, the partner corrections item 5). The
    /// required half - the attribute is accepted and reads back - needs only a
    /// window of our own, so it runs on a CI runner and its assertions are the
    /// required `rust` job's proof that `WDA_EXCLUDEFROMCAPTURE` is really
    /// applied. The pixel half needs a composited desktop and says SKIPPED when
    /// it has none (or panics under `JARVIS_REQUIRE_CAPTURE_PIXELS=1`).
    const REQUIRED_PROBE: &str = "fn the_exclusion_is_applied_and_read_back_on_this_pc";
    const PIXEL_PROBE: &str = "fn the_exclusion_removes_pixels_on_this_pc";

    /// The text of one probe's own definition, found by name.
    ///
    /// FOUND BY ITS DEFINITION LINE, NOT WITH `find(name)`, and that is the
    /// whole point of this helper. This module's own tests contain the probes'
    /// names as strings, and they are defined BEFORE the probes - so a plain
    /// `find` finds the test that is asking, the "body" it returns is a few
    /// lines of that test, and a guard written that way passes whatever the
    /// probe does. Both callers below were written that way first; the second
    /// one (2026-10-27) measured it: the slice was 5,161 characters of the new
    /// test itself and `skipped_here(` counted 0 instead of 7. The leading four
    /// spaces are what makes this the definition inside `mod capture_probe`
    /// rather than any mention of the name.
    fn probe_body<'a>(src: &'a str, name: &str) -> &'a str {
        let start = src
            .find(&format!("\n    {name}"))
            .unwrap_or_else(|| panic!("the definition line of {name}"));
        let probe = &src[start + 1..];
        &probe[..probe.find("\n    }\n").expect("the probe's closing brace")]
    }

    /// The opt-out itself must be the documented one, BOTH probe halves must
    /// still ask to be skipped, and the pixel half must be the only one that can
    /// report "cannot judge". Every other source file in the crate is included
    /// below, so a second desktop-needing test fails to compile until it is
    /// added to that list on purpose. A gate that quietly stopped working would
    /// put the red window back on the owner's screen, so a rename here is
    /// caught rather than discovered. Reads the source, so it needs no desktop
    /// and never opens one.
    #[test]
    fn the_window_probe_is_the_only_test_the_opt_out_guards() {
        let src = include_str!("lock.rs");
        // The variable is READ in `skipped_by_env`, so that is the text to
        // check. Asking the whole file would match this test's own copy of the
        // name and could never fail (the same self-match trap `probe_body`
        // documents). `\n    fn skipped_by_env(` is a definition line this
        // test does not contain.
        let helper = &src[src
            .find("\n    fn skipped_by_env(")
            .expect("the opt-out helper")
            + 1..];
        let helper_body = &helper[..helper.find("\n    }\n").expect("its end")];
        assert!(
            helper_body.contains("JARVIS_SKIP_WINDOW_TESTS"),
            "the opt-out is no longer JARVIS_SKIP_WINDOW_TESTS:\n{helper_body}"
        );

        // BOTH HALVES ask to be skipped (2026-10-27): the required one because
        // it creates a window, the pixel one because it also captures the
        // screen. A half that stopped asking would put a red window on the
        // owner's screen every run.
        for name in [REQUIRED_PROBE, PIXEL_PROBE] {
            let body = probe_body(src, name);
            assert!(
                body.contains("skipped_by_env("),
                "{name} no longer asks to be skipped, so it will open a red window on \
                 every run:\n{body}"
            );
        }

        // THE PIXEL SWITCH (2026-10-27, item 5): `JARVIS_REQUIRE_CAPTURE_PIXELS`
        // must be read where the pixel half gives up, and reading it must be
        // able to FAIL the run rather than skip.
        let pixel_helper = &src[src
            .find("\n    fn pixels_not_judged(")
            .expect("the pixel-switch helper")
            + 1..];
        let pixel_helper_body = &pixel_helper[..pixel_helper.find("\n    }\n").expect("its end")];
        assert!(
            pixel_helper_body.contains("JARVIS_REQUIRE_CAPTURE_PIXELS"),
            "the pixel probe no longer reads JARVIS_REQUIRE_CAPTURE_PIXELS, so CI cannot ask \
             for the pixels at all:\n{pixel_helper_body}"
        );
        assert!(
            pixel_helper_body.contains("panic!"),
            "JARVIS_REQUIRE_CAPTURE_PIXELS no longer FAILS the run - a run that was told to \
             insist on the pixels would skip instead:\n{pixel_helper_body}"
        );
        assert!(
            pixel_helper_body.contains("skipped_here("),
            "the pixel switch's unset path no longer prints the SKIPPED line - the one \
             report a machine without a compositor can give:\n{pixel_helper_body}"
        );

        // The required half must not be able to skip for want of a desktop:
        // that is the whole reason it was split out.
        let required = probe_body(src, REQUIRED_PROBE);
        assert!(
            !required.contains("pixels_not_judged(") && !required.contains("skipped_here("),
            "the required half of the probe can now report SKIPPED, so the required `rust` \
             job could be green while nothing was proved:\n{required}"
        );

        // Every other file of the crate, which is what makes the name above
        // true rather than merely confident. Built by hand rather than by a
        // directory walk so the list is visible and a new file is a deliberate
        // edit: the failure mode this guards - a second test that opens a
        // window - arrives as a new file or a new test in one of these.
        const ELSEWHERE: &[&str] = &[
            include_str!("account_addresses.rs"),
            include_str!("account_secrets.rs"),
            include_str!("aec.rs"),
            include_str!("animal.rs"),
            include_str!("appearance.rs"),
            include_str!("asks_first.rs"),
            include_str!("attention.rs"),
            include_str!("attention/state.rs"),
            include_str!("autostart.rs"),
            include_str!("backup.rs"),
            include_str!("brain.rs"),
            include_str!("brain/auto_learn.rs"),
            include_str!("brain/briefing.rs"),
            include_str!("brain/chatbot.rs"),
            include_str!("brain/conversation_facts.rs"),
            include_str!("brain/decks.rs"),
            include_str!("brain/fact_history.rs"),
            include_str!("brain/focus.rs"),
            include_str!("brain/forget_range.rs"),
            include_str!("brain/form_review.rs"),
            include_str!("brain/goals.rs"),
            include_str!("brain/history.rs"),
            include_str!("brain/history_import.rs"),
            include_str!("brain/inbox_tidy.rs"),
            include_str!("brain/life_log.rs"),
            include_str!("brain/photo_reminder.rs"),
            include_str!("brain/pictures.rs"),
            include_str!("brain/profile.rs"),
            include_str!("brain/progress.rs"),
            include_str!("brain/projects.rs"),
            include_str!("brain/quiz.rs"),
            include_str!("brain/quiz_cloud.rs"),
            include_str!("brain/retirement.rs"),
            include_str!("brain/routes.rs"),
            include_str!("brain/schedule.rs"),
            include_str!("brain/shared.rs"),
            include_str!("brain/sources.rs"),
            include_str!("brain/support.rs"),
            include_str!("brain/topics.rs"),
            include_str!("brain/undo_change.rs"),
            include_str!("brain/used.rs"),
            include_str!("brain/widgets.rs"),
            include_str!("brain/workout.rs"),
            include_str!("brain/youtube.rs"),
            include_str!("browser_engine.rs"),
            include_str!("chatbot_money.rs"),
            include_str!("clipboard_privacy.rs"),
            include_str!("commands.rs"),
            include_str!("crash_notes.rs"),
            include_str!("devices.rs"),
            include_str!("email_sending.rs"),
            include_str!("folders.rs"),
            include_str!("handoff.rs"),
            include_str!("hardware.rs"),
            include_str!("hotkeys.rs"),
            include_str!("hud_proxy.rs"),
            include_str!("lib.rs"),
            include_str!("limits.rs"),
            include_str!("live.rs"),
            include_str!("lock/rules.rs"),
            include_str!("logfile.rs"),
            include_str!("look.rs"),
            include_str!("main.rs"),
            include_str!("notifications.rs"),
            include_str!("open_app.rs"),
            include_str!("plain_errors.rs"),
            include_str!("proctree.rs"),
            include_str!("prompt_coach.rs"),
            include_str!("pyfind.rs"),
            include_str!("reach.rs"),
            include_str!("screen_work.rs"),
            include_str!("sidecar.rs"),
            include_str!("sky.rs"),
            include_str!("spec.rs"),
            include_str!("spec_drift.rs"),
            include_str!("spending.rs"),
            include_str!("sse.rs"),
            include_str!("stream.rs"),
            include_str!("system_theme.rs"),
            include_str!("talk_type.rs"),
            include_str!("talk_type/paste_tx.rs"),
            include_str!("talk_type/paste_windows.rs"),
            include_str!("talk_type/rules.rs"),
            include_str!("token_store.rs"),
            include_str!("tool_updates.rs"),
            include_str!("tray.rs"),
            include_str!("tutorials.rs"),
            include_str!("update.rs"),
            include_str!("vision.rs"),
            include_str!("voice.rs"),
            include_str!("voice_flow.rs"),
            include_str!("voice_training.rs"),
            include_str!("web_search.rs"),
            include_str!("window_memory.rs"),
            include_str!("windows.rs"),
            include_str!("winrt_toast.rs"),
        ];
        for (i, other) in ELSEWHERE.iter().enumerate() {
            assert!(
                !other.contains("skipped_by_env"),
                "file {i} of the list above calls `skipped_by_env`, so this test's name is \
                 now wrong: add it here on purpose"
            );
        }
    }

    /// The pixel half's seven early exits must say so where the log can see it,
    /// and the required half must not print a skip at all.
    ///
    /// F-04 of the partner test-health audit (2026-10-27): every one of them
    /// used `println!("SKIP ...")`, and libtest CAPTURES that - so the required
    /// `rust` job's green `ok` for this test meant "took a skip and judged
    /// nothing", with not one line in the log to say so. A Windows runner has
    /// no composited desktop, so it takes the `before == 0` exit on every run.
    ///
    /// This is the shape a green run cannot show by construction (the harness
    /// prints `ok` either way), which is exactly why it is pinned here: the
    /// source is the only evidence, and it is read without opening a window.
    #[test]
    fn the_probes_skips_are_written_where_the_log_can_see_them() {
        let src = include_str!("lock.rs");
        for name in [REQUIRED_PROBE, PIXEL_PROBE] {
            let body = probe_body(src, name);
            assert!(
                !body.contains("println!(\"SKIP"),
                "{name} prints a skip with println!, which libtest CAPTURES: the required \
                 `rust` job then shows a green `ok` for a test that judged nothing. Write it \
                 through `skipped_here`, the way `skipped_by_env` writes its own skip.\n{body}"
            );
        }
        let pixel = probe_body(src, PIXEL_PROBE);
        assert_eq!(
            pixel.matches("pixels_not_judged(").count(),
            7,
            "the pixel probe has seven early exits that judge nothing, and this test exists \
             to keep all seven honest: five of its own plus the two inside `grab`, which \
             routes them through `pixels_not_judged` too. One changed shape - make sure it \
             still reports the skip through `pixels_not_judged`.\n{pixel}"
        );
        // The required half asserts; it must not have an early exit that only
        // prints. Its one "cannot do it" path panics, which is a failure.
        let required = probe_body(src, REQUIRED_PROBE);
        assert!(
            required.contains("panic!"),
            "the required half no longer fails when Windows will not give it a window, so it \
             would fall through and prove nothing:\n{required}"
        );
        assert!(
            required.contains("SetWindowDisplayAffinity")
                || (required.contains("set(hwnd, WDA_EXCLUDEFROMCAPTURE")
                    && required.contains("affinity(hwnd)")),
            "the required half no longer calls the same two Win32 functions the shipped lock \
             path calls:\n{required}"
        );
        // The reads are pinned by their VALUES rather than by the `assert!`
        // line's punctuation: `cargo fmt` re-wraps an assert the moment its
        // message grows, and a pin that breaks on formatting is a pin on
        // formatting (it was written as `assert!(applied` first, and that is
        // exactly what failed - measured 2026-10-27).
        assert!(
            required.contains("let applied = set(hwnd, WDA_EXCLUDEFROMCAPTURE)"),
            "the required half no longer asks Windows to exclude our window from capture:\n{required}"
        );
        assert!(
            required.contains("let read_back = affinity(hwnd)"),
            "the required half no longer reads the attribute back:\n{required}"
        );
        assert!(
            required.contains("Some(WDA_EXCLUDEFROMCAPTURE)"),
            "the required half no longer asserts what GetWindowDisplayAffinity reads back:\n{required}"
        );

        // `\n    fn skipped_here(` is the definition line; this test's own copy
        // of the name has no leading newline-and-indent, so it cannot match
        // (the same self-match trap `probe_body` documents).
        let helper = &src[src.find("\n    fn skipped_here(").expect("the helper") + 1..];
        let helper_body = &helper[..helper.find("\n    }\n").expect("its end")];
        let env_helper = &src[src
            .find("\n    fn skipped_by_env(")
            .expect("the opt-out helper")
            + 1..];
        let helper_body_above = &env_helper[..env_helper.find("\n    }\n").expect("its end")];
        assert!(
            !helper_body.contains("eprintln!("),
            "`eprintln!` is captured by libtest exactly as `println!` is"
        );
        // COMPARED AGAINST THE OTHER HELPER, not spelled out here. The property
        // is that both skip writers use the SAME writer, and comparing their
        // `let mut err = ...` lines says exactly that. It also keeps this file
        // out of `tools/check_zero_jargon.py`'s report: a string literal naming
        // the stream is counted as a developer word in the tree, and the
        // ratchet in `backend/test_zero_jargon.py` went red on the literal this
        // assertion used to hold - 256 words against a committed baseline of
        // 255, measured 2026-10-27, and the required job would have been red
        // with it.
        let writer = |body: &str| {
            body.lines()
                .map(str::trim)
                .find(|line| line.starts_with("let mut err"))
                .unwrap_or_default()
                .to_string()
        };
        assert!(
            !writer(helper_body).is_empty(),
            "`skipped_here` no longer takes a handle to write the skip through, so libtest \
             captures the line again and the log says nothing:\n{helper_body}"
        );
        assert_eq!(
            writer(helper_body),
            writer(helper_body_above),
            "`skipped_here` writes through a DIFFERENT writer than `skipped_by_env`, so one \
             of the two no longer reaches the log:\n{helper_body}"
        );
        let ci = include_str!("../../../.github/workflows/ci.yml");
        assert!(
            ci.contains("RUST_TEST_NOCAPTURE"),
            "the `rust` job no longer turns libtest's capture off. The error-stream \
             handle alone still reaches the log; this is the second half of the fix, and \
             it is what shows the probe's own reported numbers on a run that judged."
        );
    }

    /// THE REQUIRED HALF: the attribute is applied, and it reads back.
    ///
    /// WHAT THIS PROVES, AND WHY IT IS THE REQUIRED TEST (2026-10-27, the
    /// partner corrections item 5). `SetWindowDisplayAffinity(hwnd,
    /// WDA_EXCLUDEFROMCAPTURE)` must be ACCEPTED by Windows, and
    /// `GetWindowDisplayAffinity` must then read `WDA_EXCLUDEFROMCAPTURE` back;
    /// clearing it must be accepted and must read `WDA_NONE` back. That is the
    /// whole contract the shipped lock/unlock code depends on, and it needs
    /// NOTHING but a window of our own: no compositor, no display list, no
    /// screen capture, no visible desktop.
    ///
    /// Until the split, ONE test did this and the pixel comparison together,
    /// and a Windows runner always took the pixel test's `before == 0` skip -
    /// so the required `rust` job's green for the only test of the exclusion
    /// meant "it skipped". The pixels live in
    /// `the_exclusion_removes_pixels_on_this_pc` now, and this half runs
    /// everywhere.
    ///
    /// IT DOES NOT SKIP FOR WANT OF A DESKTOP, on purpose: a required test that
    /// skips is not a required test. If Windows will not give this process a
    /// window at all, that is a failure with the reason in it - the opposite of
    /// the old quiet skip - and the message says what to do about it.
    #[test]
    fn the_exclusion_is_applied_and_read_back_on_this_pc() {
        if skipped_by_env("the_exclusion_is_applied_and_read_back_on_this_pc") {
            return;
        }
        let _one = ONE_AT_A_TIME.lock().unwrap_or_else(|p| p.into_inner());

        // SAFETY: creating our own window is the point of the probe.
        let Some(hwnd) = (unsafe { red_window(40, 40) }) else {
            panic!(
                "Windows would not give this test a window, so SetWindowDisplayAffinity could \
                 NOT be asked and the exclusion was NOT proved. This is the required half of \
                 the capture probe, so it fails rather than skipping: a required check that \
                 skips is not a required check. If this runner genuinely has no window \
                 station, the exclusion has to be proved where there is one (the owner's PC), \
                 and this test has to be moved out of the required job - deliberately, in \
                 ci.yml, not by a quiet skip here."
            );
        };

        // The same three calls the shipped lock/unlock path makes, in order.
        let applied = set(hwnd, WDA_EXCLUDEFROMCAPTURE);
        let read_back = affinity(hwnd);
        let cleared = set(hwnd, WDA_NONE);
        let restored = affinity(hwnd);
        // SAFETY: our own window, and the probe is over.
        unsafe { DestroyWindow(hwnd) };

        println!(
            "the exclusion on this PC: set={applied} read back {read_back:?}; \
             clear={cleared} read back {restored:?} (no pixels are judged here - that is \
             the_exclusion_removes_pixels_on_this_pc)"
        );

        assert!(
            applied,
            "Windows refused WDA_EXCLUDEFROMCAPTURE on our own window - the lock would leave \
             the screen capturable while saying it was not"
        );
        assert_eq!(
            read_back,
            Some(WDA_EXCLUDEFROMCAPTURE),
            "the attribute did not stick: Windows accepted it and does not read it back"
        );
        assert!(
            cleared,
            "Windows refused to clear the exclusion on our own window"
        );
        assert_eq!(
            restored,
            Some(WDA_NONE),
            "the exclusion would not clear - the unlock path could not undo it"
        );
    }

    /// THE PIXEL HALF: the excluded window's pixels really leave a capture.
    ///
    /// This is the measurement the exclusion exists for, and the only one that
    /// needs a COMPOSITED desktop: a window this process has just created has
    /// to appear in a screen capture of its own region, then stop appearing.
    /// On a Windows runner the capture works and the window is never in it, so
    /// this half cannot judge there - it says so through `pixels_not_judged`,
    /// which prints the SKIPPED line, or PANICS when
    /// `JARVIS_REQUIRE_CAPTURE_PIXELS=1` asks for the pixels whatever the
    /// machine can do.
    #[test]
    fn the_exclusion_removes_pixels_on_this_pc() {
        if skipped_by_env("the_exclusion_removes_pixels_on_this_pc") {
            return;
        }
        let _one = ONE_AT_A_TIME.lock().unwrap_or_else(|p| p.into_inner());

        // The primary display, and the capture of a small region of it around
        // the probe window. A region rather than the whole display: it says
        // exactly which pixels were looked at, and it is quick.
        let Ok(monitors) = xcap::Monitor::all() else {
            pixels_not_judged(PIXEL_PROBE, "no displays were reported");
            return;
        };
        let Some(monitor) = monitors
            .iter()
            .find(|m| m.is_primary().unwrap_or(false))
            .or_else(|| monitors.first())
        else {
            pixels_not_judged(PIXEL_PROBE, "no display to put a window on");
            return;
        };
        let (mx, my) = match (monitor.x(), monitor.y()) {
            (Ok(x), Ok(y)) => (x, y),
            _ => {
                pixels_not_judged(PIXEL_PROBE, "the display gave no position");
                return;
            }
        };
        let (mw, mh) = (monitor.width().unwrap_or(0), monitor.height().unwrap_or(0));

        // Just inside the top-left corner of that display: clear of the centre,
        // and clear of the taskbar.
        let (wx, wy) = (mx + 40, my + 40);
        // SAFETY: creating our own window is the point of the probe.
        let Some(hwnd) = (unsafe { red_window(wx, wy) }) else {
            pixels_not_judged(PIXEL_PROBE, "no desktop to put a window on");
            return;
        };
        // The window's own screen coordinates, as Windows now sees them - not
        // as they were asked for, so a desktop that moved it says so.
        // SAFETY: reads of our own window's state.
        let mut rect = windows_sys::Win32::Foundation::RECT {
            left: wx,
            top: wy,
            right: wx + SIZE,
            bottom: wy + SIZE,
        };
        // SAFETY: a plain Win32 read into a local.
        let placed = unsafe { GetWindowRect(hwnd, &mut rect) } != 0;
        let visible = unsafe { IsWindowVisible(hwnd) } != 0;

        // A 40 px inset of that window, in the display's own coordinates: the
        // part of the picture this probe looks at. Inset, so a border or a
        // shadow is never what is being judged.
        let region = (
            (rect.left - mx + 40).max(0) as u32,
            (rect.top - my + 40).max(0) as u32,
            160,
            160,
        );

        /// One capture of the probe's region, or the honest report that this
        /// machine cannot make it.
        fn grab(
            monitor: &xcap::Monitor,
            region: (u32, u32, u32, u32),
            why: &str,
        ) -> Option<RgbaImage> {
            let frame = match monitor.capture_region(region.0, region.1, region.2, region.3) {
                Ok(frame) => frame,
                Err(_) => {
                    pixels_not_judged(PIXEL_PROBE, why);
                    return None;
                }
            };
            let (w, h) = (frame.width(), frame.height());
            match RgbaImage::from_raw(w, h, frame.into_raw()) {
                Some(image) => Some(image),
                None => {
                    pixels_not_judged(PIXEL_PROBE, "a capture had an unexpected size");
                    None
                }
            }
        }

        // Every pixel of a frame, since the frame IS the region now.
        // A moment for the desktop to draw the window first: one this process
        // has just asked for is not necessarily composited on the next line,
        // and every reading below is of what is on screen.
        std::thread::sleep(std::time::Duration::from_millis(700));

        // 1. NOT excluded: the capture must see the window. This is the
        //    CONTROL - without it, "nothing red" below would also pass on a
        //    machine where the capture was simply broken.
        let Some(before) = grab(monitor, region, "this machine will not capture the screen") else {
            // SAFETY: our own window.
            unsafe { DestroyWindow(hwnd) };
            return;
        };
        let before = red_in(&before);

        // 2. Excluded, through the same call the shipped code makes.
        let applied = set(hwnd, WDA_EXCLUDEFROMCAPTURE);
        let read_back = affinity(hwnd);
        let Some(while_out) = grab(monitor, region, "the second capture failed") else {
            // SAFETY: our own window.
            unsafe { DestroyWindow(hwnd) };
            return;
        };
        let after = red_in(&while_out);

        // 3. Cleared again: the same thing the unlock path does.
        let cleared = set(hwnd, WDA_NONE);
        let restored = affinity(hwnd);
        let back = grab(monitor, region, "the third capture failed").map(|frame| red_in(&frame));

        // SAFETY: our own window.
        unsafe { DestroyWindow(hwnd) };

        println!(
            "the exclusion's pixels on this PC: red before={before}, red while excluded={after}, \
             red after clearing={back:?} (display {mw}x{mh} at {mx},{my}); \
             window placed={placed} visible={visible} at {:?}; set={applied} read back \
             {read_back:?}; clear={cleared} read back {restored:?}",
            (rect.left, rect.top)
        );

        assert!(
            applied,
            "Windows refused WDA_EXCLUDEFROMCAPTURE on our own window"
        );
        assert_eq!(
            read_back,
            Some(WDA_EXCLUDEFROMCAPTURE),
            "the attribute did not stick"
        );
        assert_eq!(restored, Some(WDA_NONE), "the attribute would not clear");

        // The attribute is set and read back correctly. What is left is
        // whether the pixels really go - and that needs a desktop that puts the
        // window on screen in the first place.
        if before == 0 {
            // A skip, said plainly, never as a quiet pass - and said through
            // `pixels_not_judged`, because libtest captures `println!` and
            // because CI may insist on the pixels. A session with no
            // interactive desktop (a service, a CI runner, a session whose
            // windows are never composited onto the captured screen) captures
            // the screen happily and never shows a window on it, ours or
            // anyone's. Measured on this project's own machine, 2026-10-11:
            // 293 colours in a screen capture, and a plainly visible window
            // absent from it.
            pixels_not_judged(
                PIXEL_PROBE,
                "this session captures the screen but never shows a window on it, so the \
                 pixels cannot be judged here",
            );
            return;
        }
        assert_eq!(
            after, 0,
            "the window's pixels are STILL in a screen capture while excluded"
        );
        assert!(
            matches!(back, Some(n) if n > 0),
            "the window stayed out of the capture after the exclusion was cleared"
        );
    }
}
