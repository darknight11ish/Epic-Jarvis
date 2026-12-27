//! The global accelerators, and where they are stored.
//!
//! These were five constants in `lib.rs`. That was fine until the first machine
//! this ran on refused `Alt+Space` — recent Windows 11 builds hand it to the
//! Copilot app, PowerToys Run claims it by default, and half a dozen launchers
//! compete for it. A refused binding was reported in a notification and then
//! nothing could be done about it, because the only way to change one was to
//! edit Rust and rebuild.
//!
//! ## Two rules the parser enforces
//!
//! **A global hotkey must carry a modifier.** `RegisterHotKey` will happily
//! take a bare `S`, and then every S typed anywhere on the machine goes to
//! Jarvis instead of to the document the person is writing. There is no undo
//! for that from inside the app, because the Settings window would not receive
//! its own keystrokes either. It is rejected before it can be saved.
//!
//! **No two actions may share a binding.** The plugin dispatches on the
//! shortcut that fired, so a duplicate would silently run whichever arm the
//! match hit first and the other action would look broken.
//!
//! ## Registration is reported, not assumed
//!
//! `register()` failing is the normal case on a busy machine, so every apply
//! returns a per-action verdict and the Settings window renders it. An
//! accelerator that saved but did not bind is the exact state the user needs to
//! see, and the old code could only say so in a toast at startup.

use std::collections::BTreeMap;
use std::str::FromStr;

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter, Manager};
use tauri_plugin_global_shortcut::{GlobalShortcutExt, Shortcut};
use tauri_plugin_store::StoreExt;

use crate::commands;

/// Key in the settings store.
const STORE_KEY: &str = "hotkeys";

/// What the store holds for a shortcut the owner turned off: `off`, or
/// `off:<the key it had>` so that turning it back on puts that key back.
const OFF: &str = "off";

/// The word that turns a shortcut back on.
const ON: &str = "on";

/// The emergency key. Never changed by asking, only in the Settings window.
pub const STOP_ID: &str = "stop_everything";

/// Sent when a shortcut was changed by asking, so an open Settings page reads
/// the list again instead of saving its old one over the change.
pub const HOTKEYS_EVENT: &str = "hotkeys-changed";

/// `Some(the key it had)` when a stored value means "turned off".
fn off_value(saved: &str) -> Option<&str> {
    if saved == OFF {
        Some("")
    } else {
        saved.strip_prefix("off:")
    }
}

/// One bindable action: what it is called, what it does, and what it was.
pub struct Action {
    /// Stable id. Persisted, so it must not change.
    pub id: &'static str,
    /// What the Settings window calls it.
    pub label: &'static str,
    /// The shipped binding, and what Reset returns to. Empty: OFF until the
    /// owner picks a key (the Jarvis Live key, the owner's decision of
    /// 2026-09-28) - Reset turns it off again.
    pub default: &'static str,
    /// One line of why, shown under the label.
    pub hint: &'static str,
}

/// Every action that can be bound, in the order Settings lists them.
pub const ACTIONS: &[Action] = &[
    Action {
        id: "toggle_quickbar",
        label: "Show or hide the Atlas bar",
        default: "Alt+Space",
        hint: "From anywhere, whatever program is in front.",
    },
    Action {
        id: "ingest_clipboard",
        label: "Attach the clipboard",
        default: "Super+Shift+J",
        hint: "Put whatever is on the clipboard into the bar as context.",
    },
    Action {
        // The id stays `capture_screen`: it is what an owner's saved key is
        // stored under. Since 2026-09-29 it is "Look at this" (the owner's
        // decision of 2026-09-28, docs/SCREEN-DESIGN.md section 1): the PC
        // looks at the window in front, keeps only its words for the
        // question, and never saves a picture (look.rs).
        id: "capture_screen",
        label: "Look at this",
        default: "Alt+Shift+S",
        // Worth keeping on screen: it is the first thing anyone tries to set
        // this to, and the failure is silent and confusing.
        hint: "Jarvis looks at the window in front, once, then you ask about it. Nothing is saved. Not Win+Shift+S — the Snipping Tool owns that at the shell level.",
    },
    Action {
        id: "quick_note",
        // Not "to Logseq": the quickbar arms Logseq only when this PC is set
        // up for it, and otherwise the first note app it is set up for
        // (main.js, "quick-note-summon").
        label: "Quick note",
        default: "Alt+Shift+N",
        hint: "Open the Atlas bar ready to file a note - to Logseq, or else the first note app this PC is set up for.",
    },
    Action {
        id: "toggle_widget",
        label: "Show or hide the widget",
        default: "Alt+Shift+W",
        hint: "The desktop pane with the meters and the gates.",
    },
    Action {
        id: "stop_everything",
        label: "Stop everything",
        // With Jarvis's other Alt+Shift keys, and on no Windows shortcut:
        // Windows has no Alt+Shift+letter of its own, and the Escape
        // combinations are taken (Ctrl+Shift+Esc is Task Manager, Alt+Esc
        // switches windows). Word's "mark index entry" is the one program
        // shortcut it shadows. backend/README.md, "Stop everything".
        default: "Alt+Shift+X",
        hint: "Stops Jarvis talking and anything it is doing on the screen or the phone, at once. Asks nothing first; approves nothing.",
    },
    Action {
        id: "toggle_floating",
        label: "Show or hide the floating face",
        // Same family as the rest ("Windows has no Alt+Shift+letter of its
        // own", above) - F for "floating", and free: nothing else here
        // uses it.
        default: "Alt+Shift+F",
        hint: "The small always-on-top window with just Jarvis's face - no chat box. Off by default.",
    },
    Action {
        // talk_type.rs: the one action that also reads key-up (lib.rs).
        id: "talk_to_type",
        label: "Talk-to-type",
        // T for "type", in the same Alt+Shift family as the rest. Word, for
        // one, uses Alt+Shift+T to insert the time; rebind it if that
        // matters more.
        default: "Alt+Shift+T",
        hint: "Hold it and speak, then let go: Jarvis types what you said into the program in front. A quick tap keeps it listening until you press it again. Works once talk-to-type is on (Settings, Voice).",
    },
    Action {
        id: "toggle_watch",
        label: "Start or stop Watch with me",
        // OFF until the owner picks a key (the design's "an optional key
        // (Alt+Shift+V, unbound by default)"). Alt+Shift+V is suggested in
        // the hint: the same family as the others, and nothing here uses V.
        default: "",
        hint: "Off until you pick a key - Alt+Shift+V is free for it. Starting is held while the connection is catching up or App lock would ask; stopping never is.",
    },
    Action {
        id: "toggle_live",
        label: "Start or end Jarvis Live",
        // OFF until the owner picks a key (the owner's decision of
        // 2026-09-28, the Jarvis Live extras). Alt+Shift+L is suggested in
        // the hint: the same family as the others, and nothing here uses L.
        default: "",
        hint: "Off until you pick a key - Alt+Shift+L is free for it. Starting is held while the connection is catching up or App lock would ask; ending never is.",
    },
    // Clipboard history (Pillar 14B, clipboard_time_machine.rs): the C of the
    // Alt+Shift family, and free - nothing else here uses it. The key only
    // OPENS the drawer; the history itself is a separate switch inside it,
    // off until the owner turns it on, and nothing is captured before that.
    Action {
        id: "clipboard_time_machine",
        label: "Clipboard history",
        default: "Alt+Shift+C",
        hint: "Open the clipboard history drawer at the Jarvis bar. History is off until you turn it on there - nothing is kept before that, and it is all forgotten on the next lock.",
    },
];

