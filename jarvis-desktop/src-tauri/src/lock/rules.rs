//! The rules behind Windows Hello (lock.rs), with no Tauri in them: which
//! approvals are risky, what counts as loosening a setting, what Windows'
//! answers mean, and what the Brain's hidden lists keep.
//!
//! Split from the commands next door, like `brain/routes.rs`, so these can be
//! compiled and tested without an app, a window or Windows - they are the
//! part a mistake in would quietly weaken the lock.

use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};

/// "Lock again after", in seconds: straight away, 1, 5 and 15 minutes.
pub const RELOCK_CHOICES: [u32; 4] = [0, 60, 300, 900];

/// The shortest "away" that counts. "Straight away" still has to survive the
/// Windows Hello prompt itself taking focus and handing it back, and moving
/// from one Atlas window to another - both are a focus change of a few
/// milliseconds that must not read as the owner leaving.
const GRACE: Duration = Duration::from_secs(3);

/// The phone's own retry pause (BiometricGate.RETRY_DELAY_MS): long enough for
/// a reader another program was holding to be let go.
#[cfg_attr(not(windows), allow(dead_code))] // read only by the Windows `hello` module and the tests
pub(super) const RETRY_DELAY: Duration = Duration::from_millis(600);

// ---------------------------------------------------------------------------
// The words. One place, so every surface says the same thing.
// ---------------------------------------------------------------------------

/// The pages append " - nothing was decided. Try again." to these, so none of
/// them says "nothing was sent" itself - and none may contain the word
/// "already": main.js and widget.js read that word as "someone else answered
/// it" and would stop offering the card.
pub const NOT_CONFIRMED: &str = "Windows Hello did not confirm it was you";
pub const COULD_NOT_SHOW: &str =
    "The Windows Hello check could not be shown just now. Wait a moment";
pub const NOT_SET_UP: &str = "Windows Hello is not set up on this PC, and a lock is on in \
     Settings, so Atlas cannot check it is you. Set up Windows Hello in Windows Settings, \
     Accounts, Sign-in options - a PIN is enough";
/// A risky approval on a PC with no Windows Hello, whatever the settings
/// say: the owner's "no lock, no risky approval" (2026-09-25). The backend
/// says the same, word for word (`jarvis_owner_check.NOT_SET_UP`, checked by
/// `backend/test_owner_check.py`), and the phone the same about its screen
/// lock (`SecurityRules.NO_SCREEN_LOCK`).
pub const NO_HELLO_NO_RISKY: &str = "Windows Hello is not set up on this PC, so Atlas cannot \
     check it is you, and risky approvals are refused until it is. Set up Windows Hello in \
     Windows Settings (Accounts, Sign-in options) to approve risky actions - a PIN is enough";
/// How the refusal starts on screen, as on the phone (`SecurityRules.
/// NO_SCREEN_LOCK` starts "Nothing was approved."; continuity audit
/// 2026-09-26, #6). Not part of [`NO_HELLO_NO_RISKY`] itself, which is the
/// backend's sentence word for word (`jarvis_owner_check.NOT_SET_UP`).
pub const NOTHING_APPROVED: &str = "Nothing was approved.";

/// A refused approval's sentence as the windows show it: "no lock, no
/// risky approval" - whether this app or the backend refused - is led by
/// [`NOTHING_APPROVED`] and ends with a full stop, the phone's shape; any
/// other sentence is passed on as it is.
pub fn not_approved_words(said: &str) -> String {
    let lead = NO_HELLO_NO_RISKY
        .split(", and")
        .next()
        .unwrap_or(NO_HELLO_NO_RISKY);
    let said = said.trim();
    if !said.starts_with(lead) {
        return said.to_string();
    }
    let end = if said.ends_with(['.', '!', '?']) {
        ""
    } else {
        "."
    };
    format!("{NOTHING_APPROVED} {said}{end}")
}

/// Turning a lock ON with nothing to check against would lock the owner out:
/// loosening needs Windows Hello, so there would be no way back.
pub const TURN_ON_NEEDS_HELLO: &str = "Windows Hello is not set up on this PC, so this lock \
     cannot be turned on - it could never be unlocked again. Set up Windows Hello in Windows \
     Settings, Accounts, Sign-in options (a PIN is enough), then try again.";
/// Why the widget did not approve while App lock is on (apps security audit
/// M3). No "already" in it (see above), and it says what happens instead.
pub const WIDGET_APPROVES_IN_BAR: &str = "App lock is on, so approvals are made in the Atlas \
     bar, not the widget. The Atlas bar is opening - approve it there";
/// The same refusal for the HUD, which could not answer an approval at all
/// until 2026-10-16 (the owner's ask: "i should also be able to approve any
/// card from the jarvis hud directly on my desktop"). App lock covers that
/// window too (`Covered::Hud`) - it is hidden while the lock is on - so the
/// rule is belt and braces on the command, exactly as the widget's is, and the
/// sentence names the window the owner actually pressed.
pub const HUD_APPROVES_IN_BAR: &str = "App lock is on, so approvals are made in the Atlas bar, \
     not the Atlas HUD. The Atlas bar is opening - approve it there";
/// Why the widget did not send a note while App lock is on (the owner's
/// decision of 2026-09-26: App lock covers task notes too, like approval
/// notes). A note steers what Atlas does next, so it waits for the unlocked
/// Atlas bar.
pub const WIDGET_NOTES_IN_BAR: &str = "App lock is on, so notes to Atlas are added in the \
     Atlas bar, not the widget. Open the Atlas bar and confirm it is you to add one";
/// Whether a note (to a running task, or kept with a card) is refused
/// because it came from the widget while App lock is on.
pub fn widget_note_refused(from_widget: bool, app_lock: bool) -> bool {
    from_widget && app_lock
}

/// Whether the tray's "Update Atlas to <version>" row must ask Windows Hello
/// before it runs (DEF-045). That row is the one tray action that patches the
/// **live backend**, so while App lock is on it is a sensitive action like the
/// windows themselves: it waits for the lock whenever the owner is away.
///
/// `owner_here` is the same "would App lock ask for Windows Hello now" answer
/// [`may_open`](super::may_open) uses - "Lock again after" has not run out, or
/// a covered window has the keyboard focus. App lock off, or the owner still
/// here: false, and the press runs exactly as it did before the gate existed.
pub fn update_needs_unlock(app_lock: bool, owner_here: bool) -> bool {
    app_lock && !owner_here
}
pub const PRIVATE_STILL_HIDDEN: &str = "What Atlas remembers about you is hidden. Press Show \
     on the Brain's Memory tab and confirm it is you with Windows Hello first.";

/// What the Windows Hello prompt says, per purpose.
pub(super) const UNLOCK_MESSAGE: &str = "Unlock Atlas";
pub(super) const LOOSEN_MESSAGE: &str = "Confirm it is you to loosen Atlas's security settings";
pub(super) const REVEAL_MESSAGE: &str = "Confirm it is you to show what Atlas remembers about you";

// ---------------------------------------------------------------------------
// The settings
// ---------------------------------------------------------------------------

/// Which approvals ask for Windows Hello. Two values and no third: there is no
/// "never", so nothing can store one.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, Default)]
#[serde(rename_all = "lowercase")]
pub enum ApprovalCheck {
    /// The phone's rule - [`is_risky`].
    #[default]
    Risky,
    /// Every approval, risky or not.
    Every,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase", default)]
pub struct Security {
    /// Opening the Atlas bar, the Brain, Settings or the HUD needs Windows
    /// Hello, and the widget approves nothing (its Approve opens the bar).
    pub app_lock: bool,
    /// How long away before the lock asks again. One of [`RELOCK_CHOICES`].
    pub relock_after_secs: u32,
    pub approvals: ApprovalCheck,
    /// The Brain's memory lists and chat history stay hidden until Show passes
    /// Windows Hello (brain_read, brain/history.rs and brain/auto_learn.rs).
    pub private_answers: bool,
    /// "Hide Atlas from screen capture" (the owner, 2026-12-03). Off by
    /// default: hidden windows look black on a remote screen. On, the rule in
    /// `lock::capture_blocked` applies.
    pub hide_from_capture: bool,
}

impl Default for Security {
    fn default() -> Self {
        Self {
            app_lock: false,
            relock_after_secs: 60,
            approvals: ApprovalCheck::Risky,
            private_answers: false,
            hide_from_capture: false,
        }
    }
}

impl Security {
    /// Anything beyond the defaults. With none on, only risky approvals ask
    /// ([`approval_needs_check`]); a PC with no Windows Hello refuses those
    /// either way ([`approval_verdict`]).
    pub fn any_lock_on(&self) -> bool {
        self.app_lock || self.private_answers || self.approvals == ApprovalCheck::Every
    }

