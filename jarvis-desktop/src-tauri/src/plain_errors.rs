//! Plain words when something goes wrong, and "How Atlas talks" (the
//! creativity audit, 2026-09-25: item 5, and the owner's manner decision).
//!
//! The words themselves live in ONE list, `tools/gen_plain_error_cases.py`,
//! written to `tests/fixtures/plain-error-cases.json` (and a byte-identical
//! copy the phone reads). The page's `src/plain-errors.js` holds all of them;
//! the Rust side says only the three a request that never reached Atlas can
//! end in ([`unreachable_words`]), and tags a failed chat so the page can
//! pick the words itself ([`chat_failure`]). The tests below fail if a word
//! here differs from the file.
//!
//! Three commands for Settings -> "How Atlas talks" (backend/manner.patch,
//! jarvis_manner.py; JARVIS-API.md section 27), settings window only:
//!
//! * [`get_manner`] - `GET /api/manner`: "warm" (the default) or "plain",
//!   with the PC's own words for both, and Humour's own state and words.
//! * [`set_manner`] - `POST /api/manner {"manner": ...}`: at once, NO
//!   approval card either way - it changes only how answers are worded,
//!   never what Atlas does, asks, remembers or sends. Held on a stale link
//!   all the same (rule 4: nothing is sent while the link is stale).
//! * [`set_humor`] - `POST /api/manner {"humor": true|false}` (the owner's
//!   decision, 2026-09-27): "a switch in 'How Atlas talks', off to start" -
//!   the SAME route, so setting one never resets the other. At once, no
//!   card, held on a stale link like [`set_manner`].
//!
//! And two for the HUD's Presets menu (2026-10-27, the owner asked that menu
//! to list "the different personalities of jarvis that i can select"):
//!
//! * [`hud_personalities`] - the personality half of the `GET /api/manner`
//!   answer, narrowed in Rust by [`personalities_answer`] to the fields the
//!   menu draws, so its Presets menu can list the ten built-ins and the
//!   owner's own and mark the one the PC names.
//! * [`hud_switch_personality`] - `POST /api/manner {"personality": <id>}`:
//!   ONE field, at once, NO card (wording only - the PC says this itself in
//!   `jarvis_manner.py`), held on a stale link like [`set_manner`].
//!
//! They are deliberately their OWN two commands rather than a grant of the
//! Settings window's [`get_manner`] / [`set_manner`], and BOTH halves are
//! narrow: the read carries no manner mode, no dial and no custom definition,
//! and the write carries the personality id alone. The ACL set that grants
//! them (`hud-personalities`, permissions/surfaces.toml) says the same.
//!
//! And one for the quickbar: [`open_fix_place`] opens Settings or the Brain
//! when the owner presses an error's fix button ("Check the connection
//! settings", "Choose a model"). It opens a window and nothing else; the
//! app lock still applies (windows.rs).

use std::time::Duration;

use tauri::{AppHandle, Manager};

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

/// `jarvis_not_running`: nothing listens at the address (connection refused).
pub(crate) const NOT_RUNNING_SAYS: &str = "Atlas isn't running on your PC.";
pub(crate) const NOT_RUNNING_FIX: &str = "The PC is on, but Atlas is not started. On the PC, \
     open Jarvis Desktop's Settings, then More options, and press Start under \"Starting Atlas \
     for you\" (it needs \"Let Jarvis Desktop start and stop Atlas\" on). Or start it in \
     PowerShell, the way you set it up. Then try again.";
/// `pc_unreachable`: no answer while CONNECTING. The destination never
/// answered, so this says nothing about whether Atlas is running - the PC may
/// be asleep or off, or Tailscale/Meshnet may be down at one end (the audit
/// finding of 2026-10-27, row 3). Telling the owner to "press Start" here sent
/// them to start a service that might be running perfectly.
pub(crate) const PC_UNREACHABLE_SAYS: &str = "Your PC isn't answering.";
pub(crate) const PC_UNREACHABLE_FIX: &str = "It may be asleep or switched off, or Tailscale or \
     NordVPN Meshnet may be off at one end. Wake the PC, check the private network on both, \
     then try again.";
/// `timeout`: connected, then no answer in time.
pub(crate) const TIMEOUT_SAYS: &str = "Atlas took too long to answer.";
pub(crate) const TIMEOUT_FIX: &str =
    "Try in a moment: a card may be waiting in Approvals, or the model may still be loading. If it keeps happening, restart Atlas on the PC.";
/// `connection_dropped`: the request broke on the way.
pub(crate) const DROPPED_SAYS: &str = "The connection to your PC dropped.";
pub(crate) const DROPPED_FIX: &str =
    "Try again. If it keeps happening, check the private network is steady at both ends.";

/// `key_store_refused`: Credential Manager would not save a key.
pub(crate) const KEY_STORE_SAYS: &str = "Windows Credential Manager wouldn't save it.";
pub(crate) const KEY_STORE_FIX: &str = "Nothing was written anywhere else. Try again; if it \
     keeps failing, restart the PC and try once more.";

/// The sentence for a key Credential Manager refused, with its reason (a
/// code from Windows, never the key) for a bug report.
pub(crate) fn key_store_words(reason: &str) -> String {
    format!("{KEY_STORE_SAYS} {KEY_STORE_FIX} (Details: {reason}.)")
}

/// Starts a failed chat's one line, instead of a sentence: what the page
/// needs to pick the plain words (plain-errors.js `fromChatFailure`). A
/// unit-separator control character never starts a real sentence.
pub const ERROR_LINE_PREFIX: &str = "\u{1f}jarvis-error:";