/// The key the Live hotkey's hint suggests. Checked below to be free of every
/// other action's shipped key.
pub const LIVE_SUGGESTED: &str = "Alt+Shift+L";

/// The action whose default key is `Alt+Space` (the one that summons the bar).
/// The startup retry watches THIS action, by id, so an owner who moved the key
/// is retried on the key they chose rather than on the id's old default.
pub const SUMMON_ID: &str = "toggle_quickbar";

/// The bounded startup retry, in milliseconds (2 s / 6 s / 15 s).
///
/// Why bounded: a global hotkey at login competes with every other Run-key
/// program, and the loser is decided by Windows' ordering - not by anything
/// this app can control. Waiting longer does not make another program let go;
/// three attempts cover the logon rush and then we stop and tell the owner,
/// instead of holding a thread or pretending the key works.
pub const RETRY_DELAYS_MS: [u64; 3] = [2_000, 6_000, 15_000];

/// The event the Settings page listens on while it is open.
pub const ALT_SPACE_EVENT: &str = "alt-space-state";

/// What the desktop should believe about `Alt+Space` right now, and why.
///
/// `registered` is the OS's answer (the plugin's own live registry - not a
/// saved preference). `attempts` counts the retries actually made, so the page
/// can say "tried twice" honestly; `reason` keeps the last OS refusal so
/// opening Settings after the retries still explains WHY, not merely that it
/// is not working.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct AltSpaceStatus {
    pub registered: bool,
    pub attempts: u8,
    pub accelerator: String,
    pub reason: String,
    /// The owner turned this shortcut off, so nothing is wrong and nothing
    /// is retried.
    pub off: bool,
}

impl Default for AltSpaceStatus {
    fn default() -> Self {
        Self {
            registered: false,
            attempts: 0,
            accelerator: "Alt+Space".to_string(),
            reason: String::new(),
            off: false,
        }
    }
}

/// The managed state: last known status, shared by startup, the watcher and
/// the two commands. One mutex, no async lock - every write is a few fields.
#[derive(Default)]
pub struct AltSpaceState(std::sync::Mutex<AltSpaceStatus>);

impl AltSpaceState {
    pub fn snapshot(&self) -> AltSpaceStatus {
        self.0
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
            .clone()
    }

    fn replace(&self, next: AltSpaceStatus) -> AltSpaceStatus {
        *self
            .0
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner()) = next.clone();
        next
    }
}

/// Is one registration attempt even needed?
///
/// Pulled out so the rule has a test without a window: `RegisterHotKey` on a
/// combination this process already owns fails, and re-registering would look
/// like a fresh conflict with ourselves. The startup retry and the Re-claim
/// button both ask this question first.
pub fn claim_needed(already_registered: bool) -> bool {
    !already_registered
}

/// The bounded retry state machine, with the attempt and the wait INJECTED.
///
/// Pure on purpose: the tests drive it with a closure that fails twice and
/// succeeds on the third call and with a fake wait, so no test sleeps 2+6+15
/// seconds, no test needs a window, and the timing array itself is asserted.
/// Returns `(registered, retries_made, last_reason)`.
pub fn retry_alt_space<F, W>(mut attempt: F, mut wait: W) -> (bool, u8, Option<String>)
where
    F: FnMut() -> Result<(), String>,
    W: FnMut(u64),
{
    let mut retries: u8 = 0;
    let mut reason: Option<String> = None;
    for delay in RETRY_DELAYS_MS {
        wait(delay);
        retries = retries.saturating_add(1);
        match attempt() {
            Ok(()) => return (true, retries, None),
            Err(err) => reason = Some(err),
        }
    }
    (false, retries, reason)
}

/// The accelerator currently configured for the summon action.
fn summon_accelerator(app: &AppHandle) -> String {
    configured(app).get(SUMMON_ID).cloned().unwrap_or_default()
}

/// Is the configured summon key bound by THIS process right now?
fn summon_is_registered(app: &AppHandle) -> bool {
    let accel = summon_accelerator(app);
    match parse(&accel) {
        Ok(shortcut) => app.global_shortcut().is_registered(shortcut),
        Err(_) => false,
    }
}

/// One attempt to bind the summon key, without touching any other accelerator.
///
/// This is what the retries and the Re-claim button call: it never
/// unregisters the other four shortcuts (a failed `Alt+Space` must not cost
/// the owner the working ones), and it never registers a key this process
/// already owns.
pub fn summon_registration_once(app: &AppHandle) -> Result<(), String> {
    let accel = summon_accelerator(app);
    if accel.trim().is_empty() {
        return Err("no key is set for the Jarvis bar.".to_string());
    }
    let shortcut = parse(&accel)?;
    let manager = app.global_shortcut();
    if manager.is_registered(shortcut) {
        return Ok(());
    }
    manager.register(shortcut).map_err(|err| err.to_string())
}

/// The status the rest of the app reads: OS truth + the last reason.
fn current_status(app: &AppHandle) -> AltSpaceStatus {
    let state = app.state::<AltSpaceState>();
    let previous = state.snapshot();
    if turned_off(app).contains_key(SUMMON_ID) {
        return state.replace(AltSpaceStatus {
            registered: false,
            attempts: previous.attempts,
            accelerator: action_default(SUMMON_ID),
            reason: String::new(),
            off: true,
        });
    }
    let registered = summon_is_registered(app);
    let mut next = AltSpaceStatus {
        registered,
        attempts: previous.attempts,
        accelerator: summon_accelerator(app),
        reason: if registered {
            String::new()
        } else if previous.reason.is_empty() {
            "another program currently owns it".to_string()
        } else {
            previous.reason
        },
        off: false,
    };
    if next.accelerator.trim().is_empty() {
        next.accelerator = action_default(SUMMON_ID);
    }
    state.replace(next)
}