    /// Whether a screen capture of Atlas's windows must not show their
    /// content: the desktop's half of the phone's
    /// `SecurityRules.blockScreenCapture`, which is
    /// `s.appLock || s.privateLists` (`jarvis-client/.../data/Security.kt`).
    ///
    /// `owner_here` is whether the owner is at the PC - the same "would App lock
    /// ask for Windows Hello now" test the app lock itself uses
    /// (`lock::app_locked`). Unlocked, the owner is looking at their own screen
    /// and there is nothing to keep from a capture they asked for.
    ///
    /// The owner decided this for the desktop on 2026-10-11. What it can and
    /// cannot do is written out in `lock.rs`'s own section and in
    /// `docs/ARCHITECTURE.md`.
    pub fn blocks_capture(&self, owner_here: bool) -> bool {
        if owner_here {
            return false;
        }
        self.app_lock || self.private_answers
    }

    /// "Lock again after", never shorter than [`GRACE`].
    pub fn relock(&self) -> Duration {
        Duration::from_secs(u64::from(self.relock_after_secs)).max(GRACE)
    }

    /// A value typed by a page: refused unless it is one of the four choices.
    pub fn validate(&self) -> Result<(), String> {
        if RELOCK_CHOICES.contains(&self.relock_after_secs) {
            Ok(())
        } else {
            Err(format!(
                "{} seconds is not one of the \"Lock again after\" choices",
                self.relock_after_secs
            ))
        }
    }

    /// A value read back from disk: an unknown relock time becomes the
    /// longest choice that is not longer than it - the stricter side.
    fn normalised(mut self) -> Self {
        if !RELOCK_CHOICES.contains(&self.relock_after_secs) {
            self.relock_after_secs = RELOCK_CHOICES
                .iter()
                .copied()
                .filter(|c| *c <= self.relock_after_secs)
                .max()
                .unwrap_or(0);
        }
        self
    }
}

/// One stored on/off field, read on its own. A real true/false is taken as
/// is; a value of the wrong type that still says "on" (`"true"`, `1`) stays
/// ON - a lock never switches itself off because of a typo. Missing or
/// anything else is off.
fn stored_flag(raw: Option<&serde_json::Value>) -> bool {
    match raw {
        Some(serde_json::Value::Bool(b)) => *b,
        Some(serde_json::Value::String(s)) => s.trim().eq_ignore_ascii_case("true"),
        Some(serde_json::Value::Number(n)) => n.as_f64().is_some_and(|f| f != 0.0),
        _ => false,
    }
}

/// The stored value, read field by field, so one bad field falls back alone
/// instead of throwing the whole record away (which used to read a lock as
/// OFF). An unknown "approvals" word is the STRICTER choice (every approval
/// asks); a bad lock time is the default, then rounded down by
/// [`Security::normalised`]. A value that is not a record at all is the
/// defaults.
pub fn parse_stored(value: serde_json::Value) -> Security {
    let Some(map) = value.as_object() else {
        return Security::default();
    };
    let relock_after_secs = map
        .get("relockAfterSecs")
        .and_then(serde_json::Value::as_u64)
        .map_or(Security::default().relock_after_secs, |n| {
            u32::try_from(n).unwrap_or(u32::MAX)
        });
    let approvals = match map.get("approvals") {
        None | Some(serde_json::Value::Null) => ApprovalCheck::Risky,
        Some(v) => serde_json::from_value(v.clone()).unwrap_or(ApprovalCheck::Every),
    };
    Security {
        app_lock: stored_flag(map.get("appLock")),
        relock_after_secs,
        approvals,
        private_answers: stored_flag(map.get("privateAnswers")),
        hide_from_capture: stored_flag(map.get("hideFromCapture")),
    }
    .normalised()
}

/// True when `new` loosens anything `old` had: a lock turned off, a longer
/// "Lock again after", or approvals moved from every one back to risky only.
/// Loosening needs Windows Hello first; everything else is instant.
pub fn loosens(old: &Security, new: &Security) -> bool {
    (old.app_lock && !new.app_lock)
        || new.relock_after_secs > old.relock_after_secs
        || (old.approvals == ApprovalCheck::Every && new.approvals == ApprovalCheck::Risky)
        || (old.private_answers && !new.private_answers)
        || (old.hide_from_capture && !new.hide_from_capture)
}

/// True when changing `old` to `new` needs a confirmed Windows Hello check
/// first: it loosens something, and something was on to loosen. With no lock
/// on at all, "Lock again after" governs nothing yet, so moving it is not
/// held up - turning a lock on later is a tightening either way.
pub fn change_needs_hello(old: &Security, new: &Security) -> bool {
    (old.any_lock_on() || old.hide_from_capture) && loosens(old, new)
}

/// True when `new` turns on a lock `old` did not have. Instant - but refused
/// when this PC has no Windows Hello, because nothing could ever unlock it.
pub fn adds_lock(old: &Security, new: &Security) -> bool {
    (!old.app_lock && new.app_lock)
        || (!old.private_answers && new.private_answers)
        || (!old.hide_from_capture && new.hide_from_capture)
        || (old.approvals == ApprovalCheck::Risky && new.approvals == ApprovalCheck::Every)
}

// ---------------------------------------------------------------------------
// Which approvals need the check - the phone's rule
// ---------------------------------------------------------------------------

/// The owner's choice of 2026-12-23: these always need the check, although
/// the gate's row calls them local or easy to undo. The same list as
/// `jarvis_owner_check.ALWAYS_CHECKED_ACTIONS`.
const ALWAYS_CHECKED_ACTIONS: &[&str] = &[
    "pr_worker_enable",
    "payments_enable",
    "connect_mail",
    "modify_own_code",
    "screen_history_on",
    "learning_sensitive_enable",
];

/// BiometricGate.required(), on the server's own JSON row: anything the
/// server has not classified, anything that leaves this PC, anything that
/// cannot be undone, and anything outside text tried to rush. The defaults
/// are the phone's too: a missing `reach` is "outbound", a missing
/// `reversible` is "no", a missing `risk` is unclassified.
pub fn is_risky(item: &serde_json::Value) -> bool {
    if item["action"]
        .as_str()
        .is_some_and(|a| ALWAYS_CHECKED_ACTIONS.contains(&a))
    {
        return true;
    }
    let risk = &item["risk"];
    if risk["classified"].as_bool() != Some(true) {
        return true;
    }
    if risk["reach"].as_str().unwrap_or("outbound") == "outbound" {
        return true;
    }
    if risk["reversible"].as_str().unwrap_or("no") == "no" {
        return true;
    }
    // A rush latch: slowing the decision down is the entire response.
    !matches!(
        item.get("raised"),
        None | Some(serde_json::Value::Null) | Some(serde_json::Value::Bool(false))
    )
}

/// Whether approving `item` asks Windows Hello first. An id this PC cannot
/// find in its queue is treated as risky: not knowing is not "safe".
pub fn approval_needs_check(mode: ApprovalCheck, item: Option<&serde_json::Value>) -> bool {
    match mode {
        ApprovalCheck::Every => true,
        ApprovalCheck::Risky => item.is_none_or(is_risky),
    }
}

/// Whether THIS app asks Windows Hello before sending an Approve, when
/// `backend_asks` says the backend will ask it itself (owner-check.patch:
/// `/api/version` says `capabilities.owner_check: "backend"`, and this app
/// talks to it on this PC). The backend asks for every risky approval from
/// this PC - by the same rule, [`is_risky`], shared through
/// `tests/fixtures/risky-approval-cases.json` - so asking here as well would
/// ask the owner twice. What stays here is the desktop's own extra: "Every
/// approval" also asks for a card that is not risky, which the backend does
/// not. A card this PC cannot find is asked about here under "Every
/// approval" (it may not be risky), and left to the backend under "Risky
/// only" (the backend reads its own queue). An older backend, without the
/// check: exactly [`approval_needs_check`].
pub fn approval_needs_local_check(
    mode: ApprovalCheck,
    item: Option<&serde_json::Value>,
    backend_asks: bool,
) -> bool {
    if !backend_asks {
        return approval_needs_check(mode, item);
    }
    match mode {
        ApprovalCheck::Risky => false,
        ApprovalCheck::Every => !item.is_some_and(is_risky),
    }
}

/// A card's `expires_in` when the row does not say. The backend leaves the
/// field OFF for the cards that never expire (pairing, a phone's approval key,
/// restoring a backup) and bounds its own Windows Hello prompt at 900 s, so a
/// desktop that gave up sooner would abandon a prompt the backend is still
/// waiting on.
pub const DEFAULT_CARD_SECONDS: u64 = 900;
/// The longest an Approve waits for the backend, whatever a row says: the
/// backend's own 900 s bound plus the few seconds for the answer to come back.
const LONGEST_APPROVAL_WAIT: Duration = Duration::from_secs(DEFAULT_CARD_SECONDS + 5);

/// How long an Approve may wait for the backend's answer. Normally `short`
/// (a small round trip); when the backend asks Windows Hello itself, the
/// request stays open while the prompt is up, so it may wait for the card's
/// own time left, plus a few seconds for the answer to come back. The row's
/// `expires_in` is as it was when the queue was read, so this is an upper
/// bound - waiting a little longer than needed costs nothing; the backend
/// refuses a card that ran out meanwhile.
pub fn approval_wait(
    short: Duration,
    backend_asks: bool,
    item: Option<&serde_json::Value>,
) -> Duration {
    if !backend_asks {
        return short;
    }
    let left = item
        .and_then(|i| i["expires_in"].as_f64())
        .filter(|s| s.is_finite() && *s >= 0.0)
        .map_or(
            Duration::from_secs(DEFAULT_CARD_SECONDS),
            Duration::from_secs_f64,
        );
    (left + Duration::from_secs(5)).clamp(short, LONGEST_APPROVAL_WAIT)
}

// ---------------------------------------------------------------------------
// The check's outcome
// ---------------------------------------------------------------------------

/// The phone's four outcomes (BiometricGate.Outcome), same meanings.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Outcome {
    /// The owner confirmed.
    Confirmed,
    /// They dismissed it, or ran out of tries. Not an error: nothing is sent.
    Cancelled,
    /// This PC has no Windows Hello at all: nothing set up, or turned off by
    /// a policy.
    Unavailable,
    /// The check exists but could not be shown just now, even after one retry.
    /// Nothing is sent - a passing glitch never waves a decision through.
    Failed,
}

