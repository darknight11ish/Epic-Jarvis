//! The HUD page's requests to Atlas, made here in Rust, so the page never
//! holds the pairing token (apps security audit M2).
//!
//! `jarvis_hud.html` is vendored from the backend and was written to call the
//! backend itself, with the token in `window.JARVIS`. So any script running in
//! that page - a bug in it, or text it was tricked into running - could read
//! the token and call anything the API allows, including `POST /api/approve`,
//! skipping Windows Hello, the stale-stream check and `decide_approval`
//! altogether. Now `hud_bootstrap.js` configures the page with NO token and
//! routes its requests here:
//!
//! * [`hud_get`]: a read, and only one of the reads the page is known to make
//!   ([`allowed_get`]). Nothing else, whatever path a script asks for.
//! * [`hud_chat`]: `POST /api/chat`, with only the fields the page sends
//!   ([`chat_payload`]), streamed back over a channel.
//! * The right/wrong mark goes through the quickbar's own `mark_answer`.
//!
//! Approve and Deny are not here at all: they are answered in the Atlas bar
//! or the widget, through `decide_approval`, with Windows Hello and the stale
//! check. Memory writes are not here either: they are the Brain's.

use std::time::Duration;

use serde::Serialize;
use tauri::ipc::Channel;
use tauri::{AppHandle, Emitter, Manager};

use crate::commands::{jarvis_base, jarvis_client, jarvis_headers};
use crate::ChatState;

/// Every read the HUD page makes, exactly. `/api/retrieve` is the one with a
/// query, and it is checked on its own in [`allowed_get`].
///
/// `/api/presets` (2026-10-21): the left rail's nine focus presets are a
/// read of the PC's own contract (JARVIS-API section 145), added at the
/// owner's request for the HUD. Applying one is NOT a read and does not
/// happen here - `focus_presets::apply_focus_preset` is the one command
/// for that, with its ONE switch_model card, exactly as the bar uses it.
///
/// `/api/schedule` (2026-10-21, the owner's HUD Reminders request): the
/// Reminders tab's list. A read only - `/api/schedule/add` and
/// `/api/schedule/act` are NOT here and stay refused; a change goes through
/// `hud_schedule_add` / `hud_schedule_act`, which hold the same stale-link
/// rule as the Brain.
///
/// `/api/models` (2026-10-26, the owner's "Current Models" panel): the model
/// answering, the previous one and what Ollama really has in memory right now.
/// These are read-only model/loaded facts the owner asked the HUD to show, and
/// this is the LIST read only: `/api/models/switch`, `/api/models/install` and
/// `/api/models/rollback` are NOT here and stay refused (a switch is a change
/// with its card, never a read), and `?recommend=1` is not a path the page
/// asks for, so the catalogue fetch stays off this window too.
///
/// `/api/calendar` (2026-10-29, the owner's desktop HUD calendar): the one
/// composing read both apps call, with ONE query - `?days=N`, 1 to 90, checked
/// in [`allowed_get`] because it is the HUD's only read here that carries one.
/// It is a read of the owner's OWN events on this PC: no network, no card. Its
/// writes are NOT here - `/api/calendar/add`, `/api/calendar/act` and
/// `/api/calendar/settings` stay refused, and the first two go through
/// `hud_calendar_add` / `hud_calendar_act`, which hold the stale-link rule.
///
/// `/api/setup` (2026-11-03, Wave B's "Personalize Atlas" HUD banner): the
/// owner's own questionnaire state - how many questions are answered, the
/// question-set version, what they last finished, and when they last pressed
/// "Not now". A read of Option ids, counts and timestamps: no answer text worth
/// hiding, no file, no account, no path - the same read both apps already make.
/// Recording progress and dismissing are NOT here: they go through the
/// `hud_setup_dismiss` and `setup_questionnaire` commands, so this window never
/// posts. `/api/setup/plan` and `/api/setup/apply` stay refused.
pub const HUD_GET_PATHS: [&str; 21] = [
    // Which mode is on, for the label beside AI Mode. A read; starting or
    // ending one is never this page's.
    "/api/modes",
    "/api/status",
    // The answer buttons' choices (2026-12-26): which quiet chat tools this
    // page draws, and the words each sends. A read; a change is Settings' or
    // chat's.
    "/api/answer-buttons",
    // "Chat about a project" (2026-12-11): the project list the page's picker
    // reads, the same read the Brain's Projects tab makes. Read-only.
    "/api/projects",
    "/api/graph",
    "/api/pending",
    // How much of an approval card is shown at first (a read of one choice;
    // changing it is Settings' or a chat sentence, never this page).
    "/api/card-prefs",
    "/api/initiative",
    "/api/memory/pending",
    "/api/presets",
    "/api/schedule",
    // What this Atlas knows it can do and where those places are (2026-11-03,
    // the F6 self-portrait work): `{backend:{version,started_at}, settings[],
    // tools[], plugins[], screens[], stores[], abilities[]}`. Read-only, no
    // path parameter, and it never carries the token the page does not have.
    // The HUD uses it for one thing here: the honest version line and the list
    // of screen ids a `ui.navigate` request may name.
    "/api/self",
    // The Update button's cheap half (2026-11-03, JARVIS-API section 184.7):
    // the version block ALONE, so the HUD's own version line does not have to
    // pull the whole portrait (places, settings, abilities) through this page.
    // Read-only, no query and no sub-path; the shell's own handshake keeps
    // reading the portrait in Rust (`backend_self.rs`).
    "/api/self/version",
    // The same conversation inventory `GET /api/self` points at, for the shell
    // and the page's own lists (2026-11-03). Read-only; the HUD's History
    // panel keeps using the richer `/api/history` reads below.
    "/api/conversations",
    // The HUD calendar's window (2026-10-29): the owner's own local events,
    // read-only. Its `?days=N` is checked by `allowed_get`; the writes are the
    // two commands in hud_calendar.rs, never the page's own POSTs.
    "/api/calendar",
    // The owner-secret hand-off card's pending list (2026-10-26): read-only,
    // the cards the host measured; filling/cancelling are the two shell
    // commands in hud_secret_handoff.rs, never the page's own POSTs.
    "/api/secret-handoff/pending",
    // The connect-account card's pending list (2026-10-28): read-only, the card
    // the host raised for one service. Saving its values and cancelling it are
    // the two shell commands in hud_secret_handoff.rs, never the page's own
    // POSTs - and the card holds no value at all until the owner types one.
    "/api/connect-account/pending",
    // The Current Models panel's model/loaded facts (2026-10-26): a plain
    // GET, read-only, no card and no switch - see the doc comment above.
    "/api/models",
    // The "Personalize Atlas" banner's state (2026-11-03): the answered count,
    // the question-set version, `completed_version` and `dismissed_at`. A read
    // of the owner's own progress, and the same one both apps make; the writes
    // are the two commands above, never this window's own POSTs.
    "/api/setup",
    // How Atlas talks (2026-12-12): read-only, the personality list and the
    // personal touches. The HUD reads it for ONE thing - whether "Offer to
    // pick up where we left off" is on - before it offers the last chat on a
    // new one. Every change still goes through `set_manner`, never a POST here.
    "/api/manner",
    // Watching a website job (2026-12-20, jarvis_web_tasks.py part 4): the
    // one-line status ("Atlas is working on example.com, step 2 of 5") and,
    // only while the owner has the Watch view open, `?picture=1` - one
    // picture of that browser tab, held on the PC for the owner's own apps
    // and never saved. Read-only; the query is checked in `allowed_get`.
    "/api/browser/live",
];