/// The shipped default for an id, for the "nothing saved" case.
fn action_default(id: &str) -> String {
    action(id)
        .map(|a| a.default.to_string())
        .unwrap_or_default()
}

/// One attempt, with the managed state updated and the event emitted.
fn attempt_and_record(app: &AppHandle) -> AltSpaceStatus {
    let (registered, reason) = match summon_registration_once(app) {
        Ok(()) => (true, String::new()),
        Err(err) => (false, err),
    };
    let state = app.state::<AltSpaceState>();
    let previous = state.snapshot();
    let next = AltSpaceStatus {
        registered,
        attempts: previous.attempts.saturating_add(1),
        accelerator: summon_accelerator(app),
        reason,
        off: false,
    };
    let next = state.replace(next);
    let _ = app.emit(ALT_SPACE_EVENT, &next);
    next
}

/// The startup hook: seed the state from `apply()`'s verdict and, when the
/// summon key was refused, spawn the bounded retries on the existing Tauri
/// async runtime.
///
/// It never waits, never panics and never blocks setup: a refused hotkey must
/// not stop the tray, the event stream or the windows from coming up. The tray
/// stays the fallback, exactly as before this change.
///
/// `settled` runs once, when it is known whether the summon key was bound:
/// at once, or after the last retry.
pub fn start_alt_space_watch(
    app: &AppHandle,
    bound: &[Bound],
    settled: impl FnOnce(&AppHandle, bool) + Send + 'static,
) {
    if turned_off(app).contains_key(SUMMON_ID) {
        let _ = app.emit(ALT_SPACE_EVENT, &current_status(app));
        // Turned off on purpose: nothing to warn about for this key.
        settled(app, true);
        return;
    }
    let verdict = bound.iter().find(|b| b.id == SUMMON_ID);
    let state = app.state::<AltSpaceState>();
    let status = match verdict {
        Some(row) => AltSpaceStatus {
            registered: row.registered,
            attempts: 0,
            accelerator: if row.accelerator.is_empty() {
                row.default.clone()
            } else {
                row.accelerator.clone()
            },
            reason: if row.registered {
                String::new()
            } else {
                row.error
                    .clone()
                    .unwrap_or_else(|| "another program currently owns it".to_string())
            },
            off: false,
        },
        None => AltSpaceStatus {
            registered: false,
            attempts: 0,
            accelerator: action_default(SUMMON_ID),
            reason: "the summon action is missing from this build".to_string(),
            off: false,
        },
    };
    // A key that already bound is finished: no retry, no second registration.
    if status.registered {
        let status = state.replace(status);
        let _ = app.emit(ALT_SPACE_EVENT, &status);
        settled(app, true);
        return;
    }
    let status = state.replace(status);
    let _ = app.emit(ALT_SPACE_EVENT, &status);
    let handle = app.clone();
    tauri::async_runtime::spawn(async move {
        let mut registered = false;
        for delay in RETRY_DELAYS_MS {
            tokio::time::sleep(std::time::Duration::from_millis(delay)).await;
            if turned_off(&handle).contains_key(SUMMON_ID) {
                registered = true; // off now: no warning about it
                break;
            }
            let next = attempt_and_record(&handle);
            if next.registered {
                registered = true;
                break;
            }
        }
        settled(&handle, registered);
    });
}

/// Read the current state (the Settings page calls this when it opens).
#[tauri::command]
pub fn alt_space_status(app: AppHandle) -> AltSpaceStatus {
    current_status(&app)
}

/// The [Re-claim Alt+Space] button: ONE fresh attempt, never a rebind and
/// never a change to another key.
///
/// If the key is already ours this returns the current state without calling
/// the OS - the same "do not re-register an owned key" rule as the retry.
#[tauri::command]
pub fn reclaim_alt_space(app: AppHandle) -> AltSpaceStatus {
    if turned_off(&app).contains_key(SUMMON_ID) || !claim_needed(summon_is_registered(&app)) {
        return current_status(&app);
    }
    attempt_and_record(&app)
}

/// The key the Watch with me hotkey's hint suggests (same check).
pub const WATCH_SUGGESTED: &str = "Alt+Shift+V";

fn action(id: &str) -> Option<&'static Action> {
    ACTIONS.iter().find(|a| a.id == id)
}

/// What happened when one binding was offered to the OS.
///
/// `registered` is true when the OS accepted it; false means another
/// application owns the key, and `error` then says why in the OS's words.
///
/// `Type` is the pilot's (2026-11-16): it lets `bindings_js` write the field
/// names and types into `jarvis-desktop/src/bindings.js`, so the Settings page
/// reads them from Rust instead of from a copy a person typed. The per-FIELD
/// doc comments that used to say the same two sentences had to move up here:
/// the JSDoc exporter writes a field's docs as `/** ... */` INSIDE the one
/// comment block that describes the whole type, and the inner `*/` closes the
/// outer comment early, so the generated file did not parse. Worth knowing
/// before the other 592 commands are considered.
#[derive(Debug, Clone, Serialize, Deserialize, specta::Type)]
pub struct Bound {
    pub id: String,
    pub label: String,
    pub hint: String,
    pub accelerator: String,
    pub default: String,
    pub registered: bool,
    pub error: Option<String>,
}

/// The live bindings, and the verdict on each from the last apply.
#[derive(Default)]
pub struct HotkeyState(std::sync::Mutex<Vec<Bound>>);

impl HotkeyState {
    pub fn snapshot(&self) -> Vec<Bound> {
        self.0
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
            .clone()
    }

    fn replace(&self, next: Vec<Bound>) {
        *self
            .0
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner()) = next;
    }
}

/// Parses an accelerator, refusing the two shapes that cannot be undone.
///
/// The modifier rule is the important one. Everything else here is the
/// plugin's own parser; this only adds the constraint it does not have.
pub fn parse(accelerator: &str) -> Result<Shortcut, String> {
    let text = accelerator.trim();
    if text.is_empty() {
        return Err("no keys".to_string());
    }
    let shortcut = Shortcut::from_str(text)
        .map_err(|_| format!("`{text}` is not a combination this build understands"))?;
    if shortcut.mods.is_empty() {
        return Err(format!(
            "`{text}` has no modifier. A global hotkey without one swallows that \
             key everywhere on the machine, including in the box you would use \
             to change it back."
        ));
    }
    Ok(shortcut)
}