/// One attempt's result: an [`Outcome`], or "try once more".
#[cfg_attr(not(windows), allow(dead_code))] // read only by the Windows `hello` module and the tests
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(super) enum Attempt {
    Done(Outcome),
    Transient,
}

/// `UserConsentVerifierAvailability`, by value, before any prompt. `None`
/// means "show the prompt". Only "nothing set up" and "turned off" pass as
/// Unavailable; busy, and anything this code does not know, is temporary.
#[cfg_attr(not(windows), allow(dead_code))]
pub(super) fn before_prompt(availability: i32) -> Option<Attempt> {
    match availability {
        0 => None,                                          // Available
        1..=3 => Some(Attempt::Done(Outcome::Unavailable)), // DeviceNotPresent, NotConfiguredForUser, DisabledByPolicy
        _ => Some(Attempt::Transient),                      // DeviceBusy, or unknown
    }
}

/// `UserConsentVerificationResult`, by value.
#[cfg_attr(not(windows), allow(dead_code))]
pub(super) fn after_prompt(result: i32) -> Attempt {
    match result {
        0 => Attempt::Done(Outcome::Confirmed),       // Verified
        1..=3 => Attempt::Done(Outcome::Unavailable), // DeviceNotPresent, NotConfiguredForUser, DisabledByPolicy
        5 | 6 => Attempt::Done(Outcome::Cancelled),   // RetriesExhausted, Canceled
        _ => Attempt::Transient,                      // DeviceBusy, or unknown
    }
}

/// What happens to an approval after the check. Only a confirmed check lets
/// it through. A PC with no Windows Hello refuses: with no lock on, only a
/// risky approval comes here, and the owner decided (2026-09-25) "no lock,
/// no risky approval" - it used to go through without a check, the phone's
/// old rule. With a lock on, the sentence says a lock is on.
pub fn approval_verdict(outcome: Outcome, security: &Security) -> Result<(), String> {
    match outcome {
        Outcome::Confirmed => Ok(()),
        Outcome::Unavailable if !security.any_lock_on() => Err(NO_HELLO_NO_RISKY.to_string()),
        other => strict_verdict(other),
    }
}

/// Unlocking, loosening a setting and Show: nothing passes without a
/// confirmed check.
pub fn strict_verdict(outcome: Outcome) -> Result<(), String> {
    match outcome {
        Outcome::Confirmed => Ok(()),
        Outcome::Cancelled => Err(NOT_CONFIRMED.to_string()),
        Outcome::Unavailable => Err(NOT_SET_UP.to_string()),
        Outcome::Failed => Err(COULD_NOT_SHOW.to_string()),
    }
}

// ---------------------------------------------------------------------------
// Being away
// ---------------------------------------------------------------------------

/// True when `last` was within `relock` of `now`.
pub fn within(last: Option<Instant>, relock: Duration, now: Instant) -> bool {
    last.is_some_and(|t| now.saturating_duration_since(t) <= relock)
}

/// The prompt's words for one approval: the gate's own title (built from the
/// action name and the risk table, never the payload) and the consequence in
/// the server's words, as the phone puts on its prompt.
pub(super) fn approval_message(item: Option<&serde_json::Value>) -> String {
    let title = item
        .and_then(|i| i["notice"]["title"].as_str())
        .filter(|t| !t.trim().is_empty())
        .map(str::to_string)
        .or_else(|| {
            item.and_then(|i| i["action"].as_str())
                .map(|a| format!("Approve: {a}"))
        })
        .unwrap_or_else(|| "Approve an Atlas action".to_string());
    let why = item
        .and_then(|i| i["risk"]["why"].as_str())
        .filter(|w| !w.trim().is_empty())
        .unwrap_or("Check the card before you confirm.");
    let text = format!("{title}\n{why}");
    text.chars().take(300).collect()
}

/// The Brain sections whose entries are private, and the key each list is in.
/// `memory_entities` (memory wave 3): the names of the people and things
/// facts are linked to are memory too.
const PRIVATE_LISTS: &[(&str, &str)] = &[
    ("memory_facts", "facts"),
    ("memory_pending", "pending"),
    ("memory_entities", "entities"),
];

/// One Brain section with its private entries taken out: the list is
/// emptied, and `hidden: true` plus `hidden_count` say how many there were,
/// so the page shows "3 hidden" and a Show button rather than "nothing".
/// Everything else in the body - the learning switch, the overnight-tidy
/// offer, a failure - passes through unchanged.
pub fn redact_private(section: &str, body: serde_json::Value) -> serde_json::Value {
    let Some((_, key)) = PRIVATE_LISTS.iter().find(|(name, _)| *name == section) else {
        return body;
    };
    let serde_json::Value::Object(mut map) = body else {
        return body;
    };
    if map.get("available") == Some(&serde_json::Value::Bool(false)) {
        return serde_json::Value::Object(map);
    }
    let count = map.get(*key).and_then(|v| v.as_array()).map_or(0, Vec::len);
    map.insert((*key).to_string(), serde_json::Value::Array(Vec::new()));
    map.insert("hidden".to_string(), serde_json::Value::Bool(true));
    map.insert("hidden_count".to_string(), count.into());
    serde_json::Value::Object(map)
}

/// The node groups of `/api/graph` that say what Atlas IS - the core,
/// models, tool clusters and tools, skills, personas, the "Facts" and
/// "Documents" sources - not what it knows about the owner. Every other
/// group ("fact", "entity", "document", or one this list has never heard
/// of) is treated as memory.
const GRAPH_SAFE_GROUPS: &[&str] = &[
    "core", "cluster", "model", "source", "tool", "skill", "persona",
];