/// The retrieval trace: `/api/retrieve?q=<the question>`, and nothing else.
const RETRIEVE_PATH: &str = "/api/retrieve";

/// Watching a website job (2026-12-20): its one query is `picture=1`.
const BROWSER_LIVE_PATH: &str = "/api/browser/live";

/// The calendar's read, whose one query (`?days=N`) is checked in
/// [`allowed_get`]. Named once so the list, the check and the tests agree.
const CALENDAR_PATH: &str = "/api/calendar";

/// The Memory tab's list of pending cards (2026-10-31). Its two query forms
/// are the only ones this page sends: the full read the phone's Learning plate
/// also makes (`retire_cards=1&sleep_offer=1`) when the tab opens, and the
/// `retire_cards=1` refresh on the same 30-second beat as the banner.
///
/// Wave 10 (2026-11-08, ruling Q2 section 1.5): EVERY desktop read of this
/// queue asks for retire cards, because this app labels them ("Forget that
/// fact" / "Keep using it"). The page's older banner still builds the bare
/// path, so the bare form is normalised to the retire-aware refresh here -
/// the proxy is the one place every desktop HUD read passes through, and a
/// client that never asks never sees a retire card at all.
const MEMORY_PENDING_PATH: &str = "/api/memory/pending";
const MEMORY_PENDING_QUERY: &str = "retire_cards=1&sleep_offer=1";
const MEMORY_PENDING_RETIRE_QUERY: &str = "retire_cards=1";

/// How a note change that is still on its approval card ended
/// (2026-12-03): `/api/notes/capture?id=note_<hex>`, and nothing else. The
/// page's `followWaitingNote` asks it every two seconds so "Waiting for your
/// approval card." becomes what really happened. It is a read of one job's
/// own state; it writes nothing and approves nothing. Before this was listed,
/// the shell refused it, and every approved note change ended in "Lost track
/// of the note (the HUD window cannot read that - nothing was sent)" even
/// though the note had been written.
const NOTE_CAPTURE_PATH: &str = "/api/notes/capture";

/// The desktop's own waiting screen command (2026-12-06, "rearrange the
/// screens by chat"): `GET /api/ui/commands?device=desktop`, and that ONE query
/// only. It is the list of layout words Atlas understood in chat and has not
/// had an answer for yet - card ids, one of five regions, one of eight size
/// words, never free text. A read of the owner's own request; it changes
/// nothing and raises no card. The phone's list (`device=phone`) is not this
/// window's to read.
const UI_COMMANDS_PATH: &str = "/api/ui/commands";
const UI_COMMANDS_QUERY: &str = "device=desktop";
/// Where the page's answer goes: `POST /api/ui/commands/result`.
const UI_COMMAND_RESULT_PATH: &str = "/api/ui/commands/result";
/// The longest reason the page may send back, in characters (the backend
/// cuts at the same number).
const UI_SAID_MAX: usize = 200;
const UI_POST_TIMEOUT: Duration = Duration::from_secs(10);

/// A question longer than this is not one the page sends (it sends the
/// user's own message, which the chat box keeps short).
const MAX_QUERY_BYTES: usize = 16 * 1024;

/// How long one read may take, start to finish.
const GET_TIMEOUT: Duration = Duration::from_secs(20);

/// The largest reply passed to the page. `/api/graph` is the big one.
const MAX_GET_BODY_BYTES: usize = 16 * 1024 * 1024;