/// The bindings as configured: the store's values where present, defaults
/// where not, and defaults again for anything the store holds that no longer
/// parses.
///
/// When a build ships a NEW action whose default lands on a key the owner
/// already saved, by hand, for something else, that something else keeps the
/// key: this new, never-chosen action comes back empty (unbound) instead.
/// The owner made a real choice for the old action; nobody chose the new
/// default yet, so it is not the new action's place to fight for it. Without
/// this, `set_hotkeys` (which starts from this map) would see the same
/// collision on every save and refuse ALL of them - not just the one that
/// actually clashes - until the owner noticed and moved one by hand (bug
/// audit 2026-09-27, desktop-rust finding #7). A default never fights another
/// default, though: two untouched defaults landing on the same key is a build
/// mistake, and stays a loud `validate` error like any other duplicate.
pub fn configured(app: &AppHandle) -> BTreeMap<String, String> {
    let stored = app
        .store(commands::SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get(STORE_KEY));

    let mut out = BTreeMap::new();
    let mut on_default: std::collections::BTreeSet<String> = std::collections::BTreeSet::new();
    for spec in ACTIONS {
        let saved = stored
            .as_ref()
            .and_then(|v| v.get(spec.id))
            .and_then(|v| v.as_str())
            .map(str::to_owned);
        // A saved value that no longer parses falls back rather than leaving
        // the action unbindable — a build that drops a key name should not
        // strand someone with a dead shortcut and no way to see why.
        let accel = match saved {
            // Turned off by the owner: blank, and no default comes back.
            Some(text) if off_value(&text).is_some() => String::new(),
            Some(text) if parse(&text).is_ok() => text,
            _ => {
                on_default.insert(spec.id.to_string());
                spec.default.to_string()
            }
        };
        out.insert(spec.id.to_string(), accel);
    }

    resolve_default_clashes(&mut out, &on_default);
    out
}

/// The actions the owner turned off, each with the key it had.
pub fn turned_off(app: &AppHandle) -> BTreeMap<String, String> {
    let stored = app
        .store(commands::SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get(STORE_KEY));
    ACTIONS
        .iter()
        .filter_map(|spec| {
            let saved = stored.as_ref()?.get(spec.id)?.as_str()?;
            off_value(saved).map(|had| (spec.id.to_string(), had.to_string()))
        })
        .collect()
}

/// The key "on" gives an action that has none to go back to.
fn first_key(spec: &Action) -> String {
    match spec.id {
        "toggle_live" => LIVE_SUGGESTED.to_string(),
        "toggle_watch" => WATCH_SUGGESTED.to_string(),
        _ => spec.default.to_string(),
    }
}

/// Works a change out without touching the store or Windows. `current` is the
/// configured set and `off` the turned-off actions. A change is a combination,
/// `off`, `on`, or blank (which leaves a turned-off action off).
fn plan(
    current: &BTreeMap<String, String>,
    off: &BTreeMap<String, String>,
    changes: &BTreeMap<String, String>,
) -> (BTreeMap<String, String>, BTreeMap<String, String>) {
    let mut next = current.clone();
    let mut off = off.clone();
    for (id, value) in changes {
        // Ids this build does not have are ignored.
        let Some(spec) = action(id) else { continue };
        let value = value.trim();
        let held = current.get(id).filter(|key| !key.is_empty()).cloned();
        if value.eq_ignore_ascii_case(OFF) {
            let had = off.get(id).cloned().or(held).unwrap_or_default();
            off.insert(id.clone(), had);
            next.insert(id.clone(), String::new());
        } else if value.eq_ignore_ascii_case(ON) {
            let key = off
                .remove(id)
                .filter(|key| !key.is_empty())
                .or(held)
                .unwrap_or_else(|| first_key(spec));
            next.insert(id.clone(), key);
        } else if !(value.is_empty() && off.contains_key(id)) {
            off.remove(id);
            next.insert(id.clone(), value.to_string());
        }
    }
    (next, off)
}

/// Blanks a DEFAULTED id's entry when it collides with another id's own
/// explicitly-saved entry. Two ids that are both defaulted are left to
/// collide loudly if they do - that is a build mistake, not this to paper
/// over, and `validate` already reports it. Pulled out of [`configured`] so
/// the resolution itself can be tested without an `AppHandle`.
fn resolve_default_clashes(
    bindings: &mut BTreeMap<String, String>,
    on_default: &std::collections::BTreeSet<String>,
) {
    for id in on_default {
        let Some(Ok(shortcut)) = bindings.get(id).map(|a| parse(a)) else {
            continue;
        };
        let clash = bindings.iter().any(|(other_id, accel)| {
            other_id != id
                && !on_default.contains(other_id)
                && parse(accel).is_ok_and(|s| s == shortcut)
        });
        if clash {
            bindings.insert(id.clone(), String::new());
        }
    }
}

/// Writes the bindings, having already checked they are sane.
fn persist(
    app: &AppHandle,
    bindings: &BTreeMap<String, String>,
    off: &BTreeMap<String, String>,
) -> Result<(), String> {
    let mut saved = bindings.clone();
    for (id, had) in off {
        let value = if had.is_empty() {
            OFF.to_string()
        } else {
            format!("{OFF}:{had}")
        };
        saved.insert(id.clone(), value);
    }
    let store = app
        .store(commands::SETTINGS_STORE)
        .map_err(|e| format!("settings store unavailable: {e}"))?;
    store.set(
        STORE_KEY,
        serde_json::to_value(saved).map_err(|e| e.to_string())?,
    );
    store
        .save()
        .map_err(|e| format!("could not write the settings store: {e}"))
}

/// Rejects a set that cannot be bound, before anything is written or
/// unregistered.
///
/// Validating the whole set first matters: `apply` starts by dropping every
/// existing binding, so a failure discovered halfway through would leave the
/// user with fewer working hotkeys than they had.
fn validate(bindings: &BTreeMap<String, String>) -> Result<(), String> {
    let mut seen: BTreeMap<String, &str> = BTreeMap::new();
    for (id, accel) in bindings {
        // default lost to another action's own saved key (finding #7) - not
        // a real gap to reject. Nothing else in this build can produce a
        // blank entry: the recording UI only ever writes a real combination.
        if accel.is_empty() {
            continue;
        }
        parse(accel)
            .map_err(|e| format!("{}: {e}", action(id).map_or(id.as_str(), |a| a.label)))?;
        // Compare the parsed form, so `Alt+Space` and `alt+space` collide as
        // they will in the OS rather than passing as two different strings.
        let key = format!("{:?}", parse(accel).unwrap());
        if let Some(other) = seen.insert(key, id) {
            let (a, b) = (
                action(other).map_or(other, |a| a.label),
                action(id).map_or(id.as_str(), |a| a.label),
            );
            return Err(format!(
                "`{accel}` is on both {a} and {b}. One combination cannot run two actions."
            ));
        }
    }
    Ok(())
}