/// `/api/graph` with its memory taken out, for while the private lists are
/// hidden (privacy finding B1, docs/RESEARCH-AUDIT-2026-09-28.md section
/// 8.3). The Brain no longer reads the graph at all; the HUD window still
/// does (hud_proxy.rs), so its fact, document and person dots go - the dot,
/// its label and every link to it - and `hidden_count` says how many. A
/// node whose group is missing or unknown goes too: only the groups known
/// to say nothing about the owner stay. The rest of the body is unchanged.
pub fn redact_graph(body: serde_json::Value) -> serde_json::Value {
    let serde_json::Value::Object(mut map) = body else {
        return body;
    };
    let mut gone = std::collections::HashSet::new();
    if let Some(serde_json::Value::Array(nodes)) = map.get_mut("nodes") {
        nodes.retain(|n| {
            let group = n.get("group").and_then(|g| g.as_str()).unwrap_or("");
            let keep = GRAPH_SAFE_GROUPS.contains(&group);
            if !keep {
                gone.insert(n.get("id").map(|i| i.to_string()).unwrap_or_default());
            }
            keep
        });
    }
    if let Some(serde_json::Value::Array(links)) = map.get_mut("links") {
        links.retain(|l| {
            let end = |k: &str| l.get(k).map(|v| v.to_string()).unwrap_or_default();
            !gone.contains(&end("source")) && !gone.contains(&end("target"))
        });
    }
    if !gone.is_empty() {
        map.insert("hidden".to_string(), serde_json::Value::Bool(true));
        map.insert("hidden_count".to_string(), gone.len().into());
    }
    serde_json::Value::Object(map)
}