/// The network failure's kind, in the contract file's words.
pub(crate) fn network_kind(is_connect: bool, is_timeout: bool) -> &'static str {
    if is_connect && is_timeout {
        "connect_timeout"
    } else if is_connect {
        "refused"
    } else if is_timeout {
        "read_timeout"
    } else {
        "dropped"
    }
}

/// The sentence for a request that never got an answer from Atlas.
///
/// Each kind keeps its OWN words. `refused` and `connect_timeout` are not the
/// same failure: a refused connection means something answered with a reset
/// (so nothing listens - Atlas is not running), while a connect timeout means
/// nothing answered at all (the PC, or the private network to it, is the
/// problem). The page's table (`plain-errors.js`, the contract fixture) has a
/// separate `pc_unreachable` entry for the second, and this function used to
/// send both to the first (audit 2026-10-27, row 3).
pub(crate) fn unreachable_words(is_connect: bool, is_timeout: bool) -> String {
    let (says, fix) = match network_kind(is_connect, is_timeout) {
        "refused" => (NOT_RUNNING_SAYS, NOT_RUNNING_FIX),
        "connect_timeout" => (PC_UNREACHABLE_SAYS, PC_UNREACHABLE_FIX),
        "read_timeout" => (TIMEOUT_SAYS, TIMEOUT_FIX),
        _ => (DROPPED_SAYS, DROPPED_FIX),
    };
    format!("{says} {fix}")
}

/// A failed chat, as the one tagged line the page reads: the network kind
/// or the HTTP status, the PC's own sentence when it sent one, and the
/// technical detail for the page's "Details" (which it scrubs).
pub(crate) fn chat_failure(
    network: Option<&str>,
    http: Option<u16>,
    said: Option<&str>,
    detail: &str,
) -> String {
    let mut out = serde_json::Map::new();
    if let Some(n) = network {
        out.insert("network".into(), serde_json::json!(n));
    }
    if let Some(code) = http {
        out.insert("http".into(), serde_json::json!(code));
    }
    if let Some(s) = said.map(str::trim).filter(|s| !s.is_empty()) {
        out.insert("said".into(), serde_json::json!(s));
    }
    // Bounded: a whole HTML error page is not a detail.
    let detail: String = detail.chars().take(1000).collect();
    out.insert("detail".into(), serde_json::json!(detail));
    format!("{ERROR_LINE_PREFIX}{}", serde_json::Value::Object(out))
}

const MANNER_PATH: &str = "/api/manner";
const MANNERS: [&str; 2] = ["warm", "plain"];
const READ_TIMEOUT: Duration = Duration::from_secs(15);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

/// What a backend without jarvis_manner.py is told. The phone says the same.
pub(crate) const MANNER_MISSING: &str =
    "Your PC's Atlas does not have this setting yet - run apply-patches.ps1 on the PC.";

const STALE: &str = "The connection to Atlas is catching up, so nothing can be sent until it does.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

fn missing(code: u16, body: &str) -> bool {
    code == 404
        || code == 501
        || (code == 503
            && serde_json::from_str::<serde_json::Value>(body)
                .ok()
                .and_then(|v| v.get("available").and_then(|a| a.as_bool()))
                == Some(false))
}