/// Drops every binding and puts the configured set back, recording the verdict
/// on each.
///
/// Returns the verdicts rather than an error: a refused accelerator is a normal
/// outcome on a machine with a launcher installed, and the caller's job is to
/// show which ones took rather than to fail.
pub fn apply(app: &AppHandle) -> Vec<Bound> {
    let bindings = configured(app);
    let off = turned_off(app);
    let manager = app.global_shortcut();
    // Unregister everything first. Re-registering an accelerator that is
    // already held by this process is itself an error, so a partial update
    // would report a conflict against ourselves.
    let _ = manager.unregister_all();

    let mut out = Vec::with_capacity(ACTIONS.len());
    for spec in ACTIONS {
        let accel = bindings
            .get(spec.id)
            .cloned()
            .unwrap_or_else(|| spec.default.to_string());

        // Turned off by the owner: nothing to register, and nothing is wrong.
        if off.contains_key(spec.id) {
            out.push(Bound {
                id: spec.id.to_string(),
                label: spec.label.to_string(),
                hint: spec.hint.to_string(),
                accelerator: String::new(),
                default: spec.default.to_string(),
                registered: false,
                error: None,
            });
            continue;
        }

        // `configured` already left this one blank because its default lost
        // to another action's own saved key. Registering it anyway would
        // just be refused by the OS, and the notification in lib.rs would
        // wrongly blame "another application" for a fight Jarvis itself
        // caused (finding #7) - so this never reaches `manager.register`.
        // Off by default and the owner has not picked a key: nothing to
        // register, and nothing is wrong (no error to show).
        if accel.is_empty() && spec.default.is_empty() {
            out.push(Bound {
                id: spec.id.to_string(),
                label: spec.label.to_string(),
                hint: spec.hint.to_string(),
                accelerator: String::new(),
                default: String::new(),
                registered: false,
                error: None,
            });
            continue;
        }
        if accel.is_empty() {
            let holder = ACTIONS.iter().find(|other| {
                other.id != spec.id
                    && bindings
                        .get(other.id)
                        .and_then(|a| parse(a).ok())
                        .zip(parse(spec.default).ok())
                        .is_some_and(|(a, b)| a == b)
            });
            let reason = match holder {
                Some(other) => format!(
                    "`{}` is already {}'s own key. Give this one a different one in Settings.",
                    spec.default, other.label
                ),
                None => format!("`{}` is already used elsewhere.", spec.default),
            };
            out.push(Bound {
                id: spec.id.to_string(),
                label: spec.label.to_string(),
                hint: spec.hint.to_string(),
                accelerator: String::new(),
                default: spec.default.to_string(),
                registered: false,
                error: Some(reason),
            });
            continue;
        }

        let (registered, error) = match parse(&accel) {
            Ok(shortcut) => match manager.register(shortcut) {
                Ok(()) => {
                    println!("[jarvis] hotkey {} = {accel} registered", spec.id);
                    (true, None)
                }
                Err(err) => {
                    eprintln!("[jarvis] hotkey {} = {accel} refused: {err}", spec.id);
                    (false, Some(err.to_string()))
                }
            },
            Err(err) => (false, Some(err)),
        };
        out.push(Bound {
            id: spec.id.to_string(),
            label: spec.label.to_string(),
            hint: spec.hint.to_string(),
            accelerator: accel,
            default: spec.default.to_string(),
            registered,
            error,
        });
    }

    app.state::<HotkeyState>().replace(out.clone());
    out
}

/// Re-labels the tray rows that print a hotkey, after the keys were applied.
///
/// DEFERRED TO THE EVENT LOOP, and never called from [`apply`] itself. `apply`
/// also runs during setup, before that loop is turning, and touching the native
/// menu from there HANGS the main thread: the app came up with its windows,
/// registered its hotkeys, and never reached the line that starts the backend -
/// the tray re-labelling was the last thing it did (found 2026-10-08 by running
/// the built app with its output captured and A/B-ing it against the previous
/// build). Re-labelling is only needed when a key actually CHANGED, and that
/// only happens from the two commands below, which run off the loop.
fn relabel_tray(app: &AppHandle) {
    let handle = app.clone();
    if let Err(err) = app.run_on_main_thread(move || crate::tray::hotkeys_changed(&handle)) {
        eprintln!("[jarvis] could not re-label the tray rows: {err}");
    }
}

/// Which action a fired shortcut belongs to, or `None` if it is not ours.
///
/// Resolved against the LIVE bindings rather than a startup snapshot, which is
/// the whole reason this is a lookup and not five comparisons against captured
/// values: those would keep firing the old actions after a rebind.
pub fn action_for(app: &AppHandle, fired: &Shortcut) -> Option<&'static str> {
    for bound in app.state::<HotkeyState>().snapshot() {
        if parse(&bound.accelerator).is_ok_and(|s| &s == fired) {
            return action(&bound.id).map(|a| a.id);
        }
    }
    None
}

// ---------------------------------------------------------------------------
// Commands
// ---------------------------------------------------------------------------

/// The bindings and their current verdicts, for the Settings window.
#[tauri::command]
pub fn get_hotkeys(app: AppHandle) -> Vec<Bound> {
    let live = app.state::<HotkeyState>().snapshot();
    if live.is_empty() {
        // Nothing has been applied yet: describe the configuration without
        // claiming anything about whether it bound.
        return configured(&app)
            .into_iter()
            .filter_map(|(id, accelerator)| {
                action(&id).map(|spec| Bound {
                    id,
                    label: spec.label.to_string(),
                    hint: spec.hint.to_string(),
                    accelerator,
                    default: spec.default.to_string(),
                    registered: false,
                    error: Some("not applied yet".to_string()),
                })
            })
            .collect();
    }
    live
}

/// Saves a new set and re-registers immediately.
///
/// Validation happens before anything is written OR unregistered, so a rejected
/// set leaves the machine exactly as it was.
#[tauri::command]
#[specta::specta]
pub fn set_hotkeys(
    app: AppHandle,
    bindings: BTreeMap<String, String>,
) -> Result<Vec<Bound>, String> {
    save(&app, &bindings)
}

/// The one way a change is kept: worked out, checked whole, written, applied.
fn save(app: &AppHandle, changes: &BTreeMap<String, String>) -> Result<Vec<Bound>, String> {
    // Any action not sent keeps what it has, so an older Settings page cannot
    // silently drop one.
    let (next, off) = plan(&configured(app), &turned_off(app), changes);
    validate(&next)?;
    persist(app, &next, &off)?;
    let out = apply(app);
    relabel_tray(app);
    Ok(out)
}