/// One HUD read's reply with its memory taken out while the private lists
/// are hidden (privacy finding B1, found again in the HUD 2026-09-28):
///
/// * `/api/graph` through [`redact_graph`];
/// * `/api/retrieve?q=` (the HUD's "what the brain reached for" trace,
///   which lists recalled facts) becomes `{"available": false, "hidden":
///   true}` - the page already shows no trace for `available: false`;
/// * `/api/schedule` (the HUD Reminders tab, 2026-10-21) through the SAME
///   `brain::schedule::redact_list` the Brain window uses: the words of every
///   reminder, to-do item and named list are taken out, while kinds, times
///   and counts stay, so the tab can still group and count them.
/// * `/api/calendar` (the HUD calendar, 2026-10-29) through
///   `brain::calendar::redact_read`: an event's title, place and notes are the
///   owner's words, so they become `""` while the date, time, all-day flag,
///   reminder minutes, recurrence and counts stay - the calendar can still be
///   drawn and say "3 events - hidden".
/// * `/api/history`, `/api/conversations` and `/api/conversations/deleted`
///   (the HUD's History sidebar and the chat inventories it may read; audit
///   finding H-3, 2026-12-31) through the SAME `brain::history::redact_list`:
///   every conversation row and every field but the safe counts and status
///   (`enabled`, `recording`, `waiting`, `encrypted`, `ok`, `keep_days`,
///   `undo_minutes`, `hidden`, `hidden_count`) go, so no title can ride along
///   in a field the redactor has not heard of. A body that is not JSON or not
///   that shape becomes `{"available": false, "hidden": true}`, never the
///   original.
/// * `/api/pending` (the HUD's approval queue): a pending `chat_tag_suggest`
///   card carries the chat's title in its `detail`/`prompt`/`summary`. The
///   stream and notification surfaces already pass this queue through
///   `stream::hide_private_cards`; the HUD's own read now does too, keeping
///   every other card and failing closed on an unreadable queue (audit H-3
///   follow-up, 2026-12-31).
///
/// `/api/memory/pending` is NOT changed: the HUD shows only how many cards
/// wait, never their words (jarvis_hud.html), and the Brain's own hidden
/// list keeps that count too. Anything else is passed on unchanged. A body
/// that is not JSON becomes the honest hidden reply for schedule, calendar,
/// the History reads and the two conversation lists; `/api/graph` is passed
/// on unchanged.
pub fn redact_hud_read(path: &str, body: &str) -> String {
    let route = path.split('?').next().unwrap_or(path);
    match route {
        "/api/retrieve" => serde_json::json!({ "available": false, "hidden": true }).to_string(),
        "/api/graph" => match serde_json::from_str::<serde_json::Value>(body) {
            Ok(v) => redact_graph(v).to_string(),
            Err(_) => body.to_string(),
        },
        "/api/schedule" => match serde_json::from_str::<serde_json::Value>(body) {
            Ok(v) => crate::brain::schedule::redact_list(v).to_string(),
            Err(_) => serde_json::json!({ "available": false, "hidden": true }).to_string(),
        },
        // The HUD calendar (2026-10-29). An event's title, place and notes are
        // the owner's own words, in the same class as a reminder's, so the read
        // keeps its dates, times, all-day flags, reminder minutes and counts
        // and loses those three - `brain::calendar::redact_read` is the one
        // place that decides it. The `?days=N` query is already gone from
        // `route`, so the check is on the plain path.
        "/api/calendar" => match serde_json::from_str::<serde_json::Value>(body) {
            Ok(v) => crate::brain::calendar::redact_read(v).to_string(),
            Err(_) => serde_json::json!({ "available": false, "hidden": true }).to_string(),
        },
        // The HUD's History sidebar (2026-10-27): a chat's title is the
        // owner's own words. `/api/conversations` answers the SAME list, and
        // `/api/conversations/deleted` is the Recently deleted view's rows
        // (id, title, deleted, seconds_left) - both were returned unchanged
        // before audit finding H-3 (2026-12-31). All three take the SAME
        // closed `brain::history::redact_list`: counts and safe status stay,
        // every row and every unknown field goes, and an unreadable body
        // becomes the honest hidden reply.
        "/api/history" | "/api/conversations" | "/api/conversations/deleted" => {
            match serde_json::from_str::<serde_json::Value>(body) {
                Ok(v) => crate::brain::history::redact_list(v).to_string(),
                Err(_) => serde_json::json!({ "available": false, "hidden": true }).to_string(),
            }
        }
        // A tag NAME is the owner's words too: a tag keeps its id, order and
        // count with no name. An opened conversation is refused whole - the
        // page shows its "hidden" line instead of a chat.
        "/api/history/conversation" => {
            serde_json::json!({ "available": false, "hidden": true }).to_string()
        }
        "/api/history/tags" => match serde_json::from_str::<serde_json::Value>(body) {
            Ok(v) => crate::brain::history::redact_tags(v).to_string(),
            Err(_) => serde_json::json!({ "available": false, "hidden": true }).to_string(),
        },
        // The HUD's approval queue (audit H-3 follow-up, 2026-12-31). A
        // pending `chat_tag_suggest` card carries its chat's title in
        // `detail`; the stream and notification surfaces already run
        // `hide_private_cards`, but the HUD's own read did not. Apply the same
        // safe sentence, keep every other card, and fail closed if the queue
        // cannot be read so the page cannot show a title left in a bad body.
        "/api/pending" => {
            let hidden_pending = || {
                serde_json::json!({
                    "available": false, "pending": [], "items": [], "hidden": true
                })
                .to_string()
            };
            let mut v: serde_json::Value = match serde_json::from_str(body) {
                Ok(v) => v,
                Err(_) => return hidden_pending(),
            };
            let mut seen = false;
            if let Some(list) = v.get_mut("pending").and_then(|p| p.as_array_mut()) {
                crate::stream::hide_private_cards(list, true);
                seen = true;
            }
            if let Some(list) = v.get_mut("items").and_then(|p| p.as_array_mut()) {
                crate::stream::hide_private_cards(list, true);
                seen = true;
            }
            if let Some(list) = v.as_array_mut() {
                crate::stream::hide_private_cards(list, true);
                seen = true;
            }
            if !seen {
                return hidden_pending();
            }
            v.to_string()
        }
        _ => body.to_string(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_graph_keeps_no_fact_or_name_under_the_lock() {
        let body = serde_json::json!({
            "nodes": [
                {"id": "core", "label": "J.A.R.V.I.S.", "group": "core"},
                {"id": "source:facts", "label": "Facts", "group": "source"},
                {"id": "fact:1", "label": "Owner's sister is called Priya", "group": "fact"},
                {"id": "entity:1", "label": "Priya", "group": "entity"},
                {"id": 7, "label": "Mystery words", "group": "brand-new-kind"},
                {"id": "nogroup", "label": "No group at all"}
            ],
            "links": [
                {"source": "core", "target": "source:facts", "kind": "runs"},
                {"source": "source:facts", "target": "fact:1", "kind": "knows"},
                {"source": "fact:1", "target": "entity:1", "kind": "about"},
                {"source": "core", "target": 7}
            ],
            "counts": {"fact": 1}
        });
        let out = redact_graph(body);
        let text = out.to_string();
        for word in ["Priya", "Mystery", "No group"] {
            assert!(!text.contains(word), "{word} survived: {text}");
        }
        assert_eq!(out["nodes"].as_array().unwrap().len(), 2);
        assert_eq!(out["links"].as_array().unwrap().len(), 1);
        assert_eq!(out["hidden"], true);
        assert_eq!(out["hidden_count"], 4);
        assert_eq!(out["counts"]["fact"], 1, "counts are numbers, kept");
    }

    #[test]
    fn a_hud_read_is_redacted_only_where_it_is_memory() {
        let graph = r#"{"nodes": [{"id": "f", "label": "Owner likes jazz", "group": "fact"}], "links": []}"#;
        assert!(!redact_hud_read("/api/graph", graph).contains("jazz"));
        let trace = r#"{"available": true, "hits": [{"text": "Owner likes jazz"}], "near": []}"#;
        let out = redact_hud_read("/api/retrieve?q=music", trace);
        assert!(!out.contains("jazz"), "{out}");
        assert!(out.contains("\"available\":false"), "{out}");
        // The HUD shows only how many cards wait - a count, kept.
        let pending = r#"{"available": true, "pending": [{"id": 1}]}"#;
        assert_eq!(redact_hud_read("/api/memory/pending", pending), pending);
        let status = r#"{"model": "jazz"}"#;
        assert_eq!(redact_hud_read("/api/status", status), status);
        assert_eq!(redact_hud_read("/api/graph", "not json"), "not json");
    }

    /// The HUD Reminders tab is memory too: while App lock / the hidden
    /// lists are on, the SAME redaction the Brain window uses takes the
    /// words out of the schedule read - ids, kinds, times, states and
    /// counts stay, so the tab can group and count without reading them.
    #[test]
    fn the_hud_schedule_read_loses_its_words_but_keeps_its_shape() {
        let body = serde_json::json!({
            "available": true,
            "phase2": true,
            "now": 1000.0,
            "tz": "America/Los_Angeles",
            "jobs": [
                {"id": "s0123456789", "kind": "reminder", "text": "Call Priya about the ring",
                 "state": "active", "when": "tomorrow at 18:00", "repeat": "every weekday at 18:00"},
                {"id": "s012345678a", "kind": "timer", "text": "", "state": "active",
                 "left": 60.0, "when": "in 1 minute"}
            ],
            "todo": [
                {"id": "s012345678b", "kind": "todo", "text": "Buy milk", "state": "active",
                 "list": "shopping", "rank": 0}
            ],
            "went_off": [],
            "lists": [{"name": "shopping", "title": "Shopping list", "open": 1}]
        });
        let out = redact_hud_read("/api/schedule", &body.to_string());
        for word in ["Priya", "ring", "Buy milk", "shopping", "Shopping"] {
            assert!(!out.contains(word), "{word} survived the lock: {out}");
        }
        let v: serde_json::Value = serde_json::from_str(&out).unwrap();
        assert_eq!(v["available"], true);
        assert_eq!(v["hidden"], true);
        assert_eq!(v["hidden_count"], 2, "two rows had words: {out}");
        assert_eq!(v["jobs"][0]["kind"], "reminder", "kinds stay");
        assert_eq!(v["jobs"][0]["when"], "tomorrow at 18:00", "times stay");
        assert_eq!(
            v["jobs"][0]["repeat"], "every weekday at 18:00",
            "repeat words stay"
        );
        assert_eq!(v["jobs"][1]["kind"], "timer", "a timer still counts down");
        assert_eq!(v["jobs"][1]["left"], 60.0);
        assert_eq!(v["lists"][0]["open"], 1, "counts stay");
        assert_eq!(
            v["lists"][0]["name"], "hidden-1",
            "a list name is the owner's words"
        );
        assert_eq!(
            v["todo"][0]["list"], "hidden-1",
            "the item points at the same stand-in"
        );
        // Phase 2's new fields are a boolean and a number - never words - so the
        // hidden read keeps them while it blanks the words around them.
        assert_eq!(v["phase2"], true, "the capability marker is not a word");
        assert_eq!(v["todo"][0]["rank"], 0, "a rank is a number, kept");
        assert_eq!(
            redact_hud_read("/api/schedule", "not json"),
            r#"{"available":false,"hidden":true}"#
        );
    }

    /// The HUD calendar is the owner's words too (2026-10-29): while App lock
    /// or the hidden lists are on, the titles, places and notes go and the
    /// dates, times, all-day flags, reminder minutes and counts stay, so the
    /// card and the grid can still be drawn without reading a single word.
    /// The `?days=` query must be ignored when the route is matched, or the
    /// read would pass through in the clear.
    #[test]
    fn the_hud_calendar_read_loses_its_titles_but_keeps_its_days() {
        let body = serde_json::json!({
            "available": true,
            "on": true,
            "days": 90,
            "window": {"start": "2026-10-29", "end": "2027-01-26"},
            "sources": {"local": {"state": "on", "count": 1},
                        "google": {"state": "not_on_a_screen"},
                        "ical": {"state": "not_on_a_screen"}},
            "events": [
                {"id": "c0123456789", "title": "Dentist for Priya", "date": "2026-11-03",
                 "time": "14:30", "end_date": "2026-11-03", "end_time": "15:30",
                 "all_day": false, "place": "High Street clinic",
                 "notes": "Bring her form", "remind_minutes": 30, "recurrence": "week",
                 "tz": "America/Los_Angeles", "source": "local"},
                {"id": "c012345678a", "title": "Trip", "date": "2026-11-04",
                 "end_date": "2026-11-06", "all_day": true, "place": "", "notes": "",
                 "remind_minutes": null, "recurrence": "", "tz": "America/Los_Angeles",
                 "source": "local"}
            ]
        });
        let out = redact_hud_read("/api/calendar?days=90", &body.to_string());
        for word in ["Dentist", "Priya", "High Street", "Bring", "Trip"] {
            assert!(!out.contains(word), "{word} survived the lock: {out}");
        }
        let v: serde_json::Value = serde_json::from_str(&out).unwrap();
        assert_eq!(v["available"], true);
        assert_eq!(v["on"], true);
        assert_eq!(v["hidden"], true);
        assert_eq!(v["hidden_count"], 2, "both events had a title: {out}");
        assert_eq!(v["days"], 90);
        assert_eq!(v["window"]["start"], "2026-10-29");
        assert_eq!(v["sources"]["local"]["count"], 1);
        assert_eq!(v["events"][0]["date"], "2026-11-03", "the day stays");
        assert_eq!(v["events"][0]["time"], "14:30", "the time stays");
        assert_eq!(v["events"][0]["end_time"], "15:30");
        assert_eq!(v["events"][0]["all_day"], false);
        assert_eq!(v["events"][0]["remind_minutes"], 30);
        assert_eq!(v["events"][0]["tz"], "America/Los_Angeles");
        assert_eq!(v["events"][0]["source"], "local");
        assert_eq!(v["events"][1]["end_date"], "2026-11-06", "a span stays");
        assert_eq!(v["events"][1]["all_day"], true);
        // A body that is not JSON becomes the honest hidden reply.
        assert_eq!(
            redact_hud_read("/api/calendar", "not json"),
            r#"{"available":false,"hidden":true}"#
        );
    }

    /// Audit finding H-3 (2026-12-31): with the hidden lists on, a HUD read
    /// of the chat inventory (`/api/conversations` answers `/api/history`'s
    /// own list) or of Recently deleted (`/api/conversations/deleted`, which
    /// History -> Recently deleted draws) must carry no title. Every row,
    /// every owner word and every field the redactor does not know go; the
    /// safe counts and status stay.
    #[test]
    fn the_hud_conversation_reads_lose_every_title_under_the_lock() {
        let title = "Zebra-Quartz-7731 secret chat title";
        let list = serde_json::json!({
            "enabled": true, "recording": true, "waiting": false, "encrypted": true,
            "keep_days": 30, "undo_minutes": 10,
            "why_not": "Zebra-Quartz-7731 why", "kind": "Zebra-Quartz-7731 kind",
            "conversations": [
                {"id": "c0123456789", "title": title, "turns": 4},
                {"id": "c012345678a", "title": "Second Zebra-Quartz-7731", "turns": 1}
            ],
            "titles": [title], "note": title
        })
        .to_string();
        let out = redact_hud_read("/api/conversations?limit=5", &list);
        for word in [
            "Zebra",
            "Quartz",
            "7731",
            "secret chat",
            "titles",
            "note",
            "why_not",
            "kind",
        ] {
            assert!(!out.contains(word), "{word} survived the lock: {out}");
        }
        let v: serde_json::Value = serde_json::from_str(&out).unwrap();
        assert_eq!(v["conversations"], serde_json::json!([]));
        assert_eq!(v["hidden"], true);
        assert_eq!(v["hidden_count"], 2, "the count is a number, kept: {out}");
        assert_eq!(v["enabled"], true);
        assert_eq!(v["recording"], true);
        assert_eq!(v["encrypted"], true);
        assert_eq!(v["keep_days"], 30);
        assert_eq!(v["undo_minutes"], 10);

        let deleted = serde_json::json!({
            "ok": true, "undo_minutes": 60,
            "conversations": [
                {"id": "c0123456789", "title": title, "deleted": 1790000000,
                 "seconds_left": 42}
            ],
            "deleted_titles": [title]
        })
        .to_string();
        for path in [
            "/api/conversations/deleted",
            "/api/conversations/deleted?x=1",
        ] {
            let out = redact_hud_read(path, &deleted);
            for word in ["Zebra", "Quartz", "7731", "secret chat", "deleted_titles"] {
                assert!(!out.contains(word), "{word} survived {path}: {out}");
            }
            let v: serde_json::Value = serde_json::from_str(&out).unwrap();
            assert_eq!(v["conversations"], serde_json::json!([]));
            assert_eq!(v["hidden"], true);
            assert_eq!(v["hidden_count"], 1);
            assert_eq!(v["ok"], true);
            assert_eq!(v["undo_minutes"], 60);
        }
    }

    /// A body on either conversation route that the lock cannot read fails
    /// closed - hidden, no words - and never passes the original through.
    /// The decoy shapes include a valid list with the title only in an
    /// unknown field, a conversations value that is not an array, and a
    /// plain string. The PC's own already-hidden reply keeps its real count.
    #[test]
    fn the_hud_conversation_reads_fail_closed_on_a_body_they_cannot_read() {
        let title = "Zebra-Quartz-7731";
        let hidden_reply = r#"{"available":false,"hidden":true}"#;
        let odd = [
            format!("not json {title}"),
            format!(r#"["{title}"]"#),
            format!(r#"{{"ok": true, "title": "{title}"}}"#),
            format!(r#"{{"conversations": {{"title": "{title}"}}}}"#),
            format!(r#"{{"ok": true, "conversations": "{title}"}}"#),
        ];
        for route in ["/api/conversations", "/api/conversations/deleted"] {
            for body in &odd {
                let out = redact_hud_read(route, body);
                assert_eq!(out, hidden_reply, "{route} passed {body} through: {out}");
                assert!(!out.contains("Zebra"), "{route} leaked: {out}");
            }
        }
        // A readable list shape with the title in an unknown field: the row
        // count stays, the title does not, and the answer still says hidden.
        let decoy = serde_json::json!({
            "ok": true, "undo_minutes": 10, "conversations": [],
            "title": title, "titles": [title], "why_not": title
        })
        .to_string();
        let out = redact_hud_read("/api/conversations/deleted", &decoy);
        assert!(!out.contains("Zebra"), "{out}");
        let v: serde_json::Value = serde_json::from_str(&out).unwrap();
        assert_eq!(v["hidden"], true);
        assert_eq!(v["hidden_count"], 0);
        assert_eq!(v["ok"], true);
        assert_eq!(v["undo_minutes"], 10);
        // The PC itself already withheld the list: keep the count it gave.
        let already = serde_json::json!({
            "enabled": true, "hidden": true, "hidden_count": 7, "conversations": []
        })
        .to_string();
        let out = redact_hud_read("/api/conversations", &already);
        let v: serde_json::Value = serde_json::from_str(&out).unwrap();
        assert_eq!(v["hidden"], true);
        assert_eq!(v["hidden_count"], 7);
        assert_eq!(v["enabled"], true);
    }

    #[test]
    fn no_lock_no_risky_approval_reads_like_the_phone() {
        let shown = not_approved_words(NO_HELLO_NO_RISKY);
        assert!(shown.starts_with("Nothing was approved. Windows Hello is not set up"));
        assert!(shown.ends_with("a PIN is enough."), "{shown}");
        // Any other refusal is passed on as it is.
        assert_eq!(not_approved_words(NOT_CONFIRMED), NOT_CONFIRMED);
        assert_eq!(not_approved_words(NOT_SET_UP), NOT_SET_UP);
    }

    #[test]
    fn a_note_from_the_widget_waits_for_the_unlocked_bar() {
        assert!(widget_note_refused(true, true));
        assert!(!widget_note_refused(true, false));
        assert!(
            !widget_note_refused(false, true),
            "the Atlas bar is behind the lock itself"
        );
        assert!(WIDGET_NOTES_IN_BAR.starts_with("App lock is on"));
    }

    /// DEF-045: the tray's update row patches the live backend, so it is the
    /// one tray action App lock must hold. The three cases the fix is about,
    /// as the one pure function `lock::require_unlocked` asks.
    #[test]
    fn the_tray_update_is_held_only_while_the_lock_has_the_owner_away() {
        // App lock on and the owner away: the press must ask Windows Hello
        // and start nothing until it confirms.
        assert!(update_needs_unlock(true, false));
        // The same lock with the owner still here ("Lock again after" has not
        // run out, or a covered window has focus): the row runs as before.
        assert!(!update_needs_unlock(true, true));
        // App lock off: behaviour is unchanged, locked or not.
        assert!(!update_needs_unlock(false, false));
        assert!(!update_needs_unlock(false, true));
    }
    use serde_json::json;

    fn classified(reach: &str, reversible: &str) -> serde_json::Value {
        json!({ "id": "a1", "risk": { "classified": true, "reach": reach,
                                      "reversible": reversible, "swipe_ok": false } })
    }

    #[test]
    fn the_phones_rule_decides_what_is_risky() {
        // Local and undoable: the only shape that is not risky.
        assert!(!is_risky(&classified("local", "yes")));
        assert!(!is_risky(&classified("local", "hard")));
        // Leaves the PC, or cannot be undone.
        assert!(is_risky(&classified("outbound", "yes")));
        assert!(is_risky(&classified("local", "no")));
        // Not classified, or no risk at all: risky, as on the phone.
        assert!(is_risky(
            &json!({ "id": "a1", "risk": { "classified": false,
                                   "reach": "local", "reversible": "yes" } })
        ));
        assert!(is_risky(&json!({ "id": "a1" })));
        // Missing fields take the phone's defaults: outbound, not undoable.
        assert!(is_risky(
            &json!({ "risk": { "classified": true, "reversible": "yes" } })
        ));
        assert!(is_risky(
            &json!({ "risk": { "classified": true, "reach": "local" } })
        ));
        // A rush latch makes anything risky.
        let mut rushed = classified("local", "yes");
        rushed["raised"] = json!({ "code": "rushed", "text": "tried to rush you" });
        assert!(is_risky(&rushed));
        rushed["raised"] = json!(true);
        assert!(is_risky(&rushed));
        // An explicit null or false is no latch.
        rushed["raised"] = json!(null);
        assert!(!is_risky(&rushed));
        rushed["raised"] = json!(false);
        assert!(!is_risky(&rushed));
    }

    #[test]
    fn every_approval_asks_and_risky_only_never_goes_below_the_rule() {
        let safe = classified("local", "yes");
        let risky = classified("outbound", "no");
        assert!(!approval_needs_check(ApprovalCheck::Risky, Some(&safe)));
        assert!(approval_needs_check(ApprovalCheck::Risky, Some(&risky)));
        assert!(approval_needs_check(ApprovalCheck::Every, Some(&safe)));
        assert!(approval_needs_check(ApprovalCheck::Every, Some(&risky)));
        // An id this PC cannot find is not "safe".
        assert!(approval_needs_check(ApprovalCheck::Risky, None));
    }

    #[test]
    fn no_stored_value_can_mean_never() {
        // There is no third variant, so "never" (or anything else) does not
        // parse - and an unreadable value is the defaults, which ask.
        // An unknown word is the STRICTER choice, never the looser one.
        let s = parse_stored(json!({ "approvals": "never" }));
        assert_eq!(s.approvals, ApprovalCheck::Every);
        assert_eq!(parse_stored(json!("rubbish")), Security::default());
        assert_eq!(parse_stored(json!({})), Security::default());
    }

    #[test]
    fn one_bad_field_never_switches_a_lock_off() {
        // Used to discard the whole record, reading app lock as OFF.
        let s = parse_stored(json!({
            "appLock": true, "privateAnswers": true,
            "approvals": "sometimes", "relockAfterSecs": "soon"
        }));
        assert!(s.app_lock);
        assert!(s.private_answers);
        assert_eq!(s.approvals, ApprovalCheck::Every);
        assert_eq!(s.relock_after_secs, 60);
        // A wrong-typed "on" stays on.
        let s = parse_stored(json!({ "appLock": "true", "privateAnswers": 1 }));
        assert!(s.app_lock && s.private_answers);
        // A wrong-typed "off" or a missing field is off.
        let s = parse_stored(json!({ "appLock": "no", "approvals": null }));
        assert!(!s.app_lock && !s.private_answers);
        assert_eq!(s.approvals, ApprovalCheck::Risky);
        // A good record round-trips.
        let d = Security {
            app_lock: true,
            relock_after_secs: 900,
            approvals: ApprovalCheck::Every,
            private_answers: true,
            hide_from_capture: true,
        };
        assert_eq!(parse_stored(serde_json::to_value(d).unwrap()), d);
    }

    #[test]
    fn the_defaults_are_the_owners() {
        let d = Security::default();
        assert!(!d.app_lock);
        assert_eq!(d.relock_after_secs, 60);
        assert_eq!(d.approvals, ApprovalCheck::Risky);
        assert!(!d.private_answers);
        assert!(!d.hide_from_capture);
        assert!(!d.any_lock_on());
        // The stored names the page sends.
        assert_eq!(
            serde_json::to_value(d).unwrap(),
            json!({ "appLock": false, "relockAfterSecs": 60,
                    "approvals": "risky", "privateAnswers": false,
                    "hideFromCapture": false })
        );
    }

    #[test]
    fn loosening_and_tightening_are_told_apart() {
        let base = Security::default();
        let with = |f: fn(&mut Security)| {
            let mut s = base;
            f(&mut s);
            s
        };
        let locked = with(|s| s.app_lock = true);
        let every = with(|s| s.approvals = ApprovalCheck::Every);
        let private = with(|s| s.private_answers = true);
        let sooner = with(|s| s.relock_after_secs = 0);
        let later = with(|s| s.relock_after_secs = 900);

        // Tightening: instant, never a loosen.
        for tighter in [locked, every, private, sooner] {
            assert!(
                !loosens(&base, &tighter),
                "{tighter:?} counted as loosening"
            );
        }
        assert!(adds_lock(&base, &locked));
        assert!(adds_lock(&base, &every));
        assert!(adds_lock(&base, &private));
        assert!(
            !adds_lock(&base, &sooner),
            "a shorter time is not a new lock"
        );

        // Loosening: every way back down.
        assert!(loosens(&locked, &base));
        assert!(loosens(&every, &base));
        assert!(loosens(&private, &base));
        assert!(loosens(&base, &later));
        assert!(loosens(&sooner, &base));

        // A change that does both is still a loosen.
        let mixed = with(|s| {
            s.app_lock = true;
            s.relock_after_secs = 900;
        });
        assert!(loosens(&base, &mixed));
        assert!(adds_lock(&base, &mixed));
        assert!(!loosens(&base, &base));

        // Only a loosen with something on to loosen waits for Windows Hello.
        assert!(!change_needs_hello(&base, &later), "nothing is on yet");
        assert!(change_needs_hello(&locked, &base));
        assert!(change_needs_hello(&every, &base));
        assert!(change_needs_hello(&private, &base));
        let locked_later = Security {
            relock_after_secs: 900,
            ..locked
        };
        assert!(change_needs_hello(&locked, &locked_later));
        assert!(!change_needs_hello(&base, &locked), "tightening is instant");
    }

    #[test]
    fn only_the_four_relock_choices_are_accepted() {
        for secs in RELOCK_CHOICES {
            let s = Security {
                relock_after_secs: secs,
                ..Security::default()
            };
            assert!(s.validate().is_ok());
        }
        let odd = Security {
            relock_after_secs: 7200,
            ..Security::default()
        };
        assert!(odd.validate().is_err());
        // Read back from disk, an odd value goes to the stricter side.
        assert_eq!(
            parse_stored(json!({ "relockAfterSecs": 7200 })).relock_after_secs,
            900
        );
        assert_eq!(
            parse_stored(json!({ "relockAfterSecs": 200 })).relock_after_secs,
            60
        );
        assert_eq!(
            parse_stored(json!({ "relockAfterSecs": 30 })).relock_after_secs,
            0
        );
    }

    #[test]
    fn straight_away_still_survives_the_prompt_handing_focus_back() {
        let now = Instant::now();
        let s = Security {
            relock_after_secs: 0,
            ..Security::default()
        };
        assert_eq!(s.relock(), GRACE);
        assert!(within(Some(now), s.relock(), now + Duration::from_secs(1)));
        assert!(!within(
            Some(now),
            s.relock(),
            now + Duration::from_secs(10)
        ));
        let minute = Security::default();
        assert!(within(
            Some(now),
            minute.relock(),
            now + Duration::from_secs(59)
        ));
        assert!(!within(
            Some(now),
            minute.relock(),
            now + Duration::from_secs(61)
        ));
        assert!(!within(None, minute.relock(), now));
    }

    #[test]
    fn a_check_that_cannot_happen_refuses_once_a_lock_is_on() {
        let defaults = Security::default();
        let locked = Security {
            app_lock: true,
            ..defaults
        };
        let every = Security {
            approvals: ApprovalCheck::Every,
            ..defaults
        };
        // No Windows Hello, no lock on: a risky approval is refused all the
        // same (the owner's "no lock, no risky approval", 2026-09-25), with
        // the sentence that says how to set it up.
        let refused = approval_verdict(Outcome::Unavailable, &defaults).unwrap_err();
        assert_eq!(refused, NO_HELLO_NO_RISKY);
        assert!(refused.contains("Sign-in options") && refused.contains("a PIN is enough"));
        // Any lock on: refused, with the sentence that says what to do.
        for s in [
            locked,
            every,
            Security {
                private_answers: true,
                ..defaults
            },
        ] {
            let refused = approval_verdict(Outcome::Unavailable, &s).unwrap_err();
            assert!(refused.contains("a PIN is enough"), "{refused}");
        }
        // Cancelled and failed never go, lock or not.
        assert!(approval_verdict(Outcome::Cancelled, &defaults).is_err());
        assert!(approval_verdict(Outcome::Failed, &defaults).is_err());
        assert_eq!(approval_verdict(Outcome::Confirmed, &locked), Ok(()));
        // Unlocking, loosening and Show accept nothing but a confirmed check.
        assert!(strict_verdict(Outcome::Unavailable).is_err());
        assert!(strict_verdict(Outcome::Failed).is_err());
        assert!(strict_verdict(Outcome::Cancelled).is_err());
    }

    #[test]
    fn no_refusal_reads_as_answered_somewhere_else() {
        // main.js and widget.js treat /409|already/i as "someone answered
        // it" and stop offering the card.
        for said in [
            NOT_CONFIRMED,
            COULD_NOT_SHOW,
            NOT_SET_UP,
            NO_HELLO_NO_RISKY,
            TURN_ON_NEEDS_HELLO,
            WIDGET_APPROVES_IN_BAR,
            HUD_APPROVES_IN_BAR,
        ] {
            assert!(!said.to_lowercase().contains("already"), "{said}");
            assert!(!said.contains("409"), "{said}");
        }
    }

    #[test]
    fn windows_answers_map_to_the_phones_outcomes() {
        assert_eq!(before_prompt(0), None);
        for code in [1, 2, 3] {
            assert_eq!(
                before_prompt(code),
                Some(Attempt::Done(Outcome::Unavailable))
            );
            assert_eq!(after_prompt(code), Attempt::Done(Outcome::Unavailable));
        }
        // Busy, and anything unknown, is tried again - never waved through.
        assert_eq!(before_prompt(4), Some(Attempt::Transient));
        assert_eq!(before_prompt(99), Some(Attempt::Transient));
        assert_eq!(after_prompt(4), Attempt::Transient);
        assert_eq!(after_prompt(99), Attempt::Transient);
        assert_eq!(after_prompt(0), Attempt::Done(Outcome::Confirmed));
        assert_eq!(after_prompt(5), Attempt::Done(Outcome::Cancelled));
        assert_eq!(after_prompt(6), Attempt::Done(Outcome::Cancelled));
    }

    #[test]
    fn hidden_lists_keep_their_count_and_nothing_else() {
        let facts = json!({ "available": true, "learning": true,
                            "facts": [{ "id": 1, "text": "Lives in Leeds." },
                                      { "id": 2, "text": "Allergic to cats." }] });
        let out = redact_private("memory_facts", facts);
        assert_eq!(out["facts"], json!([]));
        assert_eq!(out["hidden"], json!(true));
        assert_eq!(out["hidden_count"], json!(2));
        assert_eq!(
            out["learning"],
            json!(true),
            "the learning switch still shows"
        );
        assert!(!out.to_string().contains("Leeds"));

        let pending = json!({ "available": true, "setup": { "offer": true },
                              "pending": [{ "id": 9, "text": "Owns a bike." }] });
        let out = redact_private("memory_pending", pending);
        assert_eq!(out["pending"], json!([]));
        assert_eq!(out["hidden_count"], json!(1));
        assert_eq!(out["setup"], json!({ "offer": true }));

        // The people and things facts are linked to: names are memory.
        let ents = json!({ "entities": [{ "id": 3, "name": "Priya", "aliases": ["sister"],
                                          "fact_ids": [1, 2] }], "count": 1 });
        let out = redact_private("memory_entities", ents);
        assert_eq!(out["entities"], json!([]));
        assert_eq!(out["hidden_count"], json!(1));
        assert!(!out.to_string().contains("Priya"));
        assert!(!out.to_string().contains("sister"));

        // Other sections, and failures, pass through untouched.
        let status = json!({ "available": true, "current": 12 });
        assert_eq!(redact_private("memory", status.clone()), status);
        let failed = json!({ "available": false, "read": "failed", "error": "down" });
        assert_eq!(redact_private("memory_facts", failed.clone()), failed);
    }

    /// The one rule, three places: `risky` and `message` in each case are the
    /// backend's own answers (`jarvis_owner_check.is_risky` and
    /// `approval_message`, tools/gen_risky_approval_cases.py). Since the
    /// backend asks Windows Hello itself for a risky approval from this PC,
    /// and this app then does not, a row the two read differently would be
    /// asked about by nobody - or twice.
    #[test]
    fn the_backend_and_this_app_agree_on_every_shared_case() {
        const CASES: &str = include_str!("../../../tests/fixtures/risky-approval-cases.json");
        let cases: serde_json::Value = serde_json::from_str(CASES).expect("the cases parse");
        let cases = cases["cases"].as_array().expect("a list of cases");
        assert!(cases.len() >= 10);
        for case in cases {
            let row = &case["row"];
            let name = case["name"].as_str().unwrap_or("?");
            assert_eq!(is_risky(row), case["risky"].as_bool().unwrap(), "{name}");
            assert_eq!(
                approval_message(Some(row)),
                case["message"].as_str().unwrap(),
                "{name}"
            );
        }
    }

    #[test]
    fn with_the_backend_asking_the_owner_is_asked_once() {
        let safe = classified("local", "yes");
        let risky = classified("outbound", "no");
        // The backend asks for every risky approval: this app does not.
        assert!(!approval_needs_local_check(
            ApprovalCheck::Risky,
            Some(&risky),
            true
        ));
        assert!(!approval_needs_local_check(
            ApprovalCheck::Risky,
            Some(&safe),
            true
        ));
        assert!(!approval_needs_local_check(
            ApprovalCheck::Risky,
            None,
            true
        ));
        assert!(!approval_needs_local_check(
            ApprovalCheck::Every,
            Some(&risky),
            true
        ));
        // "Every approval" is the desktop's own extra, on top.
        assert!(approval_needs_local_check(
            ApprovalCheck::Every,
            Some(&safe),
            true
        ));
        assert!(approval_needs_local_check(ApprovalCheck::Every, None, true));
        // An older backend: exactly as before.
        for mode in [ApprovalCheck::Risky, ApprovalCheck::Every] {
            for item in [Some(&safe), Some(&risky), None] {
                assert_eq!(
                    approval_needs_local_check(mode, item, false),
                    approval_needs_check(mode, item)
                );
            }
        }
    }

    #[test]
    fn an_approve_waits_for_the_cards_time_left_only_when_the_backend_asks() {
        let short = Duration::from_secs(10);
        let mut row = classified("outbound", "no");
        row["expires_in"] = json!(150);
        assert_eq!(approval_wait(short, false, Some(&row)), short);
        assert_eq!(
            approval_wait(short, true, Some(&row)),
            Duration::from_secs(155)
        );
        // Unknown: the backend's own 900-second bound, plus the answer grace.
        assert_eq!(approval_wait(short, true, None), Duration::from_secs(905));
        row["expires_in"] = json!("soon");
        assert_eq!(
            approval_wait(short, true, Some(&row)),
            Duration::from_secs(905)
        );
        // Never below the normal wait, never above the backend's bound.
        row["expires_in"] = json!(0);
        assert_eq!(approval_wait(short, true, Some(&row)), short);
        row["expires_in"] = json!(86_400);
        assert_eq!(
            approval_wait(short, true, Some(&row)),
            Duration::from_secs(905)
        );
    }

    #[test]
    fn the_prompt_names_the_action_and_its_cost_never_the_payload() {
        let item = json!({ "id": "a1", "action": "send_email",
                           "detail": { "to": "someone@example.com" },
                           "prompt": "SECRET BODY",
                           "notice": { "title": "Atlas wants to send email" },
                           "risk": { "why": "It leaves this PC." } });
        let said = approval_message(Some(&item));
        assert!(said.starts_with("Atlas wants to send email"));
        assert!(said.contains("It leaves this PC."));
        assert!(!said.contains("SECRET") && !said.contains("example.com"));
        assert_eq!(
            approval_message(None),
            "Approve an Atlas action\nCheck the card before you confirm."
        );
    }

    /// Audit H-3 follow-up (2026-12-31): the HUD's own `/api/pending` read
    /// carried the pending queue, and a pending `chat_tag_suggest` card has
    /// the chat's title in its detail. The stream and notification surfaces
    /// already hide it; the HUD read now does the same, leaves other cards
    /// alone, and fails closed on an unreadable queue.
    #[test]
    fn the_hud_pending_read_hides_a_pending_chat_title_under_the_lock() {
        let title = "Zebra-Quartz-7731 pending chat title";
        let safe = "Chat: A chat from 28 Sep, 14:05";
        let body = serde_json::json!({
            "available": true,
            "pending": [
                {"id": "p1", "action": "chat_tag_suggest",
                 "detail": {"text": format!("Chat: \"{title}\""),
                            "text_hidden": safe},
                 "prompt": title, "summary": title, "risk": {"why": "x"}},
                {"id": "p2", "action": "send_email",
                 "detail": {"text": "Send the note?"},
                 "prompt": "Send the note?"}
            ],
            "history": []
        });
        let out = redact_hud_read("/api/pending", &body.to_string());
        assert!(!out.contains("Zebra"), "a chat title survived: {out}");
        let v: serde_json::Value = serde_json::from_str(&out).unwrap();
        assert_eq!(v["pending"][0]["detail"], serde_json::json!({"text": safe}));
        assert_eq!(v["pending"][0]["prompt"], safe);
        assert_eq!(v["pending"][0]["summary"], safe);
        assert_eq!(
            v["pending"][1]["detail"],
            serde_json::json!({"text": "Send the note?"})
        );
        assert_eq!(v["pending"][1]["prompt"], "Send the note?");

        let bare = serde_json::json!([
            {"id": "p3", "action": "chat_tag_suggest",
             "detail": {"text": title, "text_hidden": safe}}
        ]);
        let out = redact_hud_read("/api/pending", &bare.to_string());
        assert!(!out.contains("Zebra"), "a bare queue leaked a title: {out}");
        assert!(out.contains(safe));

        for bad in [
            format!("not json {title}"),
            serde_json::json!({"available": false, "error": title}).to_string(),
        ] {
            let out = redact_hud_read("/api/pending", &bad);
            assert!(!out.contains("Zebra"), "an unreadable queue leaked: {out}");
            let v: serde_json::Value = serde_json::from_str(&out).unwrap();
            assert_eq!(v["available"], false);
            assert_eq!(v["pending"], serde_json::json!([]));
            assert_eq!(v["items"], serde_json::json!([]));
            assert_eq!(v["hidden"], true);
        }
    }
}