/// The path (and query) the HUD may read, or `None`.
///
/// Exact matches only: no other route, no `..`, no fragment, no second query
/// parameter, nothing that is not plain printable ASCII. A path that is not
/// on the list is refused here, not sent and left to the backend to refuse.
pub fn allowed_get(path: &str) -> Option<String> {
    if path.is_empty()
        || path.len() > RETRIEVE_PATH.len() + 3 + MAX_QUERY_BYTES
        || !path.bytes().all(|b| (0x21..0x7f).contains(&b))
        || path.contains('#')
        || path.contains("..")
    {
        return None;
    }
    let (route, query) = match path.split_once('?') {
        Some((route, query)) => (route, Some(query)),
        None => (path, None),
    };
    if HUD_GET_PATHS.contains(&route) {
        // The calendar is one of the two paths on this list that carries a
        // query (the Memory tab's read is the other, below)        // (2026-10-29): `?days=N`, a whole number from 1 to 90, and nothing
        // else. The page asks for 90 once and draws its month/week/day views
        // from that one window, so that is the only value it sends; a sign, a
        // padding zero, a second parameter or anything but digits is refused
        // here, before the request leaves this window. The path is rebuilt
        // from the number that was checked, exactly as the History reads below
        // are - so what reaches the PC is never the page's own string.
        //
        // This check sits INSIDE the list test on purpose: the list stays the
        // one place that says which routes this window may read, and a route
        // that is not on it never reaches a query parser at all.
        if route == CALENDAR_PATH {
            let value = query?.strip_prefix("days=")?;
            if value.is_empty()
                || value.len() > 2
                || value.starts_with('0')
                || !value.bytes().all(|b| b.is_ascii_digit())
            {
                return None;
            }
            let days: u32 = value.parse().ok()?;
            if !(1..=90).contains(&days) {
                return None;
            }
            return Some(format!("{CALENDAR_PATH}?days={days}"));
        }
        // The Memory tab's pending-card list (2026-10-31): the same read the
        // phone's Learning plate makes, plus the retire-only refresh the HUD's
        // own beat sends. Wave 10: the bare form the banner still builds is
        // normalised to the retire-aware refresh, so no desktop read of this
        // queue can silently leave retire cards out (Q2 section 1.5). Every
        // other query is refused here, before it reaches the PC.
        if route == MEMORY_PENDING_PATH {
            return match query {
                None => Some(format!(
                    "{MEMORY_PENDING_PATH}?{MEMORY_PENDING_RETIRE_QUERY}"
                )),
                Some(q) if q == MEMORY_PENDING_QUERY || q == MEMORY_PENDING_RETIRE_QUERY => {
                    Some(format!("{MEMORY_PENDING_PATH}?{q}"))
                }
                Some(_) => None,
            };
        }
        // The live view's one query (2026-12-20): `picture=1`, nothing else.
        if route == BROWSER_LIVE_PATH {
            return match query {
                None => Some(BROWSER_LIVE_PATH.to_string()),
                Some("picture=1") => Some(format!("{BROWSER_LIVE_PATH}?picture=1")),
                Some(_) => None,
            };
        }
        return query.is_none().then(|| route.to_string());
    }
    if route == UI_COMMANDS_PATH {
        // Exactly the desktop's own list: one query, one value. Anything else
        // (the phone's list, a second parameter, the bare path) is refused here.
        return (query == Some(UI_COMMANDS_QUERY))
            .then(|| format!("{UI_COMMANDS_PATH}?{UI_COMMANDS_QUERY}"));
    }
    if route == NOTE_CAPTURE_PATH {
        // One parameter, `id=note_` plus 8 to 64 lowercase hex digits - the
        // shape the page itself checks before it asks. A bare path (the
        // "which note apps are set up" read) is not one this window makes.
        let id = query?.strip_prefix("id=")?;
        let hex = id.strip_prefix("note_")?;
        if !(8..=64).contains(&hex.len())
            || !hex.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))
        {
            return None;
        }
        return Some(format!("{NOTE_CAPTURE_PATH}?id={id}"));
    }
    if route == RETRIEVE_PATH {
        let q = query?.strip_prefix("q=")?;
        // One parameter: its value is percent-encoded by the page
        // (encodeURIComponent), so a literal `&` or `=` means a second one.
        if q.is_empty() || q.contains('&') || q.contains('=') || q.contains('?') {
            return None;
        }
        return Some(format!("{RETRIEVE_PATH}?q={q}"));
    }
    // The History sidebar's three reads (2026-10-27). They are the only
    // reads here that need a query string, so their shape is checked in ONE
    // place - the Brain's own History module, next to the paths its list,
    // open and tag commands already build (`history_read_path`). It accepts
    // only what the sidebar really sends, each parameter at most once, and
    // hands back a path rebuilt from the checked pieces; `None` means
    // nothing is sent, exactly as for a route that is not on this list.
    crate::brain::history::history_read_path(path)
}

/// The body of `POST /api/chat` the HUD may send: only the fields the page
/// itself sends, each only in its own shape. Anything else is left out, so
/// a script in the page cannot use this to send fields the page never does.
///
/// `desktop` is deliberately NOT among them: the shell adds its own build's
/// facts in [`hud_chat`], after this whitelist, so a page cannot tell the
/// backend it is a different version than it is (`update.rs`
/// `desktop_chat_facts`, 2026-10-26).
pub fn chat_payload(body: &serde_json::Value) -> Result<serde_json::Value, String> {
    let body = body
        .as_object()
        .ok_or_else(|| "the chat request was not a JSON object".to_string())?;
    let messages = body
        .get("messages")
        .and_then(|m| m.as_array())
        .filter(|m| !m.is_empty() && m.iter().all(|x| x.is_object()))
        .ok_or_else(|| "the chat request had no messages".to_string())?;
    let mut out = serde_json::Map::new();
    out.insert(
        "messages".into(),
        serde_json::Value::Array(messages.clone()),
    );
    if let Some(auto) = body.get("auto").and_then(|v| v.as_bool()) {
        out.insert("auto".into(), serde_json::json!(auto));
    }
    match body.get("lane") {
        Some(serde_json::Value::String(lane)) if lane.len() <= 200 => {
            out.insert("lane".into(), serde_json::json!(lane));
        }
        Some(serde_json::Value::Null) => {
            out.insert("lane".into(), serde_json::Value::Null);
        }
        _ => {}
    }
    if let Some(stream) = body.get("stream").and_then(|v| v.as_bool()) {
        out.insert("stream".into(), serde_json::json!(stream));
    }
    if let Some(t) = body.get("temperature").and_then(|v| v.as_f64()) {
        if (0.0..=2.0).contains(&t) {
            out.insert("temperature".into(), serde_json::json!(t));
        }
    }
    // The same two history fields, checked the same way, as the quickbar's
    // (commands::chat_extras) - and `device` can only say "hud" from here.
    let conversation = body.get("conversation_id").and_then(|v| v.as_str());
    out.extend(crate::commands::chat_extras(conversation, Some("hud")));
    // "Chat about this project" (2026-12-11): a well-formed project id only.
    crate::commands::add_chat_project(
        &mut out,
        body.get("project").and_then(|v| v.as_str()),
        false,
    );
    Ok(serde_json::Value::Object(out))
}