/// ONE shortcut, changed by asking: the Atlas bar calls this for the PC's
/// `app_setting`. `keys` is `on`, `off` or a combination. Stop everything is
/// never changed this way, and a combination Windows refuses is not kept.
#[tauri::command]
pub fn set_shortcut(app: AppHandle, id: String, keys: String) -> Result<Vec<Bound>, String> {
    let spec = action(&id).ok_or_else(|| "There is no shortcut by that name.".to_string())?;
    if spec.id == STOP_ID {
        return Err("Stop everything keeps its key. Change it in Settings, Shortcuts.".to_string());
    }
    let before = (configured(&app), turned_off(&app));
    let out = save(&app, &BTreeMap::from([(id.clone(), keys)]))?;
    let refused = out
        .iter()
        .find(|row| row.id == id && !row.registered && !row.accelerator.is_empty())
        .map(|row| row.accelerator.clone());
    if let Some(wanted) = refused {
        persist(&app, &before.0, &before.1)?;
        apply(&app);
        relabel_tray(&app);
        return Err(format!(
            "Windows would not give Atlas {wanted}: another program holds it. Nothing changed."
        ));
    }
    let _ = app.emit(HOTKEYS_EVENT, ());
    Ok(out)
}

/// Puts every binding back to what the app shipped with.
#[tauri::command]
pub fn reset_hotkeys(app: AppHandle) -> Result<Vec<Bound>, String> {
    let defaults: BTreeMap<String, String> = ACTIONS
        .iter()
        .map(|a| (a.id.to_string(), a.default.to_string()))
        .collect();
    persist(&app, &defaults, &BTreeMap::new())?;
    let out = apply(&app);
    relabel_tray(&app);
    Ok(out)
}

// ---------------------------------------------------------------------------
// The generated bindings (the one-command pilot, 2026-11-16)
// ---------------------------------------------------------------------------