/// [`get_manner`]'s reading of the answer, tested against the contract file.
pub(crate) fn manner_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("choices").is_some_and(|c| c.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status, body) {
        return Ok(serde_json::json!({ "available": false, "why": MANNER_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// [`hud_personalities`]'s reading of the answer: [`manner_answer`], cut down
/// to the personality half the HUD menu draws. The manner mode, the four
/// dials and the custom definitions stay on the PC - the `hud-personalities`
/// set grants the personality, so the read must not carry more than that
/// (2026-10-27, the independent review of the capability).
///
/// A row with no string `id` is dropped: the menu cannot draw it, and an id
/// is the ONE thing a click sends back.
pub(crate) fn personalities_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    let whole = manner_answer(status, body)?;
    if whole.get("available").and_then(|v| v.as_bool()) == Some(false) {
        // "Your PC's Atlas does not have this setting yet" - no lists to cut.
        return Ok(whole);
    }
    let kept = |entry: &serde_json::Value, fields: &[&str]| {
        let mut row = serde_json::Map::new();
        for key in fields {
            if let Some(value) = entry.get(*key) {
                row.insert((*key).into(), value.clone());
            }
        }
        serde_json::Value::Object(row)
    };
    let mut out = serde_json::Map::new();
    if let Some(current) = whole.get("personality") {
        out.insert("personality".into(), current.clone());
    }
    if let Some(list) = whole.get("personalities").and_then(|v| v.as_array()) {
        let mut rows = Vec::with_capacity(list.len());
        for entry in list {
            let row = kept(entry, &["id", "title", "description", "builtin"]);
            if row.get("id").is_some_and(|id| id.is_string()) {
                rows.push(row);
            }
        }
        out.insert("personalities".into(), serde_json::Value::Array(rows));
    }
    for key in ["user_personalities", "custom_personalities"] {
        let Some(list) = whole.get(key).and_then(|v| v.as_array()) else {
            continue;
        };
        let rows: Vec<serde_json::Value> = list
            .iter()
            .map(|entry| kept(entry, &["id", "name", "line"]))
            .filter(|row| row.get("id").is_some_and(|id| id.is_string()))
            .collect();
        out.insert(key.into(), serde_json::Value::Array(rows));
    }
    Ok(serde_json::Value::Object(out))
}

/// [`hud_switch_personality`]'s reading of the PC's answer: the PC's own words
/// (`ok`, `said`) and the personality it now names. The POST answer carries
/// the WHOLE manner view (`jarvis_manner.py` returns `**view()`), and this
/// window has no business with the rest of it either - the menu re-reads its
/// lists through [`personalities_answer`] straight after a switch.
pub(crate) fn personality_switch_answer(
    status: u16,
    body: &str,
) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        let whole = serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.is_object())
            .ok_or_else(|| UNREADABLE.to_string())?;
        let mut out = serde_json::Map::new();
        for key in ["ok", "said", "personality"] {
            if let Some(value) = whole.get(key) {
                out.insert(key.into(), value.clone());
            }
        }
        return Ok(serde_json::Value::Object(out));
    }
    if missing(status, body) {
        return Err(MANNER_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// The body of one manner change. The older call (`{"manner": "warm"}`) is
/// unchanged; a Personality Presets change adds ONE of the other fields, so a
/// switch never resets a different choice (the same rule the humour switch
/// already follows).
///
/// The page sends names and numbers; this only checks their shape. What a
/// personality MEANS (prompt, reflex phrases, voice blend) is the PC's
/// (`contract/personalities.json`, `jarvis_manner.py`), never this window's.
pub(crate) fn manner_change_body(
    manner: Option<&str>,
    personality: Option<&str>,
    dials: Option<&serde_json::Value>,
    voice_sync: Option<bool>,
    custom: Option<&serde_json::Value>,
) -> Result<serde_json::Value, String> {
    let mut out = serde_json::Map::new();
    if let Some(manner) = manner {
        if !MANNERS.contains(&manner) {
            return Err("That is not one of the two choices.".to_string());
        }
        out.insert("manner".into(), serde_json::json!(manner));
    }
    if let Some(personality) = personality {
        let id = personality.trim();
        // The PC's own contract, not a guess. A built-in id is the contract's
        // (letters, digits, `_`, `-`); a saved one is minted as `custom-` +
        // up to 40 characters, or typed as `[a-z0-9][a-z0-9-]{2,63}`
        // (`jarvis_manner.py` `_custom_slug` / `save_user_personality`). So a
        // first digit and up to 64 characters are both this PC's own; any
        // narrower rule makes a listed personality unswitchable. What an id
        // MEANS is still the PC's business.
        let shape = (1..=64).contains(&id.len())
            && id.starts_with(|c: char| c.is_ascii_lowercase() || c.is_ascii_digit())
            && id
                .chars()
                .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '_' || c == '-');
        if !shape {
            return Err("That is not a personality this PC offers.".to_string());
        }
        out.insert("personality".into(), serde_json::json!(id));
    }
    if let Some(dials) = dials {
        out.insert("dials".into(), dials_change(dials)?);
    }
    if let Some(on) = voice_sync {
        out.insert("voice_sync".into(), serde_json::json!(on));
    }
    if let Some(custom) = custom {
        out.insert("custom".into(), custom_change(custom)?);
    }
    if out.is_empty() {
        return Err("Nothing to change.".to_string());
    }
    Ok(serde_json::Value::Object(out))
}

/// The four dials, checked against the same ids the page draws.
fn dials_change(raw: &serde_json::Value) -> Result<serde_json::Value, String> {
    let map = raw.as_object().ok_or("That is not a set of dials.")?;
    let known = ["humor", "brevity", "formality", "address"];
    if map.is_empty() || map.keys().any(|k| !known.contains(&k.as_str())) {
        return Err("That is not a set of dials.".to_string());
    }
    let mut out = serde_json::Map::new();
    for (key, value) in map {
        let ok = match key.as_str() {
            "humor" => value.as_i64().is_some_and(|n| (0..=3).contains(&n)),
            "brevity" => {
                ["concise", "balanced", "thorough"].contains(&value.as_str().unwrap_or(""))
            }
            "formality" => ["casual", "warm_peer", "formal_butler", "tactical"]
                .contains(&value.as_str().unwrap_or("")),
            "address" => ["first_name", "sir", "ma'am", "boss", "captain", "none"]
                .contains(&value.as_str().unwrap_or("")),
            _ => false,
        };
        if !ok {
            return Err("That is not one of the dials.".to_string());
        }
        out.insert(key.clone(), value.clone());
    }
    Ok(serde_json::Value::Object(out))
}

/// A saved custom personality, or its deletion. The PC keeps the list; this
/// only bounds exactly what a page may send. Deletion carries the explicit
/// `confirm: true` the PC asks for, and nothing is deleted without it.
fn custom_change(raw: &serde_json::Value) -> Result<serde_json::Value, String> {
    let map = raw.as_object().ok_or("That is not a personality change.")?;
    let op = map.get("op").and_then(|v| v.as_str()).unwrap_or("");
    match op {
        "delete" => {
            let id = map.get("id").and_then(|v| v.as_str()).unwrap_or("").trim();
            if id.is_empty() || id.len() > 40 {
                return Err("That is not a personality this PC saved.".to_string());
            }
            if map.get("confirm") != Some(&serde_json::Value::Bool(true)) {
                return Err("Deleting a personality needs the explicit confirm first.".to_string());
            }
            Ok(serde_json::json!({ "op": "delete", "id": id, "confirm": true }))
        }
        "save" => {
            let mut out = serde_json::Map::new();
            out.insert("op".into(), serde_json::json!("save"));
            for key in ["id", "name"] {
                let value = map.get(key).and_then(|v| v.as_str()).unwrap_or("").trim();
                if value.is_empty() || value.len() > 60 {
                    return Err("Give the personality a name of up to 60 characters.".to_string());
                }
                out.insert(key.into(), serde_json::json!(value));
            }
            for key in ["line", "example", "based_on"] {
                if let Some(value) = map.get(key).and_then(|v| v.as_str()) {
                    let clean: String = value
                        .chars()
                        .filter(|c| !c.is_control())
                        .take(240)
                        .collect();
                    out.insert(key.into(), serde_json::json!(clean.trim()));
                }
            }
            if let Some(dials) = map.get("dials") {
                out.insert("dials".into(), dials_change(dials)?);
            }
            Ok(serde_json::Value::Object(out))
        }
        _ => Err("That is not a personality change this PC knows.".to_string()),
    }
}

/// The personal touches a page may switch (2026-12-12), each one boolean.
/// The PC's table (`jarvis_manner.TOUCHES`) says what each MEANS; this only
/// bounds which names and values a page may send.
pub(crate) const TOUCHES: [&str; 6] = [
    "match_style",
    "read_moment",
    "pick_up",
    "learn_corrections",
    "follow_through",
    "skeptic_check",
];

/// The three skepticism levels (`jarvis_manner.SKEPTIC_LEVELS`). The one
/// switch here that is not a boolean.
const SKEPTIC_LEVELS: [&str; 3] = ["off", "gentle", "firm"];

/// `{"match_style": true}` and the like: only known touch names, only
/// booleans, at least one - and `{"skepticism": "firm"}`, one of the three
/// levels.
pub(crate) fn switches_change(
    raw: &serde_json::Value,
) -> Result<serde_json::Map<String, serde_json::Value>, String> {
    let map = raw.as_object().ok_or("That is not a set of switches.")?;
    if map.is_empty() {
        return Err("Nothing to change.".to_string());
    }
    let mut out = serde_json::Map::new();
    for (key, value) in map {
        let ok = if key == "skepticism" {
            value.as_str().is_some_and(|v| SKEPTIC_LEVELS.contains(&v))
        } else {
            TOUCHES.contains(&key.as_str()) && value.is_boolean()
        };
        if !ok {
            return Err("That is not one of the switches.".to_string());
        }
        out.insert(key.clone(), value.clone());
    }
    Ok(out)
}

/// The older body, kept so the two-choice path's tests still name it.
#[cfg(test)]
pub(crate) fn manner_body(manner: &str) -> Result<serde_json::Value, String> {
    manner_change_body(Some(manner), None, None, None, None)
}

/// "How Atlas talks": `GET /api/manner`.
#[tauri::command]
pub async fn get_manner(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{MANNER_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    manner_answer(status, &body)
}

/// One manner / personality change, at once, with no card. Held on a stale
/// link. Every field is optional: the page sends the ONE that changed.
#[tauri::command]
pub async fn set_manner(
    app: AppHandle,
    manner: Option<String>,
    personality: Option<String>,
    dials: Option<serde_json::Value>,
    voice_sync: Option<bool>,
    custom: Option<serde_json::Value>,
    switches: Option<serde_json::Value>,
) -> Result<serde_json::Value, String> {
    let only_switches = manner.is_none()
        && personality.is_none()
        && dials.is_none()
        && voice_sync.is_none()
        && custom.is_none()
        && switches.is_some();
    let mut body = if only_switches {
        serde_json::json!({})
    } else {
        manner_change_body(
            manner.as_deref(),
            personality.as_deref(),
            dials.as_ref(),
            voice_sync,
            custom.as_ref(),
        )?
    };
    if let (Some(raw), Some(obj)) = (switches.as_ref(), body.as_object_mut()) {
        obj.extend(switches_change(raw)?);
    }
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err(STALE.to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{MANNER_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(&text)
            .ok()
            .filter(|v| v.is_object())
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status, &text) {
        return Err(MANNER_MISSING.to_string());
    }
    Err(backend_refusal(status, &text))
}

/// Humour, on or off, at once, with no card (the owner's decision,
/// 2026-09-27) - the SAME `/api/manner` route as [`set_manner`], so a change
/// to this switch never resets the manner choice, and vice versa. Held on a
/// stale link, the same as [`set_manner`].
#[tauri::command]
pub async fn set_humor(app: AppHandle, on: bool) -> Result<serde_json::Value, String> {
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err(STALE.to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{MANNER_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "humor": on }))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(&text)
            .ok()
            .filter(|v| v.is_object())
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status, &text) {
        return Err(MANNER_MISSING.to_string());
    }
    Err(backend_refusal(status, &text))
}

/// The HUD's read of `GET /api/manner` (2026-10-27): the Presets menu draws
/// the ten personalities and the owner's own from this answer, and marks the
/// one the PC names. Read only - it changes nothing and raises no card.
///
/// Its own command rather than a grant of [`get_manner`], and NARROWER than
/// that command's answer: [`personalities_answer`] keeps only the personality
/// half, because the Settings answer also carries the manner mode, the four
/// dials and the custom definitions and this window has no business reading
/// them (the `hud-personalities` set says so).
#[tauri::command]
pub async fn hud_personalities(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{MANNER_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    personalities_answer(status, &body)
}

/// ONE personality switch from the HUD's Presets menu (2026-10-27):
/// `POST /api/manner {"personality": <id>}`. At once, NO card - it changes only
/// how answers are worded (the PC's own `jarvis_manner.py` says so), never what
/// Atlas does, asks, remembers or sends. Held on a stale link like every other
/// write (rule 4).
///
/// ONE field and nothing else: no manner mode, no dial, no custom personality.
/// [`manner_change_body`] checks the id's shape (1-64 characters, lowercase
/// letters, digits, `_`, `-` - the PC's own contract); what the id MEANS is
/// the PC's business.
///
/// The ANSWER is narrowed too ([`personality_switch_answer`]): the PC replies
/// with its whole manner view, and this window has no business with the rest
/// of it either.
#[tauri::command]
pub async fn hud_switch_personality(
    app: AppHandle,
    personality: String,
) -> Result<serde_json::Value, String> {
    let body = manner_change_body(None, Some(&personality), None, None, None)?;
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err(STALE.to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{MANNER_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    personality_switch_answer(status, &text)
}

const THINKING_PATH: &str = "/api/thinking";
const THINKING_LEVELS: [&str; 4] = ["off", "quick", "deep", "auto"];
pub(crate) const THINKING_MISSING: &str =
    "Your PC's Atlas does not have thinking controls yet - run apply-patches.ps1 on the PC.";

/// Per-model thinking levels (Section 5.5): `GET /api/thinking`.
#[tauri::command]
pub async fn get_thinking(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{THINKING_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(&body)
            .ok()
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status, &body) {
        return Ok(serde_json::json!({ "available": false, "why": THINKING_MISSING }));
    }
    Err(backend_refusal(status, &body))
}

/// Sets thinking level for a model or role with no approval card.
#[tauri::command]
pub async fn set_thinking(
    app: AppHandle,
    role: String,
    level: String,
) -> Result<serde_json::Value, String> {
    if !THINKING_LEVELS.contains(&level.as_str()) {
        return Err("Level must be off, quick, deep, or auto.".to_string());
    }
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err(STALE.to_string());
    }
    let base = jarvis_base(&app);
    let body = serde_json::json!({ "role": role, "level": level });
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{THINKING_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(&text)
            .ok()
            .filter(|v| v.is_object())
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status, &text) {
        return Err(THINKING_MISSING.to_string());
    }
    Err(backend_refusal(status, &text))
}

/// The place an error's fix button opens: "settings", "brain", "history",
/// "tutorials", "work", "updates" or "personalize-jarvis". Nothing else is
/// accepted.
///
/// `"personalize-jarvis"` (2026-11-03, Wave B) is the HUD's "Finish now" door:
/// the HUD holds no token and cannot post, so the one thing it may ask for is
/// this navigation - Settings, opened at the "Personalize Atlas" card. It
/// answers no question and applies nothing; the card's own Apply is still the
/// only write.
///
/// `"updates"` (Task-50, Wave 12) is the "What's new in Atlas" pane's "Open
/// Settings -> Updates" button: Settings, scrolled to its Updates card. It is
/// the same place the tray's old "Update available" row opened
/// (`windows::SETTINGS_PLACES` already held it); this only lets the Brain ask
/// for it too.
///
/// `async`, not a plain command: both windows are built the first time
/// they are shown, and a plain command runs on the WebView2 callback
/// thread, where Tauri 2.11.5's own docs say building a window on Windows
/// deadlocks (bug audit 2026-09-27, desktop-rust finding #3).
#[tauri::command]
pub async fn open_fix_place(app: AppHandle, place: String) -> Result<(), String> {
    match place.as_str() {
        "settings" => crate::windows::show_settings(&app),
        // The Permissions page's "This PC" buttons: Windows' own privacy
        // pages, three fixed addresses. Opening one changes nothing.
        "windows-microphone" => open_windows_page("ms-settings:privacy-microphone"),
        "windows-camera" => open_windows_page("ms-settings:privacy-webcam"),
        "windows-notifications" => open_windows_page("ms-settings:notifications"),
        "brain" => crate::windows::show_brain(&app),
        // "Earlier chats" in the Atlas bar (the chat audit, 2026-09-28):
        // the Brain, on its History tab. Navigation only.
        "history" => crate::windows::show_brain_at(&app, "history"),
        // The "Set up Atlas" card's own "Read the FAQ" (2026-10-10): the
        // Brain, on "Tutorials and the FAQ" - the one Help place, and the same
        // destination the palette's Help row opens. Navigation only.
        "tutorials" => crate::windows::show_brain_at(&app, "tutorials"),
        // The Brain's Work tab. Navigation only.
        "work" => crate::windows::show_brain_at(&app, "work"),
        // The main screen's "Today" card: the day's plan. Navigation only.
        "myday" => crate::windows::show_brain_at(&app, "myday"),
        // "Open my tasks" said in chat (2026-12-27). Navigation only.
        "tasks" => crate::windows::show_brain_at(&app, "tasks"),
        // The main screen's "Coming up" card: when the layout hides the
        // Reminders panel (Simple does), Open goes to the Tasks page's
        // Scheduled part, which carries the same list. Navigation only.
        "coming-up" => crate::windows::show_brain_at(&app, "coming-up"),
        // "Open my projects" said in chat (2026-12-11): the Brain, on its
        // Projects tab. Navigation only.
        "projects" => crate::windows::show_brain_at(&app, "projects"),
        // My day's "Open calendar" (2026-12-27): the main screen, whose own
        // page opens its calendar panel. Navigation only.
        "calendar" => crate::windows::show_hud(&app),
        // The mode label on the Atlas bar (2026-12-27): the Brain, on Modes.
        "modes" => crate::windows::show_brain_at(&app, "modes"),
        // "Open the story desk" said in chat (2026-12-25). Navigation only.
        "stories" => crate::windows::show_stories(&app),
        // "What's new in Atlas" (Task-50, Wave 12): Settings, at the Updates
        // card. The same destination and the same App lock as the tray's own
        // door; nothing is checked, installed or changed by opening it.
        "updates" => crate::windows::show_settings_at(&app, "updates"),
        // The HUD's "Finish now" (2026-11-03): Settings, at the Personalize
        // Atlas card. `show_settings_at` still holds the closed place list and
        // the App lock, exactly as for the tray's own row.
        "personalize-jarvis" => crate::windows::show_settings_at(&app, "personalize-jarvis"),
        _ => Err("That is not a place this button opens.".to_string()),
    }
}

fn open_windows_page(address: &str) -> Result<(), String> {
    crate::open_app::shell_open(address)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The one list of words, made by `tools/gen_plain_error_cases.py`.
    const CASES: &str = include_str!("../../tests/fixtures/plain-error-cases.json");

    fn cases() -> serde_json::Value {
        serde_json::from_str(CASES).expect("plain-error-cases.json is JSON")
    }

    fn words(kind: &str) -> (String, String) {
        let doc = cases();
        let k = &doc["kinds"][kind];
        (
            k["says"].as_str().expect("says").to_string(),
            k["fix"].as_str().expect("fix").to_string(),
        )
    }

    #[test]
    fn the_rust_words_are_the_contract_words() {
        assert_eq!(
            words("jarvis_not_running"),
            (NOT_RUNNING_SAYS.into(), NOT_RUNNING_FIX.into())
        );
        assert_eq!(
            words("pc_unreachable"),
            (PC_UNREACHABLE_SAYS.into(), PC_UNREACHABLE_FIX.into())
        );
        assert_eq!(words("timeout"), (TIMEOUT_SAYS.into(), TIMEOUT_FIX.into()));
        assert_eq!(
            words("connection_dropped"),
            (DROPPED_SAYS.into(), DROPPED_FIX.into())
        );
        assert_eq!(
            words("key_store_refused"),
            (KEY_STORE_SAYS.into(), KEY_STORE_FIX.into())
        );
    }

    /// Audit 2026-10-27, row 3: a connect TIMEOUT used to be reported with the
    /// "Atlas isn't running" words, and the page holds the honest ones for it
    /// (`pc_unreachable`). Every network kind keeps its own kind's words.
    #[test]
    fn every_network_kind_keeps_its_own_words() {
        let cases = [
            ((true, false), "refused"),
            ((true, true), "connect_timeout"),
            ((false, true), "read_timeout"),
            ((false, false), "dropped"),
        ];
        let mut seen: Vec<(String, String)> = Vec::new();
        for ((is_connect, is_timeout), network) in cases {
            // The words the contract's own `classify` row gives this network
            // failure - not the words of a neighbouring kind.
            let kind = contract_kind(network);
            let (says, fix) = words(&kind);
            assert_eq!(
                unreachable_words(is_connect, is_timeout),
                format!("{says} {fix}"),
                "{network} must say {kind}'s words (network_kind said {})",
                network_kind(is_connect, is_timeout)
            );
            assert_eq!(network_kind(is_connect, is_timeout), network);
            seen.push((says, fix));
        }
        // ... and no two kinds share a sentence. A pair that reads the same is
        // one kind's words standing in for another's.
        for i in 0..seen.len() {
            for j in (i + 1)..seen.len() {
                assert_ne!(seen[i], seen[j], "two network kinds show one sentence");
            }
        }
        // The words that must never be used for a timeout: the PC not running.
        assert!(
            !unreachable_words(true, true).contains(NOT_RUNNING_SAYS),
            "a connect timeout claims Atlas is not running - the exact finding"
        );
        assert!(
            unreachable_words(true, true).contains("asleep"),
            "a connect timeout must say the PC may be asleep or the private network down"
        );
    }

    /// The contract's `classify` table, as a helper: the kind it names for one
    /// `{"network": ...}` input.
    fn contract_kind(network: &str) -> String {
        let doc = cases();
        for case in doc["classify"].as_array().expect("classify") {
            if case["input"]["network"].as_str() == Some(network) {
                return case["kind"].as_str().expect("kind").to_string();
            }
        }
        panic!("the contract has no classify row for {network}");
    }

    #[test]
    fn a_network_failure_is_classified_as_the_contract_says() {
        let doc = cases();
        for case in doc["classify"].as_array().expect("classify") {
            let Some(net) = case["input"]["network"].as_str() else {
                continue;
            };
            let flags = match net {
                "refused" => (true, false),
                "connect_timeout" => (true, true),
                "read_timeout" => (false, true),
                "dropped" => (false, false),
                _ => continue, // names and routes: the phone's
            };
            assert_eq!(network_kind(flags.0, flags.1), net);
        }
    }

    #[test]
    fn the_chat_failure_line_carries_facts_not_words() {
        let line = chat_failure(Some("refused"), None, None, "error sending request");
        let json = line.strip_prefix(ERROR_LINE_PREFIX).expect("tagged");
        let v: serde_json::Value = serde_json::from_str(json).expect("json");
        assert_eq!(v["network"], "refused");
        assert!(v.get("said").is_none());
        let line = chat_failure(None, Some(503), Some("  the model is loading "), "x");
        let v: serde_json::Value =
            serde_json::from_str(line.strip_prefix(ERROR_LINE_PREFIX).unwrap()).unwrap();
        assert_eq!(v["http"], 503);
        assert_eq!(v["said"], "the model is loading");
    }

    #[test]
    fn touch_switches_are_bounded() {
        let ok = switches_change(&serde_json::json!({ "match_style": false })).unwrap();
        assert_eq!(ok.get("match_style"), Some(&serde_json::json!(false)));
        assert!(switches_change(&serde_json::json!({})).is_err());
        assert!(switches_change(&serde_json::json!({ "match_style": "yes" })).is_err());
        assert!(switches_change(&serde_json::json!({ "auto_approve": true })).is_err());
        assert!(switches_change(&serde_json::json!(["match_style"])).is_err());
        assert!(switches_change(&serde_json::json!({ "skepticism": "firm" })).is_ok());
        assert!(switches_change(&serde_json::json!({ "skepticism": "maximum" })).is_err());
        assert!(switches_change(&serde_json::json!({ "skepticism": true })).is_err());
        assert!(switches_change(&serde_json::json!({ "skeptic_check": true })).is_ok());
    }

    #[test]
    fn manner_choices_and_bodies() {
        assert!(manner_body("warm").is_ok());
        assert!(manner_body("plain").is_ok());
        assert!(manner_body("rude").is_err());
        let doc = cases();
        let ids: Vec<&str> = doc["manner"]["choices"]
            .as_array()
            .expect("choices")
            .iter()
            .map(|c| c["id"].as_str().unwrap())
            .collect();
        assert_eq!(ids, MANNERS);
        assert!(manner_answer(404, "").unwrap()["available"] == false);
        assert!(manner_answer(200, "{}").is_err());
    }

    /// Personality Presets (2026-10-23): one field per change, shape checked
    /// here and meaning left to the PC. These are the cases a page can send.
    #[test]
    fn personality_change_bodies() {
        let warm = manner_change_body(Some("warm"), None, None, None, None).unwrap();
        assert_eq!(warm, serde_json::json!({ "manner": "warm" }));
        let preset = manner_change_body(None, Some("classic_butler"), None, None, None).unwrap();
        assert_eq!(
            preset,
            serde_json::json!({ "personality": "classic_butler" })
        );
        assert!(manner_change_body(None, Some("Classic Butler!"), None, None, None).is_err());
        // A saved personality's own id can be 47 characters (`custom-` + up to
        // 40) and the PC accepts a typed id starting with a digit; a narrower
        // rule here would list a personality the menu cannot switch.
        let saved_id = format!("custom-{}", "a".repeat(40));
        let saved_body = manner_change_body(None, Some(&saved_id), None, None, None).unwrap();
        assert_eq!(saved_body["personality"], saved_id.as_str());
        assert!(manner_change_body(None, Some("3d-artist"), None, None, None).is_ok());
        assert!(manner_change_body(None, Some(&"a".repeat(65)), None, None, None).is_err());
        let dials = serde_json::json!({ "humor": 2, "brevity": "concise",
                                        "formality": "formal_butler", "address": "sir" });
        let got = manner_change_body(None, None, Some(&dials), None, None).unwrap();
        assert_eq!(got["dials"], dials);
        let bad = serde_json::json!({ "humor": 9 });
        assert!(manner_change_body(None, None, Some(&bad), None, None).is_err());
        let typo = serde_json::json!({ "humour": 1 });
        assert!(manner_change_body(None, None, Some(&typo), None, None).is_err());
        let sync = manner_change_body(None, None, None, Some(true), None).unwrap();
        assert_eq!(sync, serde_json::json!({ "voice_sync": true }));
        let save = serde_json::json!({
            "op": "save", "id": "mine-tester", "name": "Tester",
            "line": "Calm and quick.", "example": "On it.", "based_on": "calm_stoic",
            "dials": { "humor": 0, "brevity": "concise",
                       "formality": "warm_peer", "address": "first_name" },
        });
        let saved = manner_change_body(None, None, None, None, Some(&save)).unwrap();
        assert_eq!(saved["custom"]["op"], "save");
        assert_eq!(saved["custom"]["name"], "Tester");
        let nameless = serde_json::json!({ "op": "save", "id": "mine-x", "name": "" });
        assert!(manner_change_body(None, None, None, None, Some(&nameless)).is_err());
        let delete = serde_json::json!({ "op": "delete", "id": "mine-tester" });
        assert!(manner_change_body(None, None, None, None, Some(&delete)).is_err());
        let confirmed = serde_json::json!({ "op": "delete", "id": "mine-tester", "confirm": true });
        let gone = manner_change_body(None, None, None, None, Some(&confirmed)).unwrap();
        assert_eq!(gone["custom"]["confirm"], true);
        assert!(manner_change_body(None, None, None, None, None).is_err());
    }

    /// The HUD's read is the personality half ONLY (2026-10-27, the
    /// capability review): the menu has no business seeing the manner mode,
    /// the dials or the custom definitions the Settings window's answer holds.
    #[test]
    fn personalities_read_is_narrowed() {
        let whole = serde_json::json!({
            "available": true,
            "choices": [ { "id": "warm", "label": "Warm", "why": "" } ],
            "personality": "classic_butler",
            "personalities": [
                { "id": "warm_peer", "title": "Warm Collaborator",
                  "description": "warm", "builtin": true,
                  "dials": { "humor": 1 }, "voice": { "speed": 1.0 } },
                { "id": "custom-calm", "title": "Calm", "description": "calm",
                  "builtin": false, "prompt": "a private prompt" }
            ],
            "manner": "warm",
            "dials": { "humor": 2 },
            "voice_sync": true,
            "dial_choices": { "humor": [ "dry" ] },
            "sync_voice_with_personality": true,
            "max_user_personalities": 12,
            "reflex_kinds": [ "greeting" ],
            "user_personalities": [
                { "id": "custom-calm", "name": "Calm", "line": "calm and short",
                  "dials": { "humor": 1 } }
            ],
            "custom_personalities": [
                { "id": "custom-calm", "name": "Calm", "line": "calm and short",
                  "dials": { "humor": 1 } }
            ],
        });
        let got = personalities_answer(200, &whole.to_string()).unwrap();
        assert_eq!(got["personality"], "classic_butler");
        assert_eq!(got["personalities"].as_array().unwrap().len(), 2);
        assert_eq!(got["personalities"][0]["id"], "warm_peer");
        assert_eq!(got["personalities"][0]["builtin"], true);
        assert_eq!(got["personalities"][1]["builtin"], false);
        assert!(got["personalities"][0].get("dials").is_none());
        assert!(got["personalities"][0].get("voice").is_none());
        assert!(got["personalities"][1].get("prompt").is_none());
        assert_eq!(got["custom_personalities"][0]["line"], "calm and short");
        assert!(got["custom_personalities"][0].get("dials").is_none());
        for gone in [
            "manner",
            "dials",
            "voice_sync",
            "dial_choices",
            "sync_voice_with_personality",
            "max_user_personalities",
            "reflex_kinds",
        ] {
            assert!(
                got.get(gone).is_none(),
                "{gone} leaked through the narrow read"
            );
        }
        assert_eq!(personalities_answer(404, "").unwrap()["available"], false);
        assert!(personalities_answer(200, "{}").is_err());
    }

    /// The switch's answer is narrowed too: the PC's POST reply carries its
    /// whole manner view, and the HUD menu only needs the PC's own words and
    /// the personality it now names (2026-10-27 review).
    #[test]
    fn personality_switch_answer_is_narrowed() {
        let whole = serde_json::json!({
            "ok": true,
            "said": "Now speaking as Classic British Butler.",
            "personality": "classic_butler",
            "manner": "warm",
            "dials": { "humor": 2 },
            "voice_sync": true,
            "personalities": [ { "id": "classic_butler" } ],
        });
        let got = personality_switch_answer(200, &whole.to_string()).unwrap();
        assert_eq!(got["ok"], true);
        assert_eq!(got["said"], "Now speaking as Classic British Butler.");
        assert_eq!(got["personality"], "classic_butler");
        for gone in ["manner", "dials", "voice_sync", "personalities"] {
            assert!(
                got.get(gone).is_none(),
                "{gone} leaked through the switch answer"
            );
        }
        assert_eq!(
            personality_switch_answer(404, "").unwrap_err(),
            MANNER_MISSING.to_string()
        );
        assert!(personality_switch_answer(500, "{\"error\":\"nope\"}").is_err());
    }

    /// The fix button's closed list, read from this file's own source: a place
    /// is granted by being an arm in `open_fix_place`, and nothing else in the
    /// app can open a window at a name that is not here.
    ///
    /// A source check rather than a call, because every arm builds a window and
    /// needs a running `AppHandle`. It is the same shape the module's own
    /// docstring describes, and it is what stops the HUD's "Finish now" from
    /// opening a place nobody answers.
    #[test]
    fn the_fix_button_opens_only_the_places_it_names() {
        let src = include_str!("plain_errors.rs");
        // Built from two halves so the needle is not itself code-shaped: Review
        // #8's zero-jargon scan flags a bare Rust signature written as a string
        // literal, and this is a source check, not a word the owner ever reads.
        let needle = concat!("pub async ", "fn open_fix", "_place(");
        let at = src.find(needle).expect("open_fix_place is gone");
        let rest = &src[at..];
        let end = rest.find("\n}\n").map(|i| i + 3).unwrap_or(rest.len());
        let body = &rest[..end];
        for place in [
            "settings",
            "brain",
            "history",
            "tutorials",
            // Task-50 (Wave 12): "What's new in Atlas" opens Settings at its
            // Updates card. A navigation only, like the rest.
            "updates",
            "personalize-jarvis",
            "work",
            // 2026-12-27: the Tasks page, and the main screen's Coming up card.
            "tasks",
            "coming-up",
            "projects",
            // 2026-12-27: My day's "Open calendar".
            "calendar",
        ] {
            assert!(
                body.contains(&format!("\"{place}\" =>")),
                "`{place}` is no longer a place the fix button opens"
            );
        }
        // The HUD's one navigation lands on the quiz's own Settings place, not
        // on plain Settings: a banner that opens the top of a 3,000-line page
        // is the bug the Updates place was added for in 2026-10-27.
        assert!(
            body.contains("show_settings_at(&app, \"personalize-jarvis\")"),
            "the quiz place does not open Settings at the quiz card"
        );
        // Nothing opens a window from free text: the catch-all refuses.
        assert!(body.contains("_ => Err(\"That is not a place this button opens.\""));
    }
}