/// The event main.js listens for, with the route text as its payload.
const HUD_ROUTE_EVENT: &str = "hud-route";

/// Whether a chat route asks for something only the Atlas bar does: keep one
/// of this PC's settings, show or hide a menu, or open Settings or the Brain.
fn wants_the_bar(raw: &str) -> bool {
    serde_json::from_str::<serde_json::Value>(raw).is_ok_and(|route| {
        [
            "app_setting",
            "menu_visibility",
            "open_settings",
            "open_brain",
            "screen_control",
        ]
        .iter()
        .any(|key| route.get(key).is_some_and(|v| !v.is_null()))
            || route.get("open_app_kind").and_then(|v| v.as_str()) == Some("jarvis")
    })
}

/// One reply, as the page's `fetch` shim rebuilds it into a `Response`.
#[derive(Debug, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct HudReply {
    pub status: u16,
    pub content_type: String,
    /// `X-Jarvis-Route`, as the backend sent it (the page reads the lane,
    /// the gate and the reason from it, as it always has).
    pub route: Option<String>,
    pub body: String,
}

fn reach_error(base: &str, e: &reqwest::Error) -> String {
    if e.is_connect() {
        format!("could not reach the Atlas server at {base}")
    } else if e.is_timeout() {
        "the Atlas server did not answer in time".to_string()
    } else {
        format!("the request failed: {e}")
    }
}

fn header(response: &reqwest::Response, name: &str) -> Option<String> {
    response
        .headers()
        .get(name)
        .and_then(|v| v.to_str().ok())
        .map(str::to_string)
}

/// One allowed HUD read's body with the private lists taken out when they are
/// hidden. `hud_get` is the only caller; keeping the decision in this one
/// function lets the tests hold what the command really runs, without a Tauri
/// app. The redaction covers every allowed route, so `/api/conversations` and
/// `/api/conversations/deleted` (audit finding H-3, 2026-12-31) are hidden
/// with `/api/history` and the rest.
fn hud_read_body(path: &str, body: String, private_hidden: bool) -> String {
    if private_hidden {
        crate::lock::redact_hud_read(path, &body)
    } else {
        body
    }
}