/// What `set_hotkeys` looks like from JavaScript, generated from THIS signature
/// by `specta` - the argument names, their types and the shape of the answer.
///
/// ONE command, on purpose: the pilot's whole question is whether a generated
/// binding catches a page that disagrees with Rust, and one command answers it.
/// Every other command stays hand-written `invoke(...)` until that answer is in.
///
/// It lives in the library rather than in the exporter binary because
/// `collect_commands!` resolves the hidden macro `#[tauri::command]` plants
/// beside the function, and that macro is not visible from another crate.
pub fn bindings_js() -> String {
    let scratch = std::env::temp_dir().join(format!("jarvis-bindings-{}", std::process::id()));
    std::fs::create_dir_all(&scratch).expect("a scratch folder for the export");
    let fresh = scratch.join("bindings.js");
    tauri_specta::Builder::<tauri::Wry>::new()
        .commands(tauri_specta::collect_commands![set_hotkeys])
        .export(specta_typescript::JSDoc::default(), &fresh)
        .expect("exporting the hotkey bindings");
    let mut out = std::fs::read_to_string(&fresh).expect("reading back what was exported");
    let _ = std::fs::remove_dir_all(&scratch);
    // The exporter writes the npm specifier its own docs assume: a TypeScript
    // app with `@tauri-apps/api` installed. This page has neither a bundler nor
    // `node_modules` - it is loaded straight off disk by the webview - so that
    // bare specifier cannot resolve, and a `<script type="importmap">` is not an
    // option either (`tests/csp-inline.mjs` pins settings.html to ONE inline
    // script and that count is never raised). So the generator points it at the
    // local shim over the `window.__TAURI__` global Tauri already injects
    // (`withGlobalTauri`). Done HERE, in the generator, rather than by editing
    // the file afterwards: a hand edit to a generated file is exactly the drift
    // this pilot is trying to end.
    out = out.replace("\"@tauri-apps/api/core\"", "\"./tauri-api-core.js\"");
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_modifier_is_required() {
        // The rule that cannot be walked back from inside the app: a bare key
        // as a global hotkey swallows that key everywhere, including in the
        // field you would use to change it.
        assert!(parse("S").is_err());
        assert!(parse("F5").is_err());
        assert!(parse("Space").is_err());
        assert!(parse("Alt+Space").is_ok());
        assert!(parse("Super+Shift+J").is_ok());
    }

    #[test]
    fn nonsense_is_refused_without_panicking() {
        assert!(parse("").is_err());
        assert!(parse("   ").is_err());
        assert!(parse("Alt+").is_err());
        assert!(parse("Ctrl+Banana").is_err());
    }

    #[test]
    fn every_shipped_default_parses_and_carries_a_modifier() {
        // A default that does not parse would be unbindable on a fresh install
        // and nothing else in the build would notice. An empty default is an
        // action that is OFF until the owner picks a key (Jarvis Live).
        for spec in ACTIONS.iter().filter(|a| !a.default.is_empty()) {
            parse(spec.default)
                .unwrap_or_else(|e| panic!("default for {} does not parse: {e}", spec.id));
        }
    }

    #[test]
    fn the_defaults_do_not_collide() {
        let defaults: BTreeMap<String, String> = ACTIONS
            .iter()
            .map(|a| (a.id.to_string(), a.default.to_string()))
            .collect();
        validate(&defaults).expect("the shipped defaults conflict with each other");
    }

    /// Bug audit 2026-09-27, finding #7: a build-shipped default must not
    /// fight a key the owner already saved for something else, and must
    /// not stop EVERY other save while it does.
    #[test]
    fn a_new_default_loses_to_an_old_saved_key() {
        let mut bindings: BTreeMap<String, String> = ACTIONS
            .iter()
            .map(|a| (a.id.to_string(), a.default.to_string()))
            .collect();
        // The owner long ago moved "Quick note" onto what is now
        // "toggle_floating"'s shipped default.
        bindings.insert("quick_note".into(), "Alt+Shift+F".into());
        let on_default: std::collections::BTreeSet<String> =
            ["toggle_floating".to_string()].into_iter().collect();

        resolve_default_clashes(&mut bindings, &on_default);

        assert_eq!(bindings["toggle_floating"], "");
        assert_eq!(bindings["quick_note"], "Alt+Shift+F");
        // The clash is gone, so the whole set - not just these two ids -
        // validates: every other action's own save is no longer refused.
        validate(&bindings).expect("a resolved clash must not block other saves");
    }

    #[test]
    fn two_untouched_defaults_still_collide_loudly() {
        // Neither side was ever chosen by the owner, so there is no "keep
        // the owner's real choice" case to apply - this is just a build
        // mistake, and it must still be reported, not silently resolved.
        let mut bindings: BTreeMap<String, String> = ACTIONS
            .iter()
            .map(|a| (a.id.to_string(), a.default.to_string()))
            .collect();
        bindings.insert("quick_note".into(), "Alt+Shift+F".into());
        let on_default: std::collections::BTreeSet<String> =
            ["toggle_floating".to_string(), "quick_note".to_string()]
                .into_iter()
                .collect();

        resolve_default_clashes(&mut bindings, &on_default);

        assert_eq!(bindings["toggle_floating"], "Alt+Shift+F");
        assert_eq!(bindings["quick_note"], "Alt+Shift+F");
        assert!(validate(&bindings).is_err());
    }

    #[test]
    fn validate_accepts_a_blank_entry_as_left_unbound_on_purpose() {
        let mut bindings: BTreeMap<String, String> = ACTIONS
            .iter()
            .map(|a| (a.id.to_string(), a.default.to_string()))
            .collect();
        bindings.insert("toggle_floating".into(), String::new());
        validate(&bindings).expect("a blank, resolved entry must not read as \"no keys\"");
    }

    #[test]
    fn a_duplicate_is_named_rather_than_silently_taken() {
        let mut set: BTreeMap<String, String> = ACTIONS
            .iter()
            .map(|a| (a.id.to_string(), a.default.to_string()))
            .collect();
        set.insert("quick_note".into(), "Alt+Space".into());
        let err = validate(&set).expect_err("two actions on one combination were accepted");
        assert!(err.contains("Show or hide the Atlas bar"), "{err}");
        assert!(err.contains("Quick note"), "{err}");
    }

    #[test]
    fn case_does_not_hide_a_duplicate() {
        // The OS compares the parsed combination, not the string, so these
        // collide there. Catching it here is the difference between a clear
        // message and one action silently never firing.
        let mut set: BTreeMap<String, String> = ACTIONS
            .iter()
            .map(|a| (a.id.to_string(), a.default.to_string()))
            .collect();
        set.insert("quick_note".into(), "alt+space".into());
        assert!(validate(&set).is_err());
    }

    #[test]
    fn stop_everything_ships_on_a_key_of_its_own() {
        let spec = action("stop_everything").expect("the Stop everything hotkey exists");
        assert_eq!(spec.default, "Alt+Shift+X");
        let ours = parse(spec.default).expect("parses");
        // Windows' own combinations: a stop key that opened Task Manager or
        // switched windows instead would fail at the one moment it matters.
        for reserved in [
            "Ctrl+Shift+Escape",
            "Alt+Escape",
            "Alt+Tab",
            "Alt+Shift+Tab",
            "Alt+F4",
            "Super+L",
            "Super+D",
        ] {
            if let Ok(theirs) = Shortcut::from_str(reserved) {
                assert_ne!(ours, theirs, "Stop everything collides with {reserved}");
            }
        }
    }

    /// The owner's decision of 2026-09-28: a PC hotkey to start or end Jarvis
    /// Live, OFF until the owner picks one, Alt+Shift+L suggested.
    #[test]
    fn the_live_key_is_off_until_picked_and_its_suggestion_is_free() {
        let spec = action("toggle_live").expect("the Jarvis Live hotkey exists");
        assert_eq!(spec.default, "", "the Live key must ship OFF");
        assert!(spec.hint.contains(LIVE_SUGGESTED));
        let suggested = parse(LIVE_SUGGESTED).expect("the suggestion parses");
        for other in ACTIONS.iter().filter(|a| !a.default.is_empty()) {
            assert_ne!(
                parse(other.default).unwrap(),
                suggested,
                "the suggested Live key is {}'s shipped key",
                other.label
            );
        }
        // Off, it validates (nothing bound) - and a picked key validates too.
        let mut set: BTreeMap<String, String> = ACTIONS
            .iter()
            .map(|a| (a.id.to_string(), a.default.to_string()))
            .collect();
        validate(&set).expect("the Live key left off must not read as no keys");
        set.insert("toggle_live".into(), LIVE_SUGGESTED.into());
        validate(&set).expect("picking the suggested key is accepted");
        // Picking a key another action already has is refused, by name.
        set.insert("toggle_live".into(), "Alt+Shift+X".into());
        let err = validate(&set).expect_err("a clash with Stop everything was accepted");
        assert!(err.contains("Stop everything"), "{err}");
    }

    /// The owner's decision of 2026-09-28: the Alt+Shift+S key is renamed
    /// "Look at this" (not a second key), and Watch with me's own key is OFF
    /// until picked, Alt+Shift+V suggested.
    #[test]
    fn look_at_this_keeps_its_key_and_watch_with_me_is_off_until_picked() {
        let look = action("capture_screen").expect("the Look at this hotkey exists");
        assert_eq!(look.label, "Look at this");
        assert_eq!(look.default, "Alt+Shift+S", "renamed, not moved");
        assert!(look.hint.contains("Nothing is saved"));
        let watch = action("toggle_watch").expect("the Watch with me hotkey exists");
        assert_eq!(watch.default, "", "the Watch with me key must ship OFF");
        assert!(watch.hint.contains(WATCH_SUGGESTED));
        let suggested = parse(WATCH_SUGGESTED).expect("the suggestion parses");
        for other in ACTIONS.iter().filter(|a| !a.default.is_empty()) {
            assert_ne!(
                parse(other.default).unwrap(),
                suggested,
                "the suggested Watch with me key is {}'s shipped key",
                other.label
            );
        }
        assert_ne!(
            parse(WATCH_SUGGESTED).unwrap(),
            parse(LIVE_SUGGESTED).unwrap(),
            "Live and Watch with me must not suggest the same key"
        );
        let mut set: BTreeMap<String, String> = ACTIONS
            .iter()
            .map(|a| (a.id.to_string(), a.default.to_string()))
            .collect();
        validate(&set).expect("the Watch with me key left off must not read as no keys");
        set.insert("toggle_watch".into(), WATCH_SUGGESTED.into());
        validate(&set).expect("picking the suggested key is accepted");
        // Live and Watch on one key: refused, by name.
        set.insert("toggle_live".into(), WATCH_SUGGESTED.into());
        let err = validate(&set).expect_err("Live and Watch with me on one key were accepted");
        assert!(err.contains("Watch with me"), "{err}");
    }

    #[test]
    fn talk_to_type_ships_on_its_own_key() {
        let spec = action(crate::talk_type::ACTION_ID).expect("the talk-to-type hotkey exists");
        assert_eq!(spec.default, "Alt+Shift+T");
        let ours = parse(spec.default).expect("parses");
        // Actions that ship with no key (Live's hotkey is off until the owner
        // picks one) cannot clash, and an empty string is not a key.
        for other in ACTIONS
            .iter()
            .filter(|a| a.id != spec.id && !a.default.is_empty())
        {
            assert_ne!(
                ours,
                parse(other.default).unwrap(),
                "clashes with {}",
                other.id
            );
        }
    }

    /// Pillar 14B (2026-10-17): the clipboard history drawer's key. It opens
    /// the drawer only - capture is its own switch, off until the owner turns
    /// it on - so a shipped binding here captures nothing by itself.
    #[test]
    fn clipboard_history_ships_on_its_own_key() {
        let spec = action("clipboard_time_machine").expect("the clipboard history hotkey exists");
        assert_eq!(spec.default, "Alt+Shift+C");
        assert!(
            spec.hint.contains("off until you turn it on"),
            "the hint must say the history is off by default"
        );
        let ours = parse(spec.default).expect("parses");
        for other in ACTIONS
            .iter()
            .filter(|a| a.id != spec.id && !a.default.is_empty())
        {
            assert_ne!(
                ours,
                parse(other.default).unwrap(),
                "clashes with {}",
                other.id
            );
        }
    }

    // ---------------------------------------------------------------- R6 --
    // The Alt+Space startup retry + one-click re-claim (2026-10-21).
    //
    // These drive the PURE machine with an injected attempt and an injected
    // wait: no test sleeps 2+6+15 seconds, no test opens a window, and the
    // retry timetable itself is asserted rather than assumed.

    #[test]
    fn the_retry_succeeds_on_the_third_attempt_and_says_three() {
        let mut attempts = 0u8;
        let mut waits: Vec<u64> = Vec::new();
        let (registered, retries, reason) = retry_alt_space(
            || {
                attempts += 1;
                if attempts < 3 {
                    Err(format!("attempt {attempts}: held by another program"))
                } else {
                    Ok(())
                }
            },
            |delay| waits.push(delay),
        );
        assert!(
            registered,
            "third attempt succeeded but the machine said no"
        );
        assert_eq!(retries, 3, "exactly three retries must have been made");
        assert_eq!(attempts, 3, "the registration fn was called three times");
        assert_eq!(waits, vec![2_000, 6_000, 15_000], "the 2/6/15 s timetable");
        assert_eq!(reason, None, "a success must clear the reason");
    }

    #[test]
    fn failing_the_initial_attempt_and_all_three_retries_reports_failure() {
        // initial (index 0, outside the machine) + 3 retries = 4 attempts.
        let mut calls = 1u8;
        let mut waits: Vec<u64> = Vec::new();
        let (registered, retries, reason) = retry_alt_space(
            || {
                calls += 1;
                Err(format!("still held (call {calls})"))
            },
            |delay| waits.push(delay),
        );
        assert!(
            !registered,
            "a key that never bound must report not registered"
        );
        assert_eq!(retries, 3);
        assert_eq!(calls, 4, "the initial failure plus three retries");
        assert_eq!(waits, vec![2_000, 6_000, 15_000]);
        let reason = reason.expect("the last OS refusal must be kept, not dropped");
        assert!(reason.contains("still held"), "reason was {reason:?}");
    }

    #[test]
    fn an_already_registered_key_is_never_registered_again() {
        // The plugin refuses a second registration of a key this process owns,
        // so "re-register anyway" would look like a fresh conflict with
        // ourselves. The startup retry and the Re-claim button both ask first.
        assert!(
            !claim_needed(true),
            "an owned key must not be re-registered"
        );
        assert!(claim_needed(false), "a refused key must be retried");
        // Same rule at the machine's start: nothing to try when it is owned.
        let mut attempts = 0u8;
        let already = true;
        if claim_needed(already) {
            attempts += 1;
        }
        assert_eq!(attempts, 0, "the already-registered path made an attempt");
    }

    #[test]
    fn every_retry_delay_is_bounded_and_ascending() {
        // The brief fixes ~2 s, 6 s, 15 s. A test keeps a later "let us wait a
        // minute" from quietly turning a refused hotkey into a hung startup.
        assert_eq!(RETRY_DELAYS_MS.len(), 3);
        assert_eq!(RETRY_DELAYS_MS[0], 2_000);
        assert_eq!(RETRY_DELAYS_MS[1], 6_000);
        assert_eq!(RETRY_DELAYS_MS[2], 15_000);
        assert!(RETRY_DELAYS_MS.windows(2).all(|pair| pair[0] < pair[1]));
        assert!(RETRY_DELAYS_MS.iter().all(|ms| *ms <= 15_000));
    }

    #[test]
    fn the_summon_action_is_the_one_the_settings_page_reclaims() {
        // The retry watches an action ID, not a key string, so an owner who
        // moved Alt+Space is retried on the key they actually chose.
        let spec = action(SUMMON_ID).expect("the summon action exists");
        assert_eq!(spec.default, "Alt+Space");
        assert_eq!(spec.label, "Show or hide the Atlas bar");
    }

    #[test]
    fn ids_are_unique_and_stable_looking() {
        // They are persisted, so a duplicate id would make one action
        // permanently unsettable.
        let mut seen = std::collections::BTreeSet::new();
        for spec in ACTIONS {
            assert!(seen.insert(spec.id), "duplicate action id {}", spec.id);
            assert!(!spec.label.is_empty());
            assert!(!spec.hint.is_empty());
        }
    }

    fn map(rows: &[(&str, &str)]) -> BTreeMap<String, String> {
        rows.iter()
            .map(|(id, key)| (id.to_string(), key.to_string()))
            .collect()
    }

    #[test]
    fn off_keeps_the_key_and_on_puts_it_back() {
        let current = map(&[("toggle_quickbar", "Control+Shift+Space")]);
        let (next, off) = plan(&current, &map(&[]), &map(&[("toggle_quickbar", "off")]));
        assert_eq!(next["toggle_quickbar"], "");
        assert_eq!(off["toggle_quickbar"], "Control+Shift+Space");
        // A page that sends the blank row back leaves it off.
        let (again, still) = plan(&next, &off, &map(&[("toggle_quickbar", "")]));
        assert_eq!(still, off);
        assert_eq!(again["toggle_quickbar"], "");
        let (back, none) = plan(&next, &off, &map(&[("toggle_quickbar", "on")]));
        assert_eq!(back["toggle_quickbar"], "Control+Shift+Space");
        assert!(none.is_empty());
    }

    #[test]
    fn on_with_nothing_to_go_back_to_uses_the_suggested_key() {
        let current = map(&[("toggle_live", "")]);
        let (next, _) = plan(&current, &map(&[]), &map(&[("toggle_live", "on")]));
        assert_eq!(next["toggle_live"], LIVE_SUGGESTED);
    }

    #[test]
    fn a_stored_off_value_reads_back() {
        assert_eq!(off_value("off"), Some(""));
        assert_eq!(off_value("off:Alt+Space"), Some("Alt+Space"));
        assert_eq!(off_value("Alt+Space"), None);
    }
}