/// One of the HUD page's reads ([`allowed_get`]), with the token added here.
#[tauri::command]
pub async fn hud_get(app: AppHandle, path: String) -> Result<HudReply, String> {
    let path = allowed_get(&path)
        .ok_or_else(|| "the HUD window cannot read that - nothing was sent".to_string())?;
    let base = jarvis_base(&app);
    let mut response = jarvis_client(Some(GET_TIMEOUT))?
        .get(format!("{base}{path}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| reach_error(&base, &e))?;
    let status = response.status().as_u16();
    let content_type = header(&response, "Content-Type").unwrap_or_default();
    let route = header(&response, "X-Jarvis-Route");
    let mut bytes: Vec<u8> = Vec::new();
    while let Some(chunk) = response.chunk().await.map_err(|e| reach_error(&base, &e))? {
        bytes.extend_from_slice(&chunk);
        if bytes.len() > MAX_GET_BODY_BYTES {
            return Err("the Atlas server sent a reply too large for the HUD".to_string());
        }
    }
    let body = String::from_utf8_lossy(&bytes).into_owned();
    // "Windows Hello for memory lists and chat history" (lock.rs) covers the
    // HUD's copies too: its graph loses its fact and person dots, its chat
    // inventories and "what the brain reached for" trace are hidden, until
    // Show on the Brain has passed Windows Hello (privacy finding B1,
    // 2026-09-28; audit finding H-3, 2026-12-31).
    let body = hud_read_body(&path, body, crate::lock::private_hidden(&app));
    Ok(HudReply {
        status,
        content_type,
        route,
        body,
    })
}

/// The body the page may send back for one screen command: its id (`uc-` and
/// digits), whether the screen did it, and a short plain-words reason. The
/// device is added HERE, so a page cannot answer for the phone.
pub fn ui_answer_body(id: &str, ok: bool, said: &str) -> Result<serde_json::Value, String> {
    let digits = id.strip_prefix("uc-").unwrap_or("");
    if digits.is_empty() || digits.len() > 18 || !digits.bytes().all(|b| b.is_ascii_digit()) {
        return Err("that is not a screen command this window can answer".to_string());
    }
    let said: String = said.chars().take(UI_SAID_MAX).collect();
    Ok(serde_json::json!({
        "id": id,
        "device": "desktop",
        "ok": ok,
        "said": said,
    }))
}

/// The desktop's answer to one screen command: "I did it" or "I did not, and
/// here is why". It changes no setting and raises no card: the layout itself
/// was already applied (or refused) by the page's own editor rules, and this
/// only lets Atlas say so in chat. Not held on a stale link on purpose - the
/// answer is a report, not a decision, and a stale stream must not leave Atlas
/// telling the owner the screen did not answer when it did.
#[tauri::command]
pub async fn hud_ui_command_answer(
    app: AppHandle,
    id: String,
    ok: bool,
    said: String,
) -> Result<serde_json::Value, String> {
    let body = ui_answer_body(&id, ok, &said)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(UI_POST_TIMEOUT))?
        .post(format!("{base}{UI_COMMAND_RESULT_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| reach_error(&base, &e))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    if !(200..300).contains(&status) {
        return Err(crate::commands::backend_refusal(status, &text));
    }
    serde_json::from_str::<serde_json::Value>(&text)
        .ok()
        .filter(|value| value.is_object())
        .ok_or_else(|| "Atlas answered, but not in a way this app can read.".to_string())
}

/// The HUD's chat stream in flight: its own slot, so the HUD and the Atlas
/// bar never cancel each other's answer.
#[derive(Default)]
pub struct HudChatState(pub ChatState);

/// One message on a [`hud_chat`] channel, as JSON: in order, one `head`,
/// then the body in `data` pieces, then `end` once the body has ended. The
/// `end` rides the channel itself, so the page knows it has every piece
/// (the command's own reply travels a different way and can arrive first).
#[derive(Debug, Serialize)]
#[serde(tag = "kind", rename_all = "lowercase")]
enum ChatFrame {
    #[serde(rename_all = "camelCase")]
    Head {
        status: u16,
        content_type: String,
        route: Option<String>,
    },
    Data {
        text: String,
    },
    End,
}

fn send_frame(on_event: &Channel<String>, frame: &ChatFrame) -> Result<(), String> {
    let json = serde_json::to_string(frame).map_err(|e| e.to_string())?;
    on_event
        .send(json)
        .map_err(|e| format!("unable to reach the HUD page: {e}"))
}

/// The HUD's `POST /api/chat`, with the token added here.
///
/// `on_event` receives [`ChatFrame`]s: the status and headers, then the body
/// as it arrives, whole lines with each line's `\n` kept, so the page reads
/// exactly what it would have read from the server, then `end`. Resolves when
/// the body ends; rejects when the server could not be reached (the page's
/// `fetch` rejects then too) or the stream broke.
#[tauri::command]
pub async fn hud_chat(
    app: AppHandle,
    body: serde_json::Value,
    on_event: Channel<String>,
) -> Result<(), String> {
    let mut payload = chat_payload(&body)?;
    // This build's own facts, added here and never taken from the page (see
    // `chat_payload`): the update answers in the backend need the version
    // that is really running and whether it can verify a download.
    if let Some(map) = payload.as_object_mut() {
        map.insert("desktop".into(), crate::update::desktop_chat_facts(&app));
    }
    let cancel = app.state::<HudChatState>().0.begin();
    let base = jarvis_base(&app);
    let headers = jarvis_headers(&app)?;
    let outcome = tokio::select! {
        result = pump(&app, base, headers, payload, &on_event) => result,
        _ = cancel.notified() => Ok(()),
    };
    app.state::<HudChatState>().0.finish(&cancel);
    outcome
}

/// Stops the HUD's chat stream in flight, if there is one (the page's Stop,
/// a new message, or its two-minute silence watchdog).
#[tauri::command]
pub fn hud_chat_cancel(app: AppHandle) {
    app.state::<HudChatState>().0.cancel();
}

/// A side question's stream (2026-12-15): its own slot, beside the Atlas
/// bar's and the HUD's, so asking Atlas something while a task runs never
/// cancels the answer that runs the task. That matters more than it looks:
/// the PC stops a plan whose app went away in the middle of its answer, so
/// a new question on the bar's own slot would have stopped the task.
#[derive(Default)]
pub struct SideChatState(pub ChatState);

/// `POST /api/chat` for one side question from the Atlas bar. The same
/// whitelist as [`hud_chat`] ([`chat_payload`]) and the same frames, but the
/// device is this desktop app's, not the HUD's, so the PC files it as the
/// bar's question.
#[tauri::command]
pub async fn side_chat(
    app: AppHandle,
    body: serde_json::Value,
    on_event: Channel<String>,
) -> Result<(), String> {
    let payload = side_payload(&body, crate::update::desktop_chat_facts(&app))?;
    let cancel = app.state::<SideChatState>().0.begin();
    let base = jarvis_base(&app);
    let headers = jarvis_headers(&app)?;
    let outcome = tokio::select! {
        result = pump(&app, base, headers, payload, &on_event) => result,
        _ = cancel.notified() => Ok(()),
    };
    app.state::<SideChatState>().0.finish(&cancel);
    outcome
}

/// Stops the side question in flight, if there is one. Never touches the
/// bar's own answer, nor the HUD's.
#[tauri::command]
pub fn side_chat_cancel(app: AppHandle) {
    app.state::<SideChatState>().0.cancel();
}

/// The side question's body: [`chat_payload`]'s whitelist, with the device
/// said as "desktop" and this build's own facts added here, never taken from
/// the page.
fn side_payload(
    body: &serde_json::Value,
    facts: serde_json::Value,
) -> Result<serde_json::Value, String> {
    let mut payload = chat_payload(body)?;
    if let Some(map) = payload.as_object_mut() {
        map.insert("device".into(), serde_json::json!("desktop"));
        map.insert("desktop".into(), facts);
    }
    Ok(payload)
}

async fn pump(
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
        .map_err(|e| reach_error(&base, &e))?;

    // "open Notion", "open Chrome", "open the calculator" (jarvis_open.py): a
    // fast-path answer that names a PROGRAM is started HERE, in Rust, exactly
    // as the Atlas bar's own chat command starts one for its window
    // (`commands.rs::open_app_from_route` - the same shared call, so the two
    // chat paths cannot disagree about it). The HUD page holds no shell
    // command and no token; this is the half that can open a program. The
    // `jarvis` (Settings) and `brain` kinds are WINDOWS, and the page's own
    // route action opens them through `open_fix_place` - the same door its
    // settings gear already uses - so nothing here may start them twice.
    let route = header(&response, "X-Jarvis-Route");
    let open_note = route.as_deref().and_then(|raw| {
        crate::commands::open_app_from_route(raw, app)
            .ok()
            .flatten()
    });
    if let Some(raw) = route.as_deref() {
        crate::lock::apply_screen_hiding_from_route(raw, app);
        // "Turn off the glass look" typed in the main window: the Atlas bar
        // holds the commands for this PC's own settings and this window does
        // not, so the PC's route (never words from the page) is handed to it.
        if wants_the_bar(raw) {
            let _ = app.emit_to(crate::QUICKBAR_LABEL, HUD_ROUTE_EVENT, raw.to_string());
        }
    }
    send_frame(
        on_event,
        &ChatFrame::Head {
            status: response.status().as_u16(),
            content_type: header(&response, "Content-Type").unwrap_or_default(),
            route: route.clone(),
        },
    )?;
    // The backend already said it was opening it; when the PC could not, its
    // one plain sentence is part of the answer the owner reads, exactly as the
    // bar's stream appends the same note.
    if let Some(note) = open_note {
        send_frame(
            on_event,
            &ChatFrame::Data {
                text: format!("{note}\n"),
            },
        )?;
    }

    // Whole lines, cut from raw bytes so a character split across two
    // network chunks is never decoded half-way.
    let mut buffer: Vec<u8> = Vec::with_capacity(8 * 1024);
    while let Some(bytes) = response
        .chunk()
        .await
        .map_err(|e| format!("the stream broke: {e}"))?
    {
        buffer.extend_from_slice(&bytes);
        if let Some(last) = buffer.iter().rposition(|b| *b == b'\n') {
            let lines: Vec<u8> = buffer.drain(..=last).collect();
            send_frame(
                on_event,
                &ChatFrame::Data {
                    text: String::from_utf8_lossy(&lines).into_owned(),
                },
            )?;
        }
        // Bounded, as the Atlas bar's stream is: a body with no line break
        // would otherwise grow this until the app runs out of memory.
        if buffer.len() > crate::commands::MAX_CHAT_LINE_BYTES {
            return Err("the chat stream sent a line too long to be real".to_string());
        }
    }
    if !buffer.is_empty() {
        send_frame(
            on_event,
            &ChatFrame::Data {
                text: String::from_utf8_lossy(&buffer).into_owned(),
            },
        )?;
    }
    send_frame(on_event, &ChatFrame::End)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_bar_work_is_handed_to_the_bar() {
        assert!(wants_the_bar(
            r#"{"app_setting":{"key":"glass","value":"off"}}"#
        ));
        assert!(wants_the_bar(r#"{"open_app_kind":"jarvis"}"#));
        assert!(!wants_the_bar(r#"{"lane":"x","face_tuning":"sharper"}"#));
        assert!(!wants_the_bar("not json"));
    }

    /// Audit finding H-3 (2026-12-31): both chat inventories the HUD may read
    /// are on the allow-list, and the body `hud_get` hands the page is the
    /// redacted one while the private lists are hidden - never the titles.
    /// With the lists visible the PC's own answer is passed through, so the
    /// lock is the only thing that hides it.
    #[test]
    fn the_hud_conversation_reads_are_redacted_before_the_page_sees_them() {
        let title = "Zebra-Quartz-7731 HUD chat title";
        let list = serde_json::json!({
            "enabled": true, "recording": true, "undo_minutes": 10,
            "conversations": [{"id": "c0123456789", "title": title}]
        })
        .to_string();
        let deleted = serde_json::json!({
            "ok": true, "undo_minutes": 60,
            "conversations": [
                {"id": "c0123456789", "title": title, "deleted": 1790000000,
                 "seconds_left": 42}
            ]
        })
        .to_string();
        for (path, body) in [
            ("/api/conversations", &list),
            ("/api/conversations/deleted", &deleted),
        ] {
            assert_eq!(
                allowed_get(path).as_deref(),
                Some(path),
                "{path} is not a HUD read any more"
            );
            let shown = hud_read_body(path, body.clone(), true);
            assert!(!shown.contains("Zebra"), "{path} reached the page: {shown}");
            let v: serde_json::Value = serde_json::from_str(&shown).unwrap();
            assert_eq!(v["conversations"], serde_json::json!([]));
            assert_eq!(v["hidden"], true);
            assert_eq!(v["hidden_count"], 1);
            assert_eq!(hud_read_body(path, body.clone(), false), *body);
        }
        // A body the lock cannot read fails closed before it reaches the page.
        assert_eq!(
            hud_read_body(
                "/api/conversations/deleted",
                format!("not json {title}"),
                true
            ),
            r#"{"available":false,"hidden":true}"#
        );
    }

    #[test]
    fn the_page_reads_are_allowed_exactly() {
        for path in HUD_GET_PATHS {
            // Two paths on this list never go out bare: the calendar always
            // carries its window, and the Memory tab's read is always rebuilt
            // as the retire-aware refresh (Wave 10, ruling Q2 section 1.5).
            // Both are checked on their own below, with the query each sends.
            if path == CALENDAR_PATH || path == MEMORY_PENDING_PATH {
                continue;
            }
            assert_eq!(allowed_get(path).as_deref(), Some(path));
        }
        // The rail's nine presets, added 2026-10-21 - and only as a plain
        // GET: the apply is `apply_focus_preset`, never a read.
        assert_eq!(allowed_get("/api/presets").as_deref(), Some("/api/presets"));
        // Watching a website job (2026-12-20): bare, or with its ONE query.
        let live = format!("{BROWSER_LIVE_PATH}?picture=1");
        assert_eq!(allowed_get(&live).as_deref(), Some(live.as_str()));
        assert_eq!(allowed_get(&format!("{BROWSER_LIVE_PATH}?picture=0")), None);
        assert_eq!(
            allowed_get(&format!("{BROWSER_LIVE_PATH}?picture=1&x=2")),
            None
        );
        // The Current Models panel's list read, added 2026-10-26: a plain GET
        // on the exact path, and nothing around it.
        assert_eq!(allowed_get("/api/models").as_deref(), Some("/api/models"));
        // The Update button's cheap version read (2026-11-03, JARVIS-API
        // section 184.7): the block alone, on the exact path. No query, no
        // sub-path and no trailing slash - the page has one read here, and a
        // script in it cannot turn that into a different route.
        assert_eq!(
            allowed_get("/api/self/version").as_deref(),
            Some("/api/self/version")
        );
        // The negative cases are BUILT, not spelled: tools/check_parity.py scans
        // source text for route-shaped literals, and a spelled-out sub-path in a
        // test reads as a caller of a route this page never asks for. One real
        // literal, three constructed ones.
        for suffix in ["?x=1", "/", "/extra"] {
            let bad = format!("/api/self/version{suffix}");
            assert_eq!(
                allowed_get(&bad),
                None,
                "{bad} is not a read the page makes"
            );
        }
        // The "Personalize Atlas" banner's state, added 2026-11-03: the same
        // plain GET, so the HUD can say how far the quiz has got without
        // holding the pairing token. The two writes beside it stay refused.
        assert_eq!(allowed_get("/api/setup").as_deref(), Some("/api/setup"));
        assert_eq!(allowed_get("/api/work/apply"), None);
        assert_eq!(
            allowed_get("/api/retrieve?q=what%20is%20on%20today").as_deref(),
            Some("/api/retrieve?q=what%20is%20on%20today")
        );
        // The calendar (2026-10-29): its ONE query, a whole number from 1 to
        // 90 - the page's own window, and nothing else. The bare path is NOT a
        // path this page asks for, and refusing it is what also refuses
        // `?id=<id>` without a second rule.
        assert_eq!(
            allowed_get("/api/calendar"),
            None,
            "the page asks for a window, never the bare path"
        );
        for days in ["1", "7", "42", "90"] {
            let path = format!("/api/calendar?days={days}");
            assert_eq!(allowed_get(&path).as_deref(), Some(path.as_str()));
        }
        // It is rebuilt from the checked number, so a leading zero or a second
        // parameter can never ride through as part of "the page's own" path.
        assert_eq!(
            allowed_get("/api/calendar?days=007").as_deref(),
            None,
            "a padded number is not one the page sends"
        );
        // The Memory tab's pending-card list (2026-10-31): the two query forms
        // the page really sends, rebuilt from the checked strings, and every
        // other form refused - a script in the page cannot use hud_get to ask
        // for a different memory read through this path.
        assert_eq!(
            allowed_get("/api/memory/pending?retire_cards=1&sleep_offer=1").as_deref(),
            Some("/api/memory/pending?retire_cards=1&sleep_offer=1")
        );
        assert_eq!(
            allowed_get("/api/memory/pending?retire_cards=1").as_deref(),
            Some("/api/memory/pending?retire_cards=1")
        );
        // Wave 10 (Q2 section 1.5): the page's older BANNER read builds the
        // bare path. It is still allowed, but it is always rebuilt as the
        // retire-aware refresh - a desktop read of this queue never omits the
        // flag, so the count and the list below it agree and a retire card can
        // never be invisible to the app that labels it.
        assert_eq!(
            allowed_get("/api/memory/pending").as_deref(),
            Some("/api/memory/pending?retire_cards=1"),
            "a bare desktop pending read stopped asking for retire cards"
        );
        for bad in [
            "/api/memory/pending?sleep_offer=1",
            "/api/memory/pending?retire_cards=0",
            "/api/memory/pending?retire_cards=1&retire_cards=1",
            "/api/memory/pending?retire_cards=1&merge_cards=1",
            "/api/memory/pending?retire_cards=1&sleep_offer=1&x=1",
            "/api/memory/pending?retire_cards=1&sleep_offer=1#x",
            "/api/memory/pending/",
        ] {
            assert_eq!(allowed_get(bad), None, "{bad:?} was allowed");
        }
    }

    #[test]
    fn the_desktop_may_read_only_its_own_waiting_screen_commands() {
        let good = "/api/ui/commands?device=desktop";
        assert_eq!(allowed_get(good).as_deref(), Some(good));
        for bad in [
            "/api/ui/commands",
            "/api/ui/commands?device=phone",
            "/api/ui/commands?device=desktop&x=1",
            "/api/ui/commands?x=1&device=desktop",
            "/api/ui/commands/",
            "/api/ui/commands/result",
            "/api/ui/commands?device=desktop#x",
        ] {
            assert_eq!(allowed_get(bad), None, "{bad:?} was allowed");
        }
    }

    #[test]
    fn the_answer_body_names_the_desktop_and_nothing_a_page_can_reshape() {
        let body = ui_answer_body("uc-12", true, "Moved it.").unwrap();
        assert_eq!(body["device"], "desktop");
        assert_eq!(body["id"], "uc-12");
        assert_eq!(body["ok"], true);
        assert_eq!(body["said"], "Moved it.");
        // The page cannot answer for the phone: there is no device argument.
        assert_eq!(body.as_object().unwrap().len(), 4);
        // An id that is not `uc-` and digits is refused before anything is sent.
        for bad in [
            "",
            "uc-",
            "uc-x",
            "12",
            "uc-12 ",
            "uc-1234567890123456789",
            "../x",
        ] {
            assert!(
                ui_answer_body(bad, true, "x").is_err(),
                "{bad:?} was accepted"
            );
        }
        // The reason is cut at the number the backend cuts at.
        let long = "a".repeat(500);
        let cut = ui_answer_body("uc-1", false, &long).unwrap();
        assert_eq!(cut["said"].as_str().unwrap().chars().count(), UI_SAID_MAX);
    }

    #[test]
    fn a_waiting_note_job_may_be_followed_and_nothing_else_of_that_route() {
        let good = "/api/notes/capture?id=note_0123456789abcdef";
        assert_eq!(allowed_get(good).as_deref(), Some(good));
        for bad in [
            "/api/notes/capture",
            "/api/notes/capture?",
            "/api/notes/capture?id=",
            "/api/notes/capture?id=note_",
            "/api/notes/capture?id=note_0123456",
            "/api/notes/capture?id=note_0123456789ABCDEF",
            "/api/notes/capture?id=note_0123456789abcdeg",
            "/api/notes/capture?id=0123456789abcdef",
            "/api/notes/capture?id=note_0123456789abcdef&x=1",
            "/api/notes/capture?id=note_0123456789abcdef#x",
        ] {
            assert_eq!(allowed_get(bad), None, "{bad:?} was allowed");
        }
        let long = format!("/api/notes/capture?id=note_{}", "a".repeat(65));
        assert_eq!(allowed_get(&long), None);
        // Built from the constant, so the parity checker does not read a made-up
        // route in a test as a route the desktop really calls.
        let deeper = format!("{NOTE_CAPTURE_PATH}/more?id=note_0123456789abcdef");
        assert_eq!(allowed_get(&deeper), None);
    }

    #[test]
    fn nothing_else_is_allowed() {
        for path in [
            "",
            "/api/approve",
            "/api/deny",
            "/api/memory/facts",
            "/api/memory/export",
            "/api/status?x=1",
            "/api/status/",
            "/api/status#a",
            "/api/../api/approve",
            "/api/graph/../memory/export",
            "api/status",
            "/api/schedule/add",
            "/api/schedule/act",
            "/api/schedule?id=s0123456789",
            "/api/schedule?x=1",
            "/api/schedule/",
            // The Current Models panel may READ the list and nothing else:
            // every model write stays refused, and the catalogue query too.
            "/api/models/switch",
            "/api/models/install",
            "/api/models/rollback",
            "/api/models?recommend=1",
            "/api/models/",
            "/api/models#a",
            // The questionnaire's state may be READ and nothing else: planning
            // and applying change settings, and recording progress is the two
            // commands' door. A query on the read is not one the page sends.
            "/api/setup/plan",
            "/api/setup/apply",
            "/api/setup/progress",
            "/api/setup/",
            "/api/setup?section=learning",
            "http://127.0.0.1:4719/api/status",
            "/api/retrieve",
            "/api/retrieve?q=",
            "/api/retrieve?q=a&limit=999",
            "/api/retrieve?x=a",
            "/api/retrieve?q=a=b",
            "/api/retrieve?q=has space",
            "/api/pending\n",
            // The calendar may READ its own window and nothing else: every
            // write stays refused (the two commands are the only door, and the
            // settings switch is not this window's), and `?days=` is bounded.
            "/api/calendar/add",
            "/api/calendar/act",
            "/api/calendar/settings",
            "/api/calendar/",
            "/api/calendar?days=0",
            "/api/calendar?days=91",
            "/api/calendar?days=999",
            "/api/calendar?days=-1",
            "/api/calendar?days=1.5",
            "/api/calendar?days=abc",
            "/api/calendar?days=",
            "/api/calendar?days=07",
            "/api/calendar?days=90&x=1",
            "/api/calendar?id=c0123456789",
            "/api/calendar?x=days=90",
        ] {
            assert_eq!(allowed_get(path), None, "{path:?} was allowed");
        }
        let long = format!("/api/retrieve?q={}", "a".repeat(MAX_QUERY_BYTES + 1));
        assert_eq!(allowed_get(&long), None);
    }

    #[test]
    fn the_chat_body_keeps_only_the_pages_fields() {
        let body = serde_json::json!({
            "auto": true,
            "lane": null,
            "messages": [{"role": "user", "content": "hi", "provenance": "typed"}],
            "conversation_id": "abcdefgh12",
            "device": "desktop",
            "stream": true,
            "temperature": 0.7,
            "model": "someone-elses",
            "tools": [{"name": "send_email"}],
            "by": "hud",
        });
        let out = chat_payload(&body).unwrap();
        let keys: Vec<&String> = out.as_object().unwrap().keys().collect();
        for k in &keys {
            assert!(
                [
                    "messages",
                    "auto",
                    "lane",
                    "stream",
                    "temperature",
                    "conversation_id",
                    "device"
                ]
                .contains(&k.as_str()),
                "{k} was passed on"
            );
        }
        assert_eq!(out["device"], "hud", "the HUD can only say it is the HUD");
        assert_eq!(out["conversation_id"], "abcdefgh12");
        assert_eq!(out["messages"][0]["provenance"], "typed");
    }

    #[test]
    fn a_side_question_is_the_bars_own_and_keeps_the_whitelist() {
        let body = serde_json::json!({
            "messages": [{"role": "user", "content": "how far along are you?"}],
            "stream": true,
            "device": "hud",
            "token": "never passed on",
            "conversation_id": "side-question-0001",
        });
        let out = side_payload(&body, serde_json::json!({"v": 1})).expect("a body");
        assert_eq!(out["device"], "desktop");
        // Saved in History as its own chat (the owner's pick, 2026-12-16).
        assert_eq!(out["conversation_id"], "side-question-0001");
        assert_eq!(out["desktop"]["v"], 1);
        assert_eq!(out["stream"], true);
        assert!(out.get("token").is_none());
        assert!(side_payload(&serde_json::json!({"messages": []}), serde_json::json!({})).is_err());
    }

    #[test]
    fn the_channel_frames_are_the_shape_hud_bootstrap_reads() {
        let head = serde_json::to_value(ChatFrame::Head {
            status: 200,
            content_type: "text/event-stream".into(),
            route: Some("{}".into()),
        })
        .unwrap();
        assert_eq!(
            head,
            serde_json::json!({"kind": "head", "status": 200,
                "contentType": "text/event-stream", "route": "{}"})
        );
        let data = serde_json::to_value(ChatFrame::Data {
            text: "data: x\n".into(),
        })
        .unwrap();
        assert_eq!(
            data,
            serde_json::json!({"kind": "data", "text": "data: x\n"})
        );
        assert_eq!(
            serde_json::to_value(ChatFrame::End).unwrap(),
            serde_json::json!({"kind": "end"})
        );
    }

    #[test]
    fn a_chat_body_without_messages_is_refused() {
        assert!(chat_payload(&serde_json::json!({"messages": []})).is_err());
        assert!(chat_payload(&serde_json::json!({"messages": ["hi"]})).is_err());
        assert!(chat_payload(&serde_json::json!("hi")).is_err());
    }
}
