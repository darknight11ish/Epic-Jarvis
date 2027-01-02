//! Chat history on the PC - the Brain's History tab (JARVIS-API.md section
//! 18, "Chat history").
//!
//! The PC keeps each conversation, encrypted, when "Keep chat history on
//! this PC" is on (the default). This window lists them, opens one
//! read-only, searches what was said, deletes ONE at a time, and changes the
//! two settings. Five commands, each its own power, like the rest of
//! brain.rs:
//!
//! * [`brain_history_list`] - `GET /api/history`, a page at a time.
//! * [`brain_history_open`] - `GET /api/history/conversation?id=`.
//! * [`brain_history_search`] - `GET /api/history/search?q=` (section 71):
//!   the conversations whose words match, each with a snippet. A read,
//!   refused while the private lists are hidden, like opening one.
//! * [`brain_history_delete`] - `POST /api/conversations/clear`, one id: the
//!   two-phase route that raises ONE `conversation_clear` approval card and
//!   answers 202 `waiting` (2026-12-08; it used to post the uncarded
//!   `/api/history/delete`). The facts ticked beside it go with the same
//!   request, so they are forgotten on the same yes. [`chat_delete_state`]
//!   asks whether that delete has landed. There is
//!   no "delete all" here or on the server: irreversible bulk actions stay
//!   off the API.
//! * [`brain_history_archive`] - `POST /api/history/archive`, one id and one
//!   direction (the owner's ask of 2026-10-29: "make sure i can archive and
//!   delete chats"). Reversible, so no question and no card; the archived
//!   list is `GET /api/history?archived=1`.
//! * [`brain_history_settings`] - `POST /api/history/settings`, ONE field
//!   per request. Turning history ON only raises an approval card (tier
//!   `ask`), and is held while the event stream is stale (rule 4), exactly
//!   like the learning switch ([`super::brain_memory_learning`]). OFF is
//!   never held: it only narrows what Atlas does.
//! * [`brain_continue_chat`] - "Continue this chat" (the owner's decision,
//!   2026-09-28, "Chats, after the chat audit"): brings up the Atlas bar
//!   and tells it which conversation to carry on. It sends no words: the
//!   bar reads the conversation itself with [`chat_continue_open`], the
//!   quickbar's one read of History - a conversation it may carry on, and
//!   nothing else.
//! * [`hud_history_export`] - the HUD sidebar's Export (2026-11-15, the
//!   owner: "i also want an export and copy button on the sub menu of each
//!   individual chat"): writes ONE chat's already-read transcript as a
//!   Markdown file inside the owner's Downloads folder and answers with the
//!   full path. It makes no network request and adds no route; it never
//!   overwrites (a repeated export gets " (2)"), and it refuses any name
//!   that could point outside that one folder.
//!
//! The list takes a `kind` (chat, live, support, chatbot, compare): "Live
//! only" and the other History filters (the chat audit, 2026-09-28).
//!
//! "Windows Hello for memory lists and chat history" (lock.rs) covers this list too: while
//! the Brain's private lists are hidden, the list comes back with its
//! conversations taken out (how many there were is kept), and a transcript
//! is not opened at all - [`hud_history_export`] asks the same first, so one
//! cannot be written to a file either. Here, in Rust, so a page script
//! cannot read round it.
//!
//! The answer-reading functions are plain functions of (status, body) so
//! their tests run without a Tauri app or a network.

use tauri::AppHandle;
use tauri::Manager;

use super::{require_link_live, READ_TIMEOUT, WRITE_TIMEOUT};
use crate::commands;

/// What a backend without chat history (without `chat-history.patch`) is
/// told to do about it. The page shows this sentence as it is.
pub(crate) const HISTORY_UPDATE: &str = "This PC's Atlas does not keep chat history yet. \
     Update the backend by running apply-patches.ps1, then open this again.";

/// The only "Delete conversations older than" choices the PC takes: never
/// (0, the default), 30 days, 90 days, a year.
pub(crate) const KEEP_DAYS: [u32; 4] = [0, 30, 90, 365];

/// What a transcript open is refused with while the private lists are
/// hidden.
pub(crate) const HISTORY_STILL_HIDDEN: &str = "Your chat history is hidden. Press Show on \
     the Brain's History tab and confirm it is you with Windows Hello first.";

/// The kinds of conversation History keeps (`jarvis_chat_log.KINDS`) - the
/// only `kind` a list may be narrowed to. Anything else is not sent.
pub(crate) const KINDS: [&str; 5] = ["chat", "live", "support", "chatbot", "compare"];

/// Chat tags (docs/CHAT-TAGS-DESIGN.md section 10, the frozen contract): a
/// tag is `{id, name, colour 0-7, icon, order}`, one per chat, at most 12,
/// names 1-24 characters (the PC holds the limit of 12). The owner's tag
/// names are their own words, so every tag command below asks [`crate::lock::private_hidden`] first.
pub(crate) const TAG_NAME_MAX: usize = 24;
pub(crate) const TAG_COLOURS: i64 = 8;
/// The shared icon list; each app draws them with its own icons.
pub(crate) const TAG_ICONS: [&str; 10] = [
    "briefcase",
    "book",
    "home",
    "folder",
    "lightbulb",
    "star",
    "flag",
    "wrench",
    "leaf",
    "music",
];
/// The `error` codes the PC's tag routes answer with. The page maps each to
/// one plain sentence; anything else is not passed on as a code.
pub(crate) const TAG_ERROR_CODES: [&str; 8] = [
    "bad_name",
    "name_taken",
    "too_many_tags",
    "bad_colour",
    "bad_icon",
    "tag_not_found",
    "not_found",
    "bad_request",
];

/// What a backend without chat tags is told to do about it.
pub(crate) const TAGS_UPDATE: &str = "This PC's Atlas cannot sort chats under tags yet. \
     Update the backend by running apply-patches.ps1, then open this again.";

/// What a tag read or edit is refused with while the private lists are
/// hidden: tag names are the owner's words, like titles.
pub(crate) const TAGS_STILL_HIDDEN: &str = "Your chat history is hidden, and so are your tag \
     names. Press Show on the Brain's History tab and confirm it is you with Windows Hello first.";

/// The kinds "Continue this chat" may carry on (`jarvis_chat_log.CONTINUABLE`).
pub(crate) const CONTINUABLE: [&str; 2] = ["chat", "live"];

/// What the quickbar is told when it asks to carry on a chat it may not:
/// a support record, a chatbot conversation or a comparison. The Brain
/// shows the PC's own reason (`continue_why`) before it ever gets here.
pub(crate) const NOT_CONTINUABLE: &str = "That conversation can't be continued: it is a \
     record of a chat with someone other than Atlas.";

/// The event the Atlas bar hears "Continue this chat" by: the id alone.
pub(crate) const CONTINUE_EVENT: &str = "continue-chat";

/// "Continue this chat" with the owner's answer to Atlas's last question
/// (2026-12-21): a JSON string `{"id", "reply"}`.
pub(crate) const CONTINUE_REPLY_EVENT: &str = "continue-chat-reply";
const REPLY_MAX_CHARS: usize = 400;

/// A page of the list: 30 unless asked, never more than the server's 100.
const DEFAULT_LIMIT: u32 = 30;
const MAX_LIMIT: u32 = 100;

/// "Search what was said" (JARVIS-API.md section 71): the PC's own limits
/// (`jarvis_chat_log.SEARCH_MAX_CHARS`, `SEARCH_DEFAULT`, `SEARCH_MAX`).
/// Nothing longer is sent.
const SEARCH_MAX_CHARS: usize = 100;
const SEARCH_DEFAULT: u32 = 20;
const SEARCH_MAX: u32 = 50;

/// What a PC whose backend cannot search the words yet (no
/// `brain-reads.patch`) is told. The page then searches titles only, and
/// says so with this sentence. The phone says the same (`ChatLog.SEARCH_OLD`).
pub(crate) const SEARCH_UPDATE: &str = "This PC's Atlas can only search titles. To search \
     what was said, update it by running apply-patches.ps1 on the PC.";

/// What a search is refused with while the private lists are hidden.
pub(crate) const SEARCH_STILL_HIDDEN: &str = "Your chat history is hidden. Press Show on \
     the Brain's History tab and confirm it is you with Windows Hello first.";

/// `GET /api/history/search`'s path for these words, or why not. The words
/// are tidied (runs of spaces become one) and every byte that is not a
/// plain letter, digit or `-._~` is percent-encoded, so nothing the owner
/// types can start a second parameter.
pub(crate) fn search_path(
    query: &str,
    limit: Option<u32>,
    kind: Option<&str>,
) -> Result<String, String> {
    let words = query.split_whitespace().collect::<Vec<_>>().join(" ");
    if words.chars().count() < 2 {
        return Err("Type at least two letters to search what was said.".to_string());
    }
    if words.chars().count() > SEARCH_MAX_CHARS {
        return Err(format!(
            "That search is too long. Use up to {SEARCH_MAX_CHARS} characters."
        ));
    }
    let limit = limit.unwrap_or(SEARCH_DEFAULT).clamp(1, SEARCH_MAX);
    let mut path = format!(
        "/api/history/search?q={}&limit={limit}",
        commands::encode_path_segment(&words)
    );
    // "Live only" and a typed search combine (the second chat audit,
    // 2026-09-28, finding 8): the same kinds the list may be narrowed to.
    match kind.filter(|k| !k.is_empty()) {
        None => {}
        Some(k) if KINDS.contains(&k) => path.push_str(&format!("&kind={k}")),
        Some(k) => return Err(format!("{k:?} is not a kind of conversation History keeps")),
    }
    Ok(path)
}

/// [`brain_history_search`]'s reading of the answer.
///
/// * 2xx with `query_ok` and a `conversations` list - passed on as it is.
/// * 404 or 501 - `{"available": false, "why": SEARCH_UPDATE}`: a backend
///   without the search, which the page answers by searching titles.
/// * anything else - the backend's own sentence, or a plain line.
pub(crate) fn search_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| {
                v.get("query_ok").is_some_and(|q| q.is_boolean())
                    && v.get("conversations").is_some_and(|c| c.is_array())
            })
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 || status == 501 {
        return Ok(serde_json::json!({ "available": false, "why": SEARCH_UPDATE }));
    }
    Err(commands::backend_refusal(status, body))
}

/// `GET /api/history`'s path for one page. `before` is the `updated` of the
/// oldest conversation already shown; it is written as the plain number the
/// page was given (Rust never writes an `f64` in exponent form), so paging
/// neither repeats nor skips one.
#[cfg(test)]
pub(crate) fn list_path(
    limit: Option<u32>,
    before: Option<f64>,
    kind: Option<&str>,
) -> Result<String, String> {
    list_path_tagged(limit, before, kind, None, false)
}

/// A tag filter for the list: `none` (untagged) or a whole tag id. Anything
/// else is not sent, so nothing typed can start a second parameter.
pub(crate) fn tag_filter(tag: &str) -> Result<String, String> {
    if tag == "none" {
        return Ok("none".to_string());
    }
    match tag.parse::<u32>() {
        Ok(n) if n > 0 && tag == n.to_string() => Ok(n.to_string()),
        _ => Err(format!("{tag:?} is not a tag this PC keeps")),
    }
}

/// [`list_path`] narrowed to one tag (`tag=<id>` or `tag=none`) and/or to the
/// archived chats (`archived=1`; `false` asks for the live list, which is the
/// PC's default and so sends no parameter).
pub(crate) fn list_path_tagged(
    limit: Option<u32>,
    before: Option<f64>,
    kind: Option<&str>,
    tag: Option<&str>,
    archived: bool,
) -> Result<String, String> {
    let limit = limit.unwrap_or(DEFAULT_LIMIT).clamp(1, MAX_LIMIT);
    let mut path = format!("/api/history?limit={limit}");
    if let Some(b) = before {
        if !b.is_finite() || b <= 0.0 {
            return Err(format!("{b} is not a moment in time"));
        }
        path.push_str(&format!("&before={b}"));
    }
    match kind.filter(|k| !k.is_empty()) {
        None => {}
        Some(k) if KINDS.contains(&k) => path.push_str(&format!("&kind={k}")),
        Some(k) => return Err(format!("{k:?} is not a kind of conversation History keeps")),
    }
    if let Some(t) = tag.filter(|t| !t.is_empty()) {
        path.push_str(&format!("&tag={}", tag_filter(t)?));
    }
    // The archived list is a list of its own (the PC lists ONLY archived chats
    // for `archived=1`); the live list sends nothing, which is the PC default.
    if archived {
        path.push_str("&archived=1");
    }
    Ok(path)
}

// ---------------------------------------------------------------------------
// The HUD's History sidebar (2026-10-27)
// ---------------------------------------------------------------------------
//
// The owner asked for "a history tab with a column icon that opens up a menu
// that looks like all the conversations in the deepseek harness on desktop
// for the jarvis HUD ... both should have pinnable chats, project
// organization by chat". The page that draws it (`jarvis_hud.html`'s new
// History button, `src/hud-history.js`) holds NO pairing token (apps
// security audit M2), so every read it makes goes through
// `hud_proxy::hud_get`, whose allow-list is exact paths - and these three
// reads need a query.
//
// SO THE QUERY IS CHECKED HERE, ONCE. `history_read_path` is the only place
// that turns a page's string into a History read, it accepts only the three
// shapes the sidebar really sends, each parameter at most once, and it gives
// back a path rebuilt from checked pieces. The allow-list never learns to
// pass a free-form string through, and nothing typed into the HUD's search
// box ever reaches a URL as a parameter.

/// The most rows one History read may ask for (the PC's own `LIST_MAX`).
const HUD_LIST_MAX: u32 = 100;

/// A string of ASCII digits, at most `max_digits` long, as a number in
/// `1..=max`. A leading zero is refused (`03`): the page never writes one, and
/// two spellings of the same page are two things to reason about for nothing.
fn digits_in(v: &str, max_digits: usize, max: u32) -> Option<u32> {
    if v.is_empty()
        || v.len() > max_digits
        || !v.bytes().all(|b| b.is_ascii_digit())
        || (v.len() > 1 && v.starts_with('0'))
    {
        return None;
    }
    match v.parse::<u32>() {
        Ok(n) if (1..=max).contains(&n) => Some(n),
        _ => None,
    }
}

/// `before=<unix seconds>`, kept as the digits the page wrote (never
/// re-formatted through an `f64`, which can print in exponent form).
fn seconds_text(v: &str) -> Option<String> {
    let (whole, frac) = match v.split_once('.') {
        Some((w, f)) => (w, Some(f)),
        None => (v, None),
    };
    if whole.is_empty() || whole.len() > 12 || !whole.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    if let Some(f) = frac {
        if f.is_empty() || f.len() > 6 || !f.bytes().all(|b| b.is_ascii_digit()) {
            return None;
        }
    }
    match v.parse::<f64>() {
        Ok(n) if n.is_finite() && n > 0.0 => Some(v.to_string()),
        _ => None,
    }
}

/// `/api/history`'s query as the HUD may send it: at most one each of
/// `limit`, `before`, `kind`, `tag` and `archived`, in any order, rebuilt in
/// one order. `archived` has one spelling - the PC's own `archived=1` - so
/// the archived list the sidebar shows is exactly the PC's archived list.
fn hud_list_path(query: &str) -> Option<String> {
    let mut limit: Option<u32> = None;
    let mut before: Option<String> = None;
    let mut kind: Option<&str> = None;
    let mut tag: Option<String> = None;
    let mut archived: Option<bool> = None;
    for pair in query.split('&') {
        let (key, value) = pair.split_once('=')?;
        if value.is_empty() {
            return None;
        }
        match key {
            "limit" if limit.is_none() => limit = Some(digits_in(value, 3, HUD_LIST_MAX)?),
            "before" if before.is_none() => before = Some(seconds_text(value)?),
            "kind" if kind.is_none() => {
                kind = Some(*KINDS.iter().find(|k| **k == value)?);
            }
            "tag" if tag.is_none() => tag = Some(tag_filter(value).ok()?),
            // The archived list is on or off, one spelling each, at most once.
            "archived" if archived.is_none() => {
                archived = Some(match value {
                    "1" => true,
                    "0" => false,
                    _ => return None,
                })
            }
            _ => return None,
        }
    }
    let mut path = String::from("/api/history");
    let mut sep = '?';
    if let Some(n) = limit {
        path.push_str(&format!("{sep}limit={n}"));
        sep = '&';
    }
    if let Some(b) = before {
        path.push_str(&format!("{sep}before={b}"));
        sep = '&';
    }
    if let Some(k) = kind {
        path.push_str(&format!("{sep}kind={k}"));
        sep = '&';
    }
    if let Some(t) = tag {
        path.push_str(&format!("{sep}tag={t}"));
        sep = '&';
    }
    if archived == Some(true) {
        path.push_str(&format!("{sep}archived=1"));
    }
    Some(path)
}

/// One History read the HUD sidebar may make, as a path to send, or `None`.
///
/// * `/api/history` (optional `limit`, `before`, `kind`, `tag`, `archived=1`) -
///   the list, or the archived list.
/// * `/api/history/conversation?id=` - one chat, for a click on a row.
/// * `/api/history/tags` - the owner's tags with their counts (the groups).
/// * `/api/conversations/deleted` - Recently deleted (titles and time left).
/// * `/api/conversations/clear?id=` - was this ONE chat deleted? Yes or no.
///
/// Pinning, filing, archiving and deleting are NOT reads: they are
/// `hud_history_act`, below.
pub(crate) fn history_read_path(path: &str) -> Option<String> {
    if path.is_empty()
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
    match route {
        "/api/history/tags" => query.is_none().then(|| route.to_string()),
        DELETED_ROUTE => query.is_none().then(|| route.to_string()),
        "/api/history/conversation" | DELETE_STATE_ROUTE => {
            let id = checked_id(query?.strip_prefix("id=")?).ok()?;
            Some(format!("{route}?id={id}"))
        }
        "/api/history" => match query {
            None => Some(route.to_string()),
            Some(q) => hud_list_path(q),
        },
        _ => None,
    }
}

/// What ONE History write from the HUD sidebar sends: the route and body, or
/// why not. Pure - every refusal below is held by a test without a Tauri app.
///
/// Four actions, the same four the Brain's History tab offers on one chat:
/// `pin` (`pinned` true or false), `tag` (`tag` a tag id, or JSON null to
/// take the tag off), `archive` (`archived` true or false: put it away, or
/// bring it back) and `delete`. Anything else is refused, and a field the
/// action does not use is refused rather than ignored: a page that sent
/// "pin" with a tag meant something this command does not do.
pub(crate) fn hud_act_body(
    action: &str,
    id: &str,
    pinned: Option<bool>,
    tag: Option<&serde_json::Value>,
    archived: Option<bool>,
) -> Result<(&'static str, serde_json::Value), String> {
    let id = checked_id(id)?;
    let mixed = || "That request mixed two History actions up, so nothing was sent.".to_string();
    match action {
        "pin" => {
            let pinned = pinned.ok_or_else(|| {
                "A pin has to say which way: true to pin, false to take it off.".to_string()
            })?;
            if tag.is_some() || archived.is_some() {
                return Err(mixed());
            }
            Ok((
                "/api/history/pin",
                serde_json::json!({ "id": id, "pinned": pinned }),
            ))
        }
        "tag" => {
            if pinned.is_some() || archived.is_some() {
                return Err(mixed());
            }
            let tag_id = match tag {
                Some(serde_json::Value::Null) => None,
                Some(serde_json::Value::Number(n)) => match n.as_i64() {
                    Some(v) if v > 0 && v <= i64::from(u32::MAX) => Some(v),
                    _ => return Err(no_tag()),
                },
                _ => return Err(no_tag()),
            };
            // The SAME body builder the Brain's History tab uses.
            Ok(("/api/history/tag", tag_chat_body(id, tag_id)?))
        }
        // Archiving is reversible, asks no question, and is ONE flag in each
        // direction - the same body builder the Brain's own archive command
        // uses, so the two windows cannot drift into two requests.
        "archive" => {
            let archived = archived.ok_or_else(|| {
                "An archive change has to say which way: true to archive, false to put it back."
                    .to_string()
            })?;
            if pinned.is_some() || tag.is_some() {
                return Err(mixed());
            }
            Ok(("/api/history/archive", archive_body(id, archived)?))
        }
        "delete" => {
            if pinned.is_some() || tag.is_some() || archived.is_some() {
                return Err(mixed());
            }
            // ... and the same delete builder.
            Ok(("/api/conversations/clear", delete_body(id)?))
        }
        _ => Err(
            "The History sidebar can pin, file, archive or delete one chat - nothing else."
                .to_string(),
        ),
    }
}

fn no_tag() -> String {
    "A chat is filed under one of the tags History already lists, or under none.".to_string()
}

/// The route a chat's new title is posted to (JARVIS-API.md section 18.9,
/// 2026-12-12). It is answered by the PC's self-portrait door, not by the
/// older `/api/history/*` routes, which a patch hard-codes.
pub(crate) const RENAME_ROUTE: &str = "/api/conversations/rename";

/// The most characters a chat title may have - the PC's own `TITLE_CHARS`.
pub(crate) const TITLE_MAX_CHARS: usize = 80;

/// What the HUD is told when a title is empty, too long or on two lines.
pub(crate) const BAD_TITLE: &str = "A title is 1 to 80 characters on one line.";

/// What an older PC, which has no rename route, is answered with.
pub(crate) const RENAME_NOT_ON_THIS_PC: &str = "This PC's Atlas is older and cannot rename \
     chats yet. Update it, then try again.";

/// The two routes that merge chats and undo a merge (JARVIS-API.md section
/// 18.10, 2026-12-12), answered by the same self-portrait door as a rename.
pub(crate) const MERGE_ROUTE: &str = "/api/conversations/merge";
pub(crate) const UNMERGE_ROUTE: &str = "/api/conversations/unmerge";

/// What an older PC, which has no merge route, is answered with.
pub(crate) const MERGE_NOT_ON_THIS_PC: &str = "This PC's Atlas is older and cannot merge \
     chats yet. Update it, then try again.";

/// Said when a merge names the same chat twice, or no second chat.
pub(crate) const MERGE_NEEDS_TWO: &str = "A merge needs two different chats.";

/// Recently deleted, and bringing one deleted chat back while the undo window
/// is open (JARVIS-API.md section 18.11, 2026-12-13). The same door answers.
pub(crate) const DELETED_ROUTE: &str = "/api/conversations/deleted";
/// Was ONE chat deleted? (A `GET`; the delete itself is the `POST`.)
pub(crate) const DELETE_STATE_ROUTE: &str = "/api/conversations/clear";
pub(crate) const RESTORE_ROUTE: &str = "/api/conversations/restore";

/// What an older PC, which keeps no deleted chats, is answered with.
pub(crate) const RESTORE_NOT_ON_THIS_PC: &str = "This PC's Atlas is older and deletes a chat \
     at once, so there is nothing to bring back. Update it to get Recently deleted.";

/// [`hud_act_body`] plus the actions the older routes do not carry: `rename`,
/// with its `title`, and `merge` (with the `other` chat) and `unmerge`. Pure, like `hud_act_body`, so every refusal is held by a test.
/// A title sent with any other action - or a pin, tag or archive flag sent
/// with a rename - is refused rather than ignored.
pub(crate) fn hud_act_request(
    action: &str,
    id: &str,
    pinned: Option<bool>,
    tag: Option<&serde_json::Value>,
    archived: Option<bool>,
    title: Option<&str>,
    other: Option<&str>,
) -> Result<(&'static str, serde_json::Value), String> {
    let mixed = || "That request mixed two History actions up, so nothing was sent.".to_string();
    let flags = pinned.is_some() || tag.is_some() || archived.is_some();
    if action == "rename" {
        if flags || other.is_some() {
            return Err(mixed());
        }
        return Ok((RENAME_ROUTE, rename_body(id, title.unwrap_or(""))?));
    }
    if action == "merge" {
        if flags || title.is_some() {
            return Err(mixed());
        }
        return Ok((MERGE_ROUTE, merge_body(id, other.unwrap_or(""))?));
    }
    if action == "unmerge" || action == "restore" {
        if flags || title.is_some() || other.is_some() {
            return Err(mixed());
        }
        let route = if action == "restore" {
            RESTORE_ROUTE
        } else {
            UNMERGE_ROUTE
        };
        return Ok((route, serde_json::json!({ "id": checked_id(id)? })));
    }
    if title.is_some() || other.is_some() {
        return Err(mixed());
    }
    hud_act_body(action, id, pinned, tag, archived)
}

/// The body for `POST /api/conversations/rename`: the id and the new title,
/// trimmed, and nothing else. The PC checks the title again (and refuses the
/// crisis title, App lock and a chat that is not there); this only stops a
/// request that could never be right from leaving the window.
pub(crate) fn rename_body(id: &str, title: &str) -> Result<serde_json::Value, String> {
    let id = checked_id(id)?;
    if title.contains(['\n', '\r']) {
        return Err(BAD_TITLE.to_string());
    }
    let title = title.split_whitespace().collect::<Vec<_>>().join(" ");
    if title.is_empty()
        || title.chars().count() > TITLE_MAX_CHARS
        || title.chars().any(char::is_control)
    {
        return Err(BAD_TITLE.to_string());
    }
    Ok(serde_json::json!({ "id": id, "title": title }))
}

/// The body for `POST /api/conversations/merge` from the HUD: this chat and
/// ONE other, both real ids and not the same one. The PC checks both again
/// (that they are kept, that neither is a crisis or support record).
pub(crate) fn merge_body(id: &str, other: &str) -> Result<serde_json::Value, String> {
    let id = checked_id(id)?;
    let other = checked_id(other).map_err(|_| MERGE_NEEDS_TWO.to_string())?;
    if id == other {
        return Err(MERGE_NEEDS_TWO.to_string());
    }
    Ok(serde_json::json!({ "ids": [id, other] }))
}

/// A merge's or an undo's reading: a 2xx must say `ok` and name the chat
/// (`id`); a refusal is the PC's own sentence; a bare 404 or 405 is an older
/// PC with no such route.
pub(crate) fn merge_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    door_answer(status, body, "id", MERGE_NOT_ON_THIS_PC)
}

/// A restore's reading: the same shape as a merge's, with its own words for
/// an older PC that has no Recently deleted.
pub(crate) fn restore_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    door_answer(status, body, "id", RESTORE_NOT_ON_THIS_PC)
}

/// The rename's reading. A 2xx must say `ok` and the `title` it now has.
/// Anything else is the PC's own plain sentence when it sent one (a bad title,
/// a chat that is not there, a crisis chat, App lock); a bare 404 or 405 with
/// no sentence is an older PC that has no such route.
pub(crate) fn rename_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    door_answer(status, body, "title", RENAME_NOT_ON_THIS_PC)
}

/// The self-portrait door's answers, read the same way for every route it
/// carries: `ok` and the one string field that says it happened.
fn door_answer(
    status: u16,
    body: &str,
    needs: &str,
    older: &str,
) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| {
                v.get("ok").and_then(|o| o.as_bool()) == Some(true)
                    && v.get(needs).is_some_and(|a| a.is_string())
            })
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if let Some(said) = parsed(body)
        .filter(|v| v.get("ok").and_then(|o| o.as_bool()) == Some(false))
        .and_then(|v| {
            v.get("message")
                .and_then(|m| m.as_str())
                .map(str::to_string)
        })
        .filter(|m| !m.trim().is_empty())
    {
        return Err(said);
    }
    if status == 404 || status == 405 {
        return Err(older.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

/// [`chat_continue_open`]'s reading: the conversation, only when it is a
/// kind the bar may carry on. An older PC that sends no `kind` is an
/// ordinary chat (every conversation it kept was one, or a support record,
/// which it cannot tell apart - so it is let through only when no turn is
/// a support or chatbot row).
pub(crate) fn continue_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    let conv = conversation_answer(status, body)?;
    let kind = conv.get("kind").and_then(|k| k.as_str()).unwrap_or("chat");
    let others = conv
        .get("turns")
        .and_then(|t| t.as_array())
        .is_some_and(|turns| {
            turns.iter().any(|t| {
                matches!(
                    t.get("role").and_then(|r| r.as_str()),
                    Some("support") | Some("chatbot")
                )
            })
        });
    if !CONTINUABLE.contains(&kind) || others {
        return Err(NOT_CONTINUABLE.to_string());
    }
    // The PC's own "no" (a chat titled "A difficult moment" is kept but not
    // carried on - the second chat audit, 2026-09-28): its own plain reason.
    if conv.get("continuable").and_then(|c| c.as_bool()) == Some(false) {
        let why = conv
            .get("continue_why")
            .and_then(|w| w.as_str())
            .filter(|w| !w.trim().is_empty())
            .unwrap_or(NOT_CONTINUABLE);
        return Err(why.to_string());
    }
    Ok(conv)
}

/// The id, checked before it goes into a URL or a body: 8-64 characters of
/// `[A-Za-z0-9_-]`, what the PC makes and accepts. Nothing else can reach
/// the query string.
fn checked_id(id: &str) -> Result<&str, String> {
    if commands::valid_conversation_id(id) {
        Ok(id)
    } else {
        Err("That is not a conversation this PC keeps.".to_string())
    }
}

fn parsed(body: &str) -> Option<serde_json::Value> {
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object())
}

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. \
     Update the backend by running apply-patches.ps1.";

/// [`brain_history_list`]'s reading of the answer.
///
/// * 2xx with `enabled` and a `conversations` list - passed on as it is.
/// * 404 - `{"available": false, "why": HISTORY_UPDATE}`: an older backend,
///   which the page says plainly rather than as an error.
/// * anything else - the backend's own sentence, or a plain line.
pub(crate) fn list_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| {
                v.get("enabled").is_some_and(|e| e.is_boolean())
                    && v.get("conversations").is_some_and(|c| c.is_array())
            })
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": HISTORY_UPDATE }));
    }
    Err(commands::backend_refusal(status, body))
}

/// [`brain_history_open`]'s reading: the transcript, or why not. A 404 is
/// "no such conversation" - it was deleted (here, on the phone, or by the
/// keep setting) after the list was read.
pub(crate) fn conversation_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get("turns").is_some_and(|t| t.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Err(
            "That conversation is no longer kept on this PC. It was deleted, \
                    or it was older than the keep setting."
                .to_string(),
        );
    }
    Err(commands::backend_refusal(status, body))
}

/// [`brain_history_delete`]'s reading. A 202 `{"waiting": true}` is NOT a
/// delete: the PC raised its approval card and the chat is still there until a
/// person approves it, so the answer is passed on whole and the page must not
/// say "deleted" for it. A 404 means it is already gone -
/// which is what was asked for - so it is `{"ok": true, "gone": true}`, and
/// the page says it was already deleted rather than that deleting failed.
pub(crate) fn delete_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return Ok(parsed(body).unwrap_or_else(|| serde_json::json!({ "ok": true })));
    }
    if status == 404 {
        return Ok(serde_json::json!({ "ok": true, "gone": true }));
    }
    Err(commands::backend_refusal(status, body))
}

/// [`brain_history_archive`]'s reading. A 2xx must say `ok` and which way
/// the chat now is (`archived`). Anything else is the PC's own plain
/// sentence when it sent one - a bad id (`bad_request`), an id naming no
/// chat (`not_found`), or `locked` while "Hide memory lists and chat
/// history" is on - else a plain line with the status code.
pub(crate) fn archive_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| {
                v.get("ok").and_then(|o| o.as_bool()) == Some(true)
                    && v.get("archived").is_some_and(|a| a.is_boolean())
            })
            .ok_or_else(|| UNREADABLE.to_string());
    }
    // The PC's failures are classified: `{"ok": false, "error": "<code>",
    // "message": "<one plain sentence>"}`. The sentence is shown as it is.
    if let Some(said) = parsed(body)
        .filter(|v| v.get("ok").and_then(|o| o.as_bool()) == Some(false))
        .and_then(|v| {
            v.get("message")
                .and_then(|m| m.as_str())
                .map(str::to_string)
        })
        .filter(|m| !m.trim().is_empty())
    {
        return Err(said);
    }
    Err(commands::backend_refusal(status, body))
}

/// The body for `POST /api/history/settings`: exactly ONE of the two, as
/// the server takes them (anything else is a 400 there). `keep_days` only
/// from [`KEEP_DAYS`]. (The undo window is Settings' own: history_settings.rs.)
pub(crate) fn settings_body(
    enabled: Option<bool>,
    keep_days: Option<u32>,
) -> Result<serde_json::Value, String> {
    match (enabled, keep_days) {
        (Some(on), None) => Ok(serde_json::json!({ "enabled": on })),
        (None, Some(days)) if KEEP_DAYS.contains(&days) => {
            Ok(serde_json::json!({ "keep_days": days }))
        }
        (None, Some(days)) => Err(format!(
            "{days} days is not a choice; pick never, 30 days, 90 days or 1 year."
        )),
        _ => Err("Change one chat history setting at a time.".to_string()),
    }
}

/// [`brain_history_settings`]'s reading. 200 (off, keep days) and 202
/// (`{"waiting": true}` - a card was raised, history is NOT on yet) are both
/// answers to show as they are; a 503 (the tier is not `ask`) and anything
/// else is the backend's own sentence.
pub(crate) fn settings_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body).ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Err(HISTORY_UPDATE.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

/// One conversation list read (`/api/history`, `/api/conversations` and
/// `/api/conversations/deleted` share it) with its conversations taken out,
/// for while the private lists are hidden (lock.rs, and the Brain's own
/// History tab).
///
/// Only the PC's safe status - booleans and whole numbers (`enabled`,
/// `recording`, `waiting`, `encrypted`, `ok`, `keep_days`, `undo_minutes`) -
/// and the count stay. Every conversation row goes, and every other field
/// with it, so a title cannot ride along in a field this code has not heard
/// of. A value that is not an object with a `conversations` array is an
/// unreadable answer and fails closed to `{"available": false, "hidden":
/// true}`, never the original body (audit finding H-3, 2026-12-31).
pub(crate) fn redact_list(list: serde_json::Value) -> serde_json::Value {
    let unreadable = || serde_json::json!({ "available": false, "hidden": true });
    let Some(obj) = list.as_object() else {
        return unreadable();
    };
    let Some(serde_json::Value::Array(items)) = obj.get("conversations") else {
        return unreadable();
    };
    // If the PC itself has already withheld the rows, it kept the real count
    // in `hidden_count`; do not overwrite that with zero.
    let count = if items.is_empty() && obj.get("hidden").and_then(|v| v.as_bool()) == Some(true) {
        obj.get("hidden_count")
            .and_then(|v| v.as_u64())
            .unwrap_or(0) as usize
    } else {
        items.len()
    };
    let mut kept = serde_json::Map::new();
    for key in ["enabled", "recording", "waiting", "encrypted", "ok"] {
        if let Some(v) = obj.get(key).and_then(|v| v.as_bool()) {
            kept.insert(key.to_string(), serde_json::Value::Bool(v));
        }
    }
    for key in ["keep_days", "undo_minutes"] {
        if let Some(v) = obj.get(key).and_then(|v| v.as_i64()) {
            kept.insert(key.to_string(), serde_json::Value::Number(v.into()));
        }
    }
    kept.insert(
        "conversations".to_string(),
        serde_json::Value::Array(Vec::new()),
    );
    kept.insert("hidden".to_string(), serde_json::Value::Bool(true));
    kept.insert("hidden_count".to_string(), serde_json::Value::from(count));
    serde_json::Value::Object(kept)
}

// ---------------------------------------------------------------------------
// Chat tags (docs/CHAT-TAGS-DESIGN.md section 10)
// ---------------------------------------------------------------------------

/// A tag name as the PC takes it: trimmed, 1-24 characters.
fn checked_tag_name(name: &str) -> Result<String, String> {
    let name = name.trim();
    let n = name.chars().count();
    if n == 0 || n > TAG_NAME_MAX || name.chars().any(|c| c.is_control()) {
        return Err("A tag name needs 1 to 24 letters or numbers.".to_string());
    }
    Ok(name.to_string())
}

fn checked_tag_colour(colour: i64) -> Result<i64, String> {
    if (0..TAG_COLOURS).contains(&colour) {
        Ok(colour)
    } else {
        Err("That colour is not one of the eight.".to_string())
    }
}

fn checked_tag_icon(icon: &str) -> Result<&str, String> {
    if TAG_ICONS.contains(&icon) {
        Ok(icon)
    } else {
        Err("That icon is not on the list.".to_string())
    }
}

fn checked_tag_id(id: Option<i64>) -> Result<i64, String> {
    match id {
        Some(n) if n > 0 => Ok(n),
        _ => Err("That is not a tag this PC keeps.".to_string()),
    }
}

/// The body for `POST /api/history/tags`: one `op` with exactly its own
/// fields, checked here so nothing else can ride along. `before` matters
/// only for `move` (`null` puts the tag last).
pub(crate) fn tags_body(
    op: &str,
    id: Option<i64>,
    name: Option<&str>,
    colour: Option<i64>,
    icon: Option<&str>,
    before: Option<i64>,
) -> Result<serde_json::Value, String> {
    let mut body = serde_json::Map::new();
    body.insert("op".into(), serde_json::json!(op));
    match op {
        "add" => {
            body.insert(
                "name".into(),
                serde_json::json!(checked_tag_name(name.unwrap_or(""))?),
            );
            if let Some(c) = colour {
                body.insert("colour".into(), serde_json::json!(checked_tag_colour(c)?));
            }
            if let Some(i) = icon {
                body.insert("icon".into(), serde_json::json!(checked_tag_icon(i)?));
            }
        }
        "rename" => {
            body.insert("id".into(), serde_json::json!(checked_tag_id(id)?));
            body.insert(
                "name".into(),
                serde_json::json!(checked_tag_name(name.unwrap_or(""))?),
            );
        }
        "style" => {
            body.insert("id".into(), serde_json::json!(checked_tag_id(id)?));
            if colour.is_none() && icon.is_none() {
                return Err("Pick a colour or an icon to change.".to_string());
            }
            if let Some(c) = colour {
                body.insert("colour".into(), serde_json::json!(checked_tag_colour(c)?));
            }
            if let Some(i) = icon {
                body.insert("icon".into(), serde_json::json!(checked_tag_icon(i)?));
            }
        }
        "move" => {
            body.insert("id".into(), serde_json::json!(checked_tag_id(id)?));
            body.insert(
                "before".into(),
                match before {
                    None => serde_json::Value::Null,
                    Some(b) => serde_json::json!(checked_tag_id(Some(b))?),
                },
            );
        }
        "delete" => {
            body.insert("id".into(), serde_json::json!(checked_tag_id(id)?));
        }
        other => return Err(format!("{other:?} is not something tags can do")),
    }
    Ok(serde_json::Value::Object(body))
}

/// The body for `POST /api/history/tag`: file one chat under a tag, or
/// (`None`) take its tag off.
pub(crate) fn tag_chat_body(id: &str, tag_id: Option<i64>) -> Result<serde_json::Value, String> {
    let id = checked_id(id)?;
    let tag_id = match tag_id {
        None => serde_json::Value::Null,
        Some(n) => serde_json::json!(checked_tag_id(Some(n))?),
    };
    Ok(serde_json::json!({ "id": id, "tag_id": tag_id }))
}

/// The body for `POST /api/conversations/clear`: the id and nothing else.
///
/// ONE builder for BOTH surfaces - the Brain's History tab and the HUD's
/// History sidebar both reach the same route through it (the HUD's own
/// [`hud_act_body`] calls it), so "delete one chat" cannot come to mean two
/// different requests in the two windows.
pub(crate) fn delete_body(id: &str) -> Result<serde_json::Value, String> {
    Ok(serde_json::json!({ "id": checked_id(id)? }))
}

/// The most facts one delete may forget - the most the list beside it can
/// offer (jarvis_memory.py `CONVERSATION_FACTS_MAX`).
const FORGET_MAX: usize = 50;

/// [`delete_body`] with the facts ticked beside the delete (section 184.6).
/// None ticked is the plain delete, byte for byte. The PC checks each id
/// again: only a fact that chat taught is taken, and the card names them.
pub(crate) fn delete_and_forget_body(
    id: &str,
    forget: &[i64],
) -> Result<serde_json::Value, String> {
    let mut body = delete_body(id)?;
    if forget.is_empty() {
        return Ok(body);
    }
    if forget.len() > FORGET_MAX || forget.iter().any(|f| *f <= 0) {
        return Err("Those are not facts this chat taught, so nothing was sent.".to_string());
    }
    body["forget"] = serde_json::json!(forget);
    Ok(body)
}

/// [`chat_delete_state`]'s reading. A PC without the question (an older one
/// answers 404 or 405), or an answer that cannot be read, is "cannot say" -
/// never "deleted".
pub(crate) fn delete_state_answer(status: u16, body: &str) -> serde_json::Value {
    if (200..300).contains(&status) {
        if let Some(v) = parsed(body).filter(|v| v.get("deleted").is_some_and(|d| d.is_boolean())) {
            return v;
        }
    }
    serde_json::json!({ "available": false })
}

/// The body for `POST /api/history/archive`: the id and one flag - true puts
/// the chat away, false brings it back (JARVIS-API.md section 18, "Chat
/// history", the archived list; the owner's ask of 2026-10-29).
///
/// ONE builder for BOTH surfaces - the Brain's History tab and the HUD's
/// History sidebar both reach this route through it (the HUD's own
/// [`hud_act_body`] calls it) - so "archived" cannot come to mean two
/// different requests in the two windows, exactly like [`delete_body`]. It is
/// reversible and raises no card; deleting keeps its confirm.
pub(crate) fn archive_body(id: &str, archived: bool) -> Result<serde_json::Value, String> {
    Ok(serde_json::json!({ "id": checked_id(id)?, "archived": archived }))
}

/// The `error` codes the PC's fork route answers with (JARVIS-API section
/// 110.1). The page turns each into one plain sentence.
pub(crate) const FORK_ERROR_CODES: [&str; 3] = ["bad_request", "not_found", "not_forkable"];

/// What a fork is refused with while the private lists are hidden: an
/// opened chat is hidden already, so nothing is forked from it.
pub(crate) const FORK_STILL_HIDDEN: &str = "Your chat history is hidden. Press Show on \
     the Brain's History tab and confirm it is you with Windows Hello first.";

/// What a backend without "Fork from here" is told to do about it.
pub(crate) const FORK_UPDATE: &str = "This PC's Atlas cannot fork a chat yet. \
     Update the backend by running apply-patches.ps1, then open this again.";

/// The body for `POST /api/history/fork`: exactly `id` and `upto` (the
/// `idx` of a turn of the opened chat), nothing else.
pub(crate) fn fork_body(id: &str, upto: i64) -> Result<serde_json::Value, String> {
    let id = checked_id(id)?;
    if !(0..=1_000_000).contains(&upto) {
        return Err("Choose a message in this chat to fork from.".to_string());
    }
    Ok(serde_json::json!({ "id": id, "upto": upto }))
}

/// The reading of `POST /api/history/fork`. A 2xx with `ok: true` is
/// reduced to `ok`, `id`, `title`, `turns`, `tag_id`; a refusal the PC
/// classified comes back as `Ok` with `ok: false`, `error` and `message`
/// only; a backend with no route is [`FORK_UPDATE`].
pub(crate) fn fork_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        let v = parsed(body)
            .filter(|v| v.get("ok").and_then(|o| o.as_bool()) == Some(true))
            .ok_or_else(|| UNREADABLE.to_string())?;
        let id = v
            .get("id")
            .and_then(|i| i.as_str())
            .filter(|i| commands::valid_conversation_id(i))
            .ok_or_else(|| UNREADABLE.to_string())?;
        return Ok(serde_json::json!({
            "ok": true,
            "id": id,
            "title": v.get("title").and_then(|t| t.as_str()).unwrap_or(""),
            "turns": v.get("turns").and_then(|t| t.as_u64()).unwrap_or(0),
            "tag_id": v.get("tag_id").filter(|t| t.is_u64()).cloned()
                .unwrap_or(serde_json::Value::Null),
        }));
    }
    if let Some(v) = parsed(body).filter(|v| {
        v.get("ok").and_then(|o| o.as_bool()) == Some(false)
            && v.get("error")
                .and_then(|e| e.as_str())
                .is_some_and(|c| FORK_ERROR_CODES.contains(&c))
    }) {
        let mut out = serde_json::Map::new();
        out.insert("ok".into(), serde_json::json!(false));
        out.insert("error".into(), v["error"].clone());
        if let Some(m) = v.get("message").and_then(|m| m.as_str()) {
            out.insert("message".into(), serde_json::json!(m));
        }
        return Ok(serde_json::Value::Object(out));
    }
    if status == 404 || status == 501 {
        return Err(FORK_UPDATE.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

/// The `error` codes the PC's "New section here" route answers with
/// (JARVIS-API section 106.1). The page turns each into one plain sentence.
pub(crate) const MARK_ERROR_CODES: [&str; 4] =
    ["bad_request", "not_found", "not_markable", "too_many_marks"];

/// What a section break is refused with while the private lists are hidden:
/// an opened chat is hidden already, so nothing in it is marked.
pub(crate) const MARK_STILL_HIDDEN: &str = "Your chat history is hidden. Press Show on \
     the Brain's History tab and confirm it is you with Windows Hello first.";

/// What a backend without section breaks is told to do about it.
pub(crate) const MARK_UPDATE: &str = "This PC's Atlas cannot save section breaks yet. \
     Update the backend by running apply-patches.ps1, then open this again.";

/// The body for `POST /api/history/mark`: exactly `id`, `idx` (the `idx` of a
/// turn of the opened chat; the divider sits above it) and `on`.
pub(crate) fn mark_body(id: &str, idx: i64, on: bool) -> Result<serde_json::Value, String> {
    let id = checked_id(id)?;
    if !(0..=1_000_000).contains(&idx) {
        return Err("Choose one of your messages in this chat.".to_string());
    }
    Ok(serde_json::json!({ "id": id, "idx": idx, "on": on }))
}

/// The reading of `POST /api/history/mark`. A 2xx with `ok: true` is reduced
/// to `ok`, `id`, `idx`, `on`, `marks`; a refusal the PC classified comes
/// back as `Ok` with `ok: false`, `error`, `message` and (for `not_markable`)
/// `mark_why` only; a backend with no route is [`MARK_UPDATE`].
pub(crate) fn mark_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        let v = parsed(body)
            .filter(|v| v.get("ok").and_then(|o| o.as_bool()) == Some(true))
            .ok_or_else(|| UNREADABLE.to_string())?;
        let marks: Vec<i64> = v
            .get("marks")
            .and_then(|m| m.as_array())
            .map(|a| a.iter().filter_map(|n| n.as_i64()).collect())
            .ok_or_else(|| UNREADABLE.to_string())?;
        return Ok(serde_json::json!({
            "ok": true,
            "id": v.get("id").and_then(|i| i.as_str()).unwrap_or(""),
            "idx": v.get("idx").and_then(|i| i.as_i64()).unwrap_or(-1),
            "on": v.get("on").and_then(|o| o.as_bool()).unwrap_or(false),
            "marks": marks,
        }));
    }
    if let Some(v) = parsed(body).filter(|v| {
        v.get("ok").and_then(|o| o.as_bool()) == Some(false)
            && v.get("error")
                .and_then(|e| e.as_str())
                .is_some_and(|c| MARK_ERROR_CODES.contains(&c))
    }) {
        let mut out = serde_json::Map::new();
        out.insert("ok".into(), serde_json::json!(false));
        out.insert("error".into(), v["error"].clone());
        for key in ["message", "mark_why"] {
            if let Some(m) = v.get(key).and_then(|m| m.as_str()) {
                out.insert(key.into(), serde_json::json!(m));
            }
        }
        return Ok(serde_json::Value::Object(out));
    }
    if status == 404 || status == 501 {
        return Err(MARK_UPDATE.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

/// The `error` codes the PC's suggest-tags switch answers with (JARVIS-API
/// section 104.1).
pub(crate) const SUGGEST_ERROR_CODES: [&str; 3] = ["bad_request", "no_local_model", "no_tags"];

/// What a backend without overnight suggestions is told to do about it.
pub(crate) const SUGGEST_UPDATE: &str = "This PC's Atlas cannot suggest tags yet. \
     Update the backend by running apply-patches.ps1, then open this again.";

/// The reading of `GET` or `POST /api/history/tags/suggest`. A 2xx with
/// `ok: true` is reduced to the fields the page uses (`enabled`,
/// `paused`, `waiting`, `last_day`, `pending`); a refusal the PC classified
/// comes back as `Ok` with `ok: false`, `error` and `message`; a backend with
/// no route reads as `{"available": false}` (the row is then left out) for a
/// GET and is [`SUGGEST_UPDATE`] for a switch.
pub(crate) fn suggest_answer(
    status: u16,
    body: &str,
    is_write: bool,
) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        let v = parsed(body)
            .filter(|v| v.get("ok").and_then(|o| o.as_bool()) == Some(true))
            .ok_or_else(|| UNREADABLE.to_string())?;
        let mut out = serde_json::Map::new();
        out.insert("ok".into(), serde_json::json!(true));
        for key in ["enabled", "paused", "pending"] {
            if let Some(b) = v.get(key).and_then(|b| b.as_bool()) {
                out.insert(key.into(), serde_json::json!(b));
            }
        }
        if let Some(n) = v.get("waiting").and_then(|n| n.as_u64()) {
            out.insert("waiting".into(), serde_json::json!(n));
        }
        if let Some(d) = v.get("last_day").and_then(|d| d.as_str()) {
            out.insert("last_day".into(), serde_json::json!(d));
        }
        return Ok(serde_json::Value::Object(out));
    }
    if let Some(v) = parsed(body).filter(|v| {
        v.get("ok").and_then(|o| o.as_bool()) == Some(false)
            && v.get("error")
                .and_then(|e| e.as_str())
                .is_some_and(|c| SUGGEST_ERROR_CODES.contains(&c))
    }) {
        let mut out = serde_json::Map::new();
        out.insert("ok".into(), serde_json::json!(false));
        out.insert("error".into(), v["error"].clone());
        if let Some(m) = v.get("message").and_then(|m| m.as_str()) {
            out.insert("message".into(), serde_json::json!(m));
        }
        return Ok(serde_json::Value::Object(out));
    }
    if status == 404 || status == 501 {
        if is_write {
            return Err(SUGGEST_UPDATE.to_string());
        }
        return Ok(serde_json::json!({ "ok": true, "available": false }));
    }
    Err(commands::backend_refusal(status, body))
}

/// A refusal the PC classified: `{"ok": false, "error": <one of the known
/// codes>, ...}`. Passed on intact so the page can say one plain sentence
/// per code; an `error` that is not a known code is not treated as one.
fn tag_refusal(body: &str) -> Option<serde_json::Value> {
    let v = parsed(body)?;
    if v.get("ok").and_then(|o| o.as_bool()) != Some(false) {
        return None;
    }
    let code = v.get("error").and_then(|e| e.as_str())?;
    TAG_ERROR_CODES.contains(&code).then_some(v)
}

/// [`brain_history_tags`]'s reading of `GET /api/history/tags`: the PC's
/// `{"ok": true, "tags": [...], "untagged": n}`. A backend without the route
/// (404, 501) is `{"available": false, "why": TAGS_UPDATE}`, not an error.
pub(crate) fn tags_read_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get("tags").is_some_and(|t| t.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 || status == 501 {
        return Ok(serde_json::json!({ "available": false, "why": TAGS_UPDATE }));
    }
    Err(commands::backend_refusal(status, body))
}

/// The reading of a tag write (`POST /api/history/tags` or `/tag`). A 2xx
/// with `ok: true` is passed on; a refusal the PC classified comes back as
/// `Ok` with `ok: false` intact; a backend with no route is [`TAGS_UPDATE`].
pub(crate) fn tag_write_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get("ok").and_then(|o| o.as_bool()) == Some(true))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if let Some(v) = tag_refusal(body) {
        return Ok(v);
    }
    if status == 404 || status == 501 {
        return Err(TAGS_UPDATE.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

/// The tag read with the names taken out, for while the private lists are
/// hidden: only each tag's id, place and how many chats it holds stay
/// (counts only). Colour and icon go too, so a tag is nothing but a number.
pub(crate) fn redact_tags(mut v: serde_json::Value) -> serde_json::Value {
    if let Some(obj) = v.as_object_mut() {
        if let Some(serde_json::Value::Array(tags)) = obj.get_mut("tags") {
            for t in tags.iter_mut() {
                let kept = serde_json::json!({
                    "id": t.get("id").cloned().unwrap_or(serde_json::Value::Null),
                    "order": t.get("order").cloned().unwrap_or(serde_json::Value::Null),
                    "count": t.get("count").cloned().unwrap_or(serde_json::json!(0)),
                });
                *t = kept;
            }
        }
        obj.insert("hidden".into(), serde_json::json!(true));
    }
    v
}

// ---------------------------------------------------------------------------
// The commands
// ---------------------------------------------------------------------------

async fn get(app: &AppHandle, path: &str) -> Result<(u16, String), String> {
    let base = commands::jarvis_base(app);
    let response = commands::jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{path}"))
        .headers(commands::jarvis_headers(app)?)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    Ok((status, response.text().await.unwrap_or_default()))
}

async fn post(
    app: &AppHandle,
    path: &str,
    body: serde_json::Value,
) -> Result<(u16, String), String> {
    let base = commands::jarvis_base(app);
    let response = commands::jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{path}"))
        .headers(commands::jarvis_headers(app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    Ok((status, response.text().await.unwrap_or_default()))
}

/// One page of conversations, newest first. `before`: the `updated` of the
/// oldest one already shown, for "Load older". `archived`: true shows the
/// archived chats only (the PC's own `archived=1`), false or absent the live
/// list. Reads only.
#[tauri::command]
pub async fn brain_history_list(
    app: AppHandle,
    before: Option<f64>,
    limit: Option<u32>,
    kind: Option<String>,
    tag: Option<String>,
    archived: Option<bool>,
) -> Result<serde_json::Value, String> {
    let path = list_path_tagged(
        limit,
        before,
        kind.as_deref(),
        tag.as_deref(),
        archived == Some(true),
    )?;
    let (status, body) = get(&app, &path).await?;
    let answer = list_answer(status, &body)?;
    Ok(if crate::lock::private_hidden(&app) {
        redact_list(answer)
    } else {
        answer
    })
}

/// One conversation's transcript, read-only. Refused while the private
/// lists are hidden.
#[tauri::command]
pub async fn brain_history_open(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    let id = checked_id(&id)?;
    if crate::lock::private_hidden(&app) {
        return Err(HISTORY_STILL_HIDDEN.to_string());
    }
    let (status, body) = get(&app, &format!("/api/history/conversation?id={id}")).await?;
    conversation_answer(status, &body)
}

/// "Continue this chat", from the Brain's History (the owner's decision,
/// 2026-09-28): brings up the Atlas bar and tells it which conversation to
/// carry on - the id only, never a word. The bar reads it itself
/// ([`chat_continue_open`]). Refused while the private lists are hidden,
/// like opening one. Not held on a stale link: it changes nothing on the
/// PC; the next question is held there as any question is.
#[tauri::command]
pub async fn brain_continue_chat(
    app: AppHandle,
    id: String,
    reply: Option<String>,
) -> Result<(), String> {
    let id = checked_id(&id)?.to_string();
    if crate::lock::private_hidden(&app) {
        return Err(HISTORY_STILL_HIDDEN.to_string());
    }
    crate::windows::show_quickbar(&app)?;
    // "Needs input" (2026-12-21): the owner answered Atlas's question from the
    // list. The words are plain typed words, at most a short line; the bar
    // carries the chat on and sends them as if typed. Nothing is approved.
    match reply.map(|r| r.trim().chars().take(REPLY_MAX_CHARS).collect::<String>()) {
        Some(words) if !words.is_empty() => crate::emit_quickbar(
            &app,
            CONTINUE_REPLY_EVENT,
            Some(serde_json::json!({ "id": id, "reply": words }).to_string()),
        ),
        _ => crate::emit_quickbar(&app, CONTINUE_EVENT, Some(id)),
    }
    Ok(())
}

/// The Atlas bar's one read of History: a conversation it may carry on
/// ("Continue this chat", or "Move it here" in Atlas Live) - a chat or a
/// Live session, never a support, chatbot or comparison record. Refused
/// while the private lists are hidden, like opening one in the Brain.
#[tauri::command]
pub async fn chat_continue_open(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    let id = checked_id(&id)?;
    if crate::lock::private_hidden(&app) {
        return Err(HISTORY_STILL_HIDDEN.to_string());
    }
    let (status, body) = get(&app, &format!("/api/history/conversation?id={id}")).await?;
    continue_answer(status, &body)
}

/// Are the private lists hidden right now ("Hide memory lists and chat
/// history")? The Atlas bar asks before it draws the folded thread of
/// earlier answers (the owner's decision, 2026-09-28, after the second chat
/// audit: the thread hides with the rest of the chat history; the answer on
/// screen, being asked about right now, does not). Nothing is read from the
/// PC and nothing is returned but yes or no.
#[tauri::command]
pub async fn chat_thread_hidden(app: AppHandle) -> bool {
    crate::lock::private_hidden(&app)
}

/// [`brain_fact_chat`]'s reading: the PC's `{"id", "conversation": null |
/// {...}}`, or - from a PC without the route (404, 501) - `{"available":
/// false}`, and "Erase the words" then asks as it did before, without
/// naming a chat.
pub(crate) fn fact_chat_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get("conversation").is_some())
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 && body.contains("no fact") {
        return Err("That fact is no longer on this PC.".to_string());
    }
    if status == 404 || status == 501 {
        return Ok(serde_json::json!({ "available": false }));
    }
    Err(commands::backend_refusal(status, body))
}

/// While the private lists are hidden, the chat's title is taken out (that
/// there is one stays, so the question still says a chat will go too).
pub(crate) fn redact_fact_chat(mut v: serde_json::Value) -> serde_json::Value {
    if let Some(conv) = v.get_mut("conversation").and_then(|c| c.as_object_mut()) {
        conv.remove("title");
        conv.insert("hidden".into(), serde_json::json!(true));
    }
    v
}

/// "Which chat did this fact come from?" (the chat audit, 2026-09-28): for
/// "Erase the words"'s "Also delete the chat it came from", which names that
/// chat before asking. A read (`GET /api/memory/fact-chat?id=`); it deletes
/// nothing.
#[tauri::command]
pub async fn brain_fact_chat(app: AppHandle, id: i64) -> Result<serde_json::Value, String> {
    if id <= 0 {
        return Err("That is not a fact this PC keeps.".to_string());
    }
    let (status, body) = get(&app, &format!("/api/memory/fact-chat?id={id}")).await?;
    let out = fact_chat_answer(status, &body)?;
    Ok(if crate::lock::private_hidden(&app) {
        redact_fact_chat(out)
    } else {
        out
    })
}

/// "Search what was said" (JARVIS-API.md section 71): the kept
/// conversations whose words hold every search word, each with a short
/// snippet. A read. The PC opens each kept turn in memory for this one
/// search and keeps no index and no record of the words; this command
/// keeps none either, and nothing here reaches the AI model.
///
/// Refused while the private lists are hidden, like opening a transcript:
/// a snippet is what was said.
#[tauri::command]
pub async fn brain_history_search(
    app: AppHandle,
    query: String,
    limit: Option<u32>,
    kind: Option<String>,
) -> Result<serde_json::Value, String> {
    let path = search_path(&query, limit, kind.as_deref())?;
    if crate::lock::private_hidden(&app) {
        return Err(SEARCH_STILL_HIDDEN.to_string());
    }
    let (status, body) = get(&app, &path).await?;
    search_answer(status, &body)
}

/// The owner's tags with how many chats each holds (`GET /api/history/tags`).
/// A read. While the private lists are hidden the names are taken out here,
/// in Rust, and only the counts come back.
#[tauri::command]
pub async fn brain_history_tags(app: AppHandle) -> Result<serde_json::Value, String> {
    let (status, body) = get(&app, "/api/history/tags").await?;
    let answer = tags_read_answer(status, &body)?;
    Ok(if crate::lock::private_hidden(&app) {
        redact_tags(answer)
    } else {
        answer
    })
}

/// Adds, renames, restyles, moves or deletes ONE tag (`POST
/// /api/history/tags`). No approval card: it is the owner's own tidying and
/// nothing leaves the PC. Refused while the private lists are hidden (the
/// names are the owner's words) and held while the event stream is stale
/// (rule 4). Deleting makes the tag's chats untagged; the page asks first.
#[tauri::command]
pub async fn brain_history_tags_edit(
    app: AppHandle,
    op: String,
    id: Option<i64>,
    name: Option<String>,
    colour: Option<i64>,
    icon: Option<String>,
    before: Option<i64>,
) -> Result<serde_json::Value, String> {
    let body = tags_body(&op, id, name.as_deref(), colour, icon.as_deref(), before)?;
    if crate::lock::private_hidden(&app) {
        return Err(TAGS_STILL_HIDDEN.to_string());
    }
    require_link_live(&app)?;
    let (status, text) = post(&app, "/api/history/tags", body).await?;
    tag_write_answer(status, &text)
}

/// Files ONE chat under a tag, or (`tag_id` empty) takes its tag off
/// (`POST /api/history/tag`). No card. Refused while the private lists are
/// hidden and held while the event stream is stale.
#[tauri::command]
pub async fn brain_history_tag(
    app: AppHandle,
    id: String,
    tag_id: Option<i64>,
) -> Result<serde_json::Value, String> {
    let body = tag_chat_body(&id, tag_id)?;
    if crate::lock::private_hidden(&app) {
        return Err(TAGS_STILL_HIDDEN.to_string());
    }
    require_link_live(&app)?;
    let (status, text) = post(&app, "/api/history/tag", body).await?;
    tag_write_answer(status, &text)
}

/// "Fork from here" (`POST /api/history/fork`, JARVIS-API section 110):
/// copies the first turns of ONE kept chat, up to the turn numbered `upto`,
/// into a new chat. No card: the owner's own kept words, nothing leaves the
/// PC. Refused while the private lists are hidden and held while the event
/// stream is stale (rule 4).
#[tauri::command]
pub async fn brain_history_fork(
    app: AppHandle,
    id: String,
    upto: i64,
) -> Result<serde_json::Value, String> {
    let body = fork_body(&id, upto)?;
    if crate::lock::private_hidden(&app) {
        return Err(FORK_STILL_HIDDEN.to_string());
    }
    require_link_live(&app)?;
    let (status, text) = post(&app, "/api/history/fork", body).await?;
    let mut answer = fork_answer(status, &text)?;
    // The lock may have come on while the request ran: the new title is the
    // owner's words, so it does not leave Rust then.
    if crate::lock::private_hidden(&app) {
        if let Some(o) = answer.as_object_mut() {
            o.remove("title");
        }
    }
    Ok(answer)
}

/// The event the Atlas bar hears an incognito or cloud branch by.
pub(crate) const BRANCH_EVENT: &str = "branch-chat";
/// Longer than any other write: a merge-back summary waits for the model.
const SUMMARY_TIMEOUT: std::time::Duration = std::time::Duration::from_secs(180);

/// The body for `POST /api/conversations/branch` (JARVIS-API section 18.12).
pub(crate) fn branch_body(
    id: &str,
    picks: &[i64],
    mode: &str,
    question: &str,
) -> Result<serde_json::Value, String> {
    let id = checked_id(id)?;
    if picks.is_empty() || picks.iter().any(|p| *p < 0) {
        return Err("Choose the messages to branch from.".to_string());
    }
    if !["normal", "incognito", "cloud"].contains(&mode) {
        return Err("Choose the messages to branch from.".to_string());
    }
    let mut body = serde_json::json!({ "id": id, "picks": picks, "mode": mode });
    if mode == "cloud" {
        body["question"] = serde_json::json!(question);
    }
    Ok(body)
}

/// The reading of the branch, merge-back and undo routes: `ok: true` passes
/// whole, anything else is the PC's own plain sentence.
pub(crate) fn branch_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get("ok").and_then(|o| o.as_bool()) == Some(true))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if let Some(said) = parsed(body)
        .filter(|v| v.get("ok").and_then(|o| o.as_bool()) == Some(false))
        .and_then(|v| {
            v.get("message")
                .and_then(|m| m.as_str())
                .map(str::to_string)
        })
    {
        return Err(said);
    }
    if status == 404 || status == 501 {
        return Err("This PC's Atlas cannot branch chats yet. Update it, then try again.".into());
    }
    Err(commands::backend_refusal(status, body))
}

/// "Branch": picked messages of ONE kept chat into a new chat (normal), or
/// into the Atlas bar as an incognito chat or a cloud draft. Nothing is sent
/// to the cloud from here: the owner sends the draft, and the ordinary "what
/// leaves" card and privacy gates apply. Refused while the private lists are
/// hidden and held while the event stream is stale (rule 4).
#[tauri::command]
pub async fn brain_branch(
    app: AppHandle,
    id: String,
    picks: Vec<i64>,
    mode: String,
    question: Option<String>,
) -> Result<serde_json::Value, String> {
    let body = branch_body(&id, &picks, &mode, question.as_deref().unwrap_or(""))?;
    if crate::lock::private_hidden(&app) {
        return Err(HISTORY_STILL_HIDDEN.to_string());
    }
    require_link_live(&app)?;
    let (status, text) = post(&app, "/api/conversations/branch", body).await?;
    let mut answer = branch_answer(status, &text)?;
    // The lock may have come on while the request ran: no words leave Rust then.
    if crate::lock::private_hidden(&app) {
        return Err(HISTORY_STILL_HIDDEN.to_string());
    }
    if mode == "normal" {
        return Ok(answer);
    }
    crate::windows::show_quickbar(&app)?;
    answer["mode"] = serde_json::json!(mode);
    crate::emit_quickbar(&app, BRANCH_EVENT, Some(answer.to_string()));
    Ok(serde_json::json!({ "ok": true }))
}

/// "Merge back" a branch's new messages (or a short summary of them) into the
/// chat it came from. No card: the owner's own kept words, on this PC.
#[tauri::command]
pub async fn brain_merge_back(
    app: AppHandle,
    id: String,
    summary: bool,
) -> Result<serde_json::Value, String> {
    let id = checked_id(&id)?.to_string();
    if crate::lock::private_hidden(&app) {
        return Err(HISTORY_STILL_HIDDEN.to_string());
    }
    require_link_live(&app)?;
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(SUMMARY_TIMEOUT))?
        .post(format!("{base}/api/conversations/merge_back"))
        .headers(commands::jarvis_headers(&app)?)
        .json(&serde_json::json!({ "id": id, "summary": summary }))
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    branch_answer(status, &response.text().await.unwrap_or_default())
}

/// "Undo merge back".
#[tauri::command]
pub async fn brain_unmerge_back(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    let id = checked_id(&id)?.to_string();
    if crate::lock::private_hidden(&app) {
        return Err(HISTORY_STILL_HIDDEN.to_string());
    }
    require_link_live(&app)?;
    let body = serde_json::json!({ "id": id });
    let (status, text) = post(&app, "/api/conversations/unmerge_back", body).await?;
    branch_answer(status, &text)
}

/// "New section here" (`POST /api/history/mark`, JARVIS-API section 106): a
/// divider above one turn of ONE kept chat, or (`on` false) taking it off.
/// View-only - it reaches no model - and no card. Refused while the private
/// lists are hidden and held while the event stream is stale (rule 4).
#[tauri::command]
pub async fn brain_history_mark(
    app: AppHandle,
    id: String,
    idx: i64,
    on: bool,
) -> Result<serde_json::Value, String> {
    let body = mark_body(&id, idx, on)?;
    if crate::lock::private_hidden(&app) {
        return Err(MARK_STILL_HIDDEN.to_string());
    }
    require_link_live(&app)?;
    let (status, text) = post(&app, "/api/history/mark", body).await?;
    mark_answer(status, &text)
}

/// The "Suggest tags overnight" switch (JARVIS-API section 104.1). With
/// `enabled` empty it is a read (`GET /api/history/tags/suggest`); with a
/// value it is `POST` of exactly `{"enabled": bool}`. Turning it on only
/// raises an approval card on the PC (the answer says `pending`); turning it
/// off is at once. The row holds no chat words, so it is NOT hidden with the
/// private lists. A write is held while the event stream is stale (rule 4).
#[tauri::command]
pub async fn brain_history_tag_suggest(
    app: AppHandle,
    enabled: Option<bool>,
) -> Result<serde_json::Value, String> {
    match enabled {
        None => {
            let (status, body) = get(&app, "/api/history/tags/suggest").await?;
            suggest_answer(status, &body, false)
        }
        Some(on) => {
            require_link_live(&app)?;
            let (status, text) = post(
                &app,
                "/api/history/tags/suggest",
                serde_json::json!({ "enabled": on }),
            )
            .await?;
            suggest_answer(status, &text, true)
        }
    }
}

/// Deletes ONE conversation, and forgets the facts ticked beside it
/// (`forget`, ids of facts that chat taught) - both only after the PC's one
/// approval card. The page asks first. Held while the event stream is stale, like forgetting a fact
/// ([`super::brain_memory_forget`]): it acts on a list read from a link
/// that cannot be confirmed live.
#[tauri::command]
pub async fn brain_history_delete(
    app: AppHandle,
    id: String,
    forget: Option<Vec<i64>>,
) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    let body = delete_and_forget_body(&id, forget.as_deref().unwrap_or_default())?;
    let (status, text) = post(&app, "/api/conversations/clear", body).await?;
    delete_answer(status, &text)
}

/// Was this chat deleted (`GET /api/conversations/clear?id=`)? The Brain asks
/// while its delete waits on the card; the Atlas bar asks about the chat it is
/// in before it carries that chat on. A read: yes or no and two counts, for an
/// id the window already has - no title and no words, so it is answered while
/// the private lists are hidden too.
#[tauri::command]
pub async fn chat_delete_state(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    let id = checked_id(&id)?;
    let (status, body) = get(&app, &format!("{DELETE_STATE_ROUTE}?id={id}")).await?;
    Ok(delete_state_answer(status, &body))
}

/// Puts ONE conversation away, or brings it back (the owner's ask of
/// 2026-10-29: "make sure i can archive and delete chats"). `archived: true`
/// hides it from the live History list and shows it under "Archived";
/// `false` puts it back. It is reversible, so it asks NO question and raises
/// no card - deleting still keeps its confirm.
///
/// It names a chat, so it is answered only while the private lists are shown
/// and the link is live, the same two rules the HUD's own History write
/// keeps (`hud_history_act`, the other surface of [`archive_body`]): a
/// chat's title is the owner's words.
#[tauri::command]
pub async fn brain_history_archive(
    app: AppHandle,
    id: String,
    archived: bool,
) -> Result<serde_json::Value, String> {
    if crate::lock::private_hidden(&app) {
        return Err(HISTORY_STILL_HIDDEN.to_string());
    }
    require_link_live(&app)?;
    let body = archive_body(&id, archived)?;
    let (status, text) = post(&app, "/api/history/archive", body).await?;
    archive_answer(status, &text)
}

/// The HUD's History sidebar and its "Side chat from here" (`fork`, which
/// copies the start of ONE chat into a new one): pin or unpin ONE chat, file ONE chat under a
/// tag, archive or unarchive ONE chat, or delete ONE chat (2026-10-27;
/// JARVIS-API section 18.3; archiving added 2026-10-29).
///
/// It lives here rather than in `hud_proxy.rs` on purpose: these are the
/// History routes the Brain's own tab already uses, with the same bodies
/// ([`hud_act_body`]), the same id check and the same two guards. The HUD
/// page holds no token, so this command is its only door - the page's own
/// POST is refused by `hud_bootstrap.js` before it leaves the window.
///
/// * **Hidden lists are asked FIRST**, like every other History write here:
///   a chat's title is the owner's words, and no route that names a chat is
///   answered while "Hide memory lists" or App lock is on.
/// * **Held on a stale link** (rule 4), before anything is sent.
/// * **No approval card**, and nothing loosened: pinning, filing, archiving
///   and deleting ONE chat are the owner's own tidying, exactly what the
///   Brain's History tab does with the same routes.
#[tauri::command]
#[allow(clippy::too_many_arguments)]
pub async fn hud_history_act(
    app: AppHandle,
    action: String,
    id: String,
    pinned: Option<bool>,
    tag: Option<serde_json::Value>,
    archived: Option<bool>,
    title: Option<String>,
    other: Option<String>,
) -> Result<serde_json::Value, String> {
    // "Side chat from here" (2026-12-26): the same command, checks and words
    // as the Brain's "Fork from here". `other` carries the turn's number.
    if action == "fork" {
        let upto = other
            .as_deref()
            .and_then(|n| n.parse::<i64>().ok())
            .ok_or_else(|| "That answer could not be found, so nothing was sent.".to_string())?;
        return brain_history_fork(app, id, upto).await;
    }
    if crate::lock::private_hidden(&app) {
        return Err(HISTORY_STILL_HIDDEN.to_string());
    }
    require_link_live(&app)?;
    let (path, body) = hud_act_request(
        &action,
        &id,
        pinned,
        tag.as_ref(),
        archived,
        title.as_deref(),
        other.as_deref(),
    )?;
    let (status, text) = post(&app, path, body).await?;
    if path == RENAME_ROUTE || path == MERGE_ROUTE || path == UNMERGE_ROUTE || path == RESTORE_ROUTE
    {
        let mut answer = if path == RENAME_ROUTE {
            rename_answer(status, &text)?
        } else if path == RESTORE_ROUTE {
            restore_answer(status, &text)?
        } else {
            merge_answer(status, &text)?
        };
        // The lock may have come on while the request ran: the titles are the
        // owner's words, so they do not leave Rust then.
        if crate::lock::private_hidden(&app) {
            if let Some(o) = answer.as_object_mut() {
                o.remove("title");
                o.remove("was");
            }
        }
        return Ok(answer);
    }
    if (200..300).contains(&status) {
        return parsed(&text).ok_or_else(|| UNREADABLE.to_string());
    }
    Err(commands::backend_refusal(status, &text))
}

/// The most bytes [`checked_export_name`] accepts: the page builds at most 80
/// characters plus the id and the extension, and 400 bytes leaves room for a
/// multi-byte title without letting a file name grow without bound.
const EXPORT_NAME_MAX: usize = 400;

/// Said when this PC has no Downloads folder to write into.
const DOWNLOADS_NOT_FOUND: &str = "Your Downloads folder was not found, so nothing was saved.";

/// ONE chat's already-read transcript, written as Markdown into the owner's
/// Downloads folder, and the full path said back.
///
/// WHY THE PC WRITES IT. The HUD page has no file access of any kind (no
/// filesystem plugin, no Tauri dialog, and its own POSTs are refused by the
/// bootstrap), so a file the owner asked for can only be written here. That
/// also means the page never chooses a path: it hands ONE bare file name and
/// the Markdown text, and this command writes it inside
/// `app.path().download_dir()` - `%USERPROFILE%\Downloads` on a normal
/// install - and nowhere else. [`checked_export_name`] refuses a name that is
/// not a bare `*.md` file name (no separator, no drive, no `..`, no control
/// character, no Windows device name), so the page cannot aim the write.
///
/// REPEATED EXPORT: never overwrite. The first free name wins - `title.md`,
/// then `title (2).md`, `title (3).md` - so exporting the same chat twice
/// leaves the first file exactly as it was.
///
/// The transcript's words are the page's: it read them through the same
/// `/api/history/conversation` read Open uses, so this command makes no
/// network request at all, adds no route and raises no card. The private
/// lists are asked first, with the same sentence `hud_history_act` uses: a
/// chat's words are the owner's, and no copy of them is written while "Hide
/// memory lists" or App lock is on.
#[tauri::command]
pub fn hud_history_export(
    app: AppHandle,
    name: String,
    markdown: String,
) -> Result<serde_json::Value, String> {
    if crate::lock::private_hidden(&app) {
        return Err(HISTORY_STILL_HIDDEN.to_string());
    }
    let name = checked_export_name(&name)?;
    let dir = export_dir(&app)?;
    let path = next_export_path(&dir, &name, |p| p.exists())?;
    std::fs::write(&path, markdown.as_bytes())
        .map_err(|e| format!("could not save {}: {e}", path.display()))?;
    Ok(serde_json::json!({ "saved": path.display().to_string() }))
}

/// The one folder [`hud_history_export`] may write into: the owner's
/// Downloads folder, never a path the page named.
pub(crate) fn export_dir(app: &AppHandle) -> Result<std::path::PathBuf, String> {
    if let Ok(dir) = app.path().download_dir() {
        if dir.is_dir() {
            return Ok(dir);
        }
    }
    // A PC whose Downloads folder was moved or renamed: the profile's own
    // Downloads is the same place the owner would look, and nothing outside
    // the profile is ever used.
    let home = app
        .path()
        .home_dir()
        .map_err(|_| DOWNLOADS_NOT_FOUND.to_string())?;
    let dir = home.join("Downloads");
    if dir.is_dir() {
        return Ok(dir);
    }
    Err(DOWNLOADS_NOT_FOUND.to_string())
}

/// A bare `*.md` file name, or why the page's name is refused. Pure, so the
/// rule is held by a test without a filesystem or a Tauri app: it accepts
/// exactly what the page builds, and nothing that could name a place outside
/// the one folder the write may use.
pub(crate) fn checked_export_name(name: &str) -> Result<String, String> {
    // No trimming: a name with a space at either edge is not the shape the
    // page builds, and Windows' own file UI strips or refuses it.
    if name.is_empty() || name.len() > EXPORT_NAME_MAX || name.trim() != name {
        return Err("That chat's file name is empty, padded or far too long.".to_string());
    }
    if !name.ends_with(".md") {
        return Err("A chat export must be a Markdown file.".to_string());
    }
    if name.starts_with('.')
        || name.chars().any(|c| {
            c.is_control() || matches!(c, '<' | '>' | ':' | '"' | '/' | '\\' | '|' | '?' | '*')
        })
    {
        return Err("That chat's title has a character a file name cannot have.".to_string());
    }
    let stem = &name[..name.len() - 3];
    if stem.ends_with(' ') || stem.ends_with('.') {
        return Err("That chat's file name ends in a space or a dot.".to_string());
    }
    if is_device_name(stem) {
        return Err("That chat's title is a name Windows reserves for a device.".to_string());
    }
    Ok(name.to_string())
}

/// Is this stem a Windows device name (CON, PRN, AUX, NUL, COM1-9, LPT1-9)?
/// Windows refuses those with or without an extension, so `CON.txt.md` is
/// refused too - the check is on the part before the first dot.
fn is_device_name(stem: &str) -> bool {
    let base = stem
        .split('.')
        .next()
        .unwrap_or(stem)
        .trim()
        .to_ascii_lowercase();
    if matches!(base.as_str(), "con" | "prn" | "aux" | "nul") {
        return true;
    }
    let bytes = base.as_bytes();
    bytes.len() == 4
        && (base.starts_with("com") || base.starts_with("lpt"))
        && bytes[3].is_ascii_digit()
        && bytes[3] != b'0'
}

/// The first free name in `dir` for `name`, numbered rather than overwritten.
/// `taken` is a predicate so the numbering can be held by a test without a
/// disk; the command passes `Path::exists`. After 999 exports it refuses.
pub(crate) fn next_export_path(
    dir: &std::path::Path,
    name: &str,
    taken: impl Fn(&std::path::Path) -> bool,
) -> Result<std::path::PathBuf, String> {
    let first = dir.join(name);
    if !taken(&first) {
        return Ok(first);
    }
    let (stem, ext) = match name.rsplit_once('.') {
        Some((stem, ext)) => (stem, ext),
        None => (name, ""),
    };
    for n in 2..=999u32 {
        let candidate = dir.join(if ext.is_empty() {
            format!("{stem} ({n})")
        } else {
            format!("{stem} ({n}).{ext}")
        });
        if !taken(&candidate) {
            return Ok(candidate);
        }
    }
    Err(
        "There are already 999 exports of that chat in Downloads. Rename or \
         remove one and try again."
            .to_string(),
    )
}

/// Changes ONE chat history setting: `enabled` (the switch) or `keep_days`.
///
/// Turning history ON raises an approval card and is held on a stale link;
/// OFF is immediate and never held. A `keep_days` shorter than before
/// deletes older conversations at once, and it was chosen from a setting
/// this window read, so every keep change is held on a stale link too (the
/// page greys the choice then, the same rule).
#[tauri::command]
pub async fn brain_history_settings(
    app: AppHandle,
    enabled: Option<bool>,
    keep_days: Option<u32>,
) -> Result<serde_json::Value, String> {
    let body = settings_body(enabled, keep_days)?;
    if enabled == Some(true) || keep_days.is_some() {
        require_link_live(&app)?;
    }
    let (status, text) = post(&app, "/api/history/settings", body).await?;
    settings_answer(status, &text)
}

// ---------------------------------------------------------------------------
// Pinned messages (the owner's ask of 2026-12-15; JARVIS-API section 18.8)
// ---------------------------------------------------------------------------
//
// One message of one kept chat, pinned or unpinned, and ONE list of every pin
// from every chat. The PC keeps the pins (`jarvis_chat_log.py`'s
// `message_pins` table), so the phone and this PC show the same list. A pin is
// the owner's own bookmark, undone in one tap, and changes nothing Atlas reads
// or does - so, like pinning a whole chat, it raises NO approval card. It is
// still a write that names a chat, so it keeps the two History guards: refused
// while the private lists are hidden, held on a stale link (rule 4).

/// The `error` codes `POST /api/history/message-pin` classifies.
pub(crate) const MESSAGE_PIN_ERROR_CODES: [&str; 6] = [
    "bad_request",
    "not_found",
    "not_kept",
    "full",
    "locked",
    "unavailable",
];

/// What a backend without pinned messages is told to do about it.
pub(crate) const MESSAGE_PIN_UPDATE: &str = "This PC's Atlas cannot pin messages yet. \
     Update the backend by running apply-patches.ps1, then try again.";

/// How many characters of a message's words are sent to find it - the PC
/// compares no more than this (`MESSAGE_PIN_MATCH` in jarvis_chat_log.py).
pub(crate) const MESSAGE_PIN_TEXT_MAX: usize = 2000;

/// Who said a message, as the PC records it. Nothing else is sent.
const MESSAGE_PIN_ROLES: [&str; 4] = ["user", "assistant", "support", "chatbot"];

/// The body of `POST /api/history/message-pin`: the chat, the yes/no, and the
/// message named EITHER by its turn number (History knows it) OR by its words
/// (the chat on screen knows only those) - never both, never neither.
pub(crate) fn message_pin_body(
    id: &str,
    pinned: bool,
    idx: Option<i64>,
    text: Option<&str>,
    role: Option<&str>,
) -> Result<serde_json::Value, String> {
    let id = checked_id(id)?;
    let mut body = serde_json::Map::new();
    body.insert("id".into(), serde_json::json!(id));
    body.insert("pinned".into(), serde_json::json!(pinned));
    match (idx, text) {
        (Some(n), None) if (0..=1_000_000).contains(&n) => {
            body.insert("idx".into(), serde_json::json!(n));
        }
        (None, Some(words)) if !words.trim().is_empty() => {
            // Spaces squeezed first, as the PC compares them, then cut on a
            // character boundary: the PC then sees exactly the prefix it
            // compares, however much space the page's copy carried.
            let squeezed = words.split_whitespace().collect::<Vec<_>>().join(" ");
            let cut: String = squeezed.chars().take(MESSAGE_PIN_TEXT_MAX).collect();
            body.insert("text".into(), serde_json::json!(cut));
        }
        _ => return Err("Choose one message in this chat.".to_string()),
    }
    if let Some(r) = role {
        if !MESSAGE_PIN_ROLES.contains(&r) {
            return Err("Choose one message in this chat.".to_string());
        }
        body.insert("role".into(), serde_json::json!(r));
    }
    Ok(serde_json::Value::Object(body))
}

/// The reading of `POST /api/history/message-pin`. A 2xx with `ok: true` is
/// reduced to `ok`, `id`, `idx`, `pinned`, `count`; a refusal the PC
/// classified comes back as `Ok` with `ok: false`, `error` and `message`; a
/// backend with no such route is [`MESSAGE_PIN_UPDATE`].
pub(crate) fn message_pin_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        let v = parsed(body)
            .filter(|v| v.get("ok").and_then(|o| o.as_bool()) == Some(true))
            .ok_or_else(|| UNREADABLE.to_string())?;
        return Ok(serde_json::json!({
            "ok": true,
            "id": v.get("id").and_then(|i| i.as_str()).unwrap_or(""),
            "idx": v.get("idx").and_then(|i| i.as_i64()).unwrap_or(-1),
            "pinned": v.get("pinned").and_then(|p| p.as_bool()).unwrap_or(false),
            "count": v.get("count").and_then(|c| c.as_i64()).unwrap_or(0),
        }));
    }
    if let Some(v) = parsed(body).filter(|v| {
        v.get("ok").and_then(|o| o.as_bool()) == Some(false)
            && v.get("error")
                .and_then(|e| e.as_str())
                .is_some_and(|c| MESSAGE_PIN_ERROR_CODES.contains(&c))
    }) {
        return Ok(serde_json::json!({
            "ok": false,
            "error": v["error"].clone(),
            "message": v.get("message").and_then(|m| m.as_str()).unwrap_or(""),
        }));
    }
    if status == 404 || status == 501 {
        return Err(MESSAGE_PIN_UPDATE.to_string());
    }
    Err(commands::backend_refusal(status, body))
}

/// The reading of `GET /api/history/message-pins`: the list as the PC sent it,
/// each row reduced to the fields the page draws. A backend with no such route
/// reads as `{"available": false, "why": MESSAGE_PIN_UPDATE}`.
pub(crate) fn message_pins_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if status == 404 || status == 501 {
        return Ok(serde_json::json!({ "available": false, "why": MESSAGE_PIN_UPDATE }));
    }
    if !(200..300).contains(&status) {
        return Err(commands::backend_refusal(status, body));
    }
    let v = parsed(body).ok_or_else(|| UNREADABLE.to_string())?;
    let rows: Vec<serde_json::Value> = v
        .get("pins")
        .and_then(|p| p.as_array())
        .ok_or_else(|| UNREADABLE.to_string())?
        .iter()
        .filter(|r| r.get("id").and_then(|i| i.as_str()).is_some())
        .map(|r| {
            serde_json::json!({
                "id": r.get("id").and_then(|i| i.as_str()).unwrap_or(""),
                "idx": r.get("idx").and_then(|i| i.as_i64()).unwrap_or(-1),
                "role": r.get("role").and_then(|i| i.as_str()).unwrap_or(""),
                "text": r.get("text").and_then(|i| i.as_str()).unwrap_or(""),
                "title": r.get("title").and_then(|i| i.as_str()).unwrap_or(""),
                "at": r.get("at").and_then(|i| i.as_i64()).unwrap_or(0),
                "pinned_at": r.get("pinned_at").and_then(|i| i.as_i64()).unwrap_or(0),
            })
        })
        .collect();
    Ok(serde_json::json!({
        "available": true,
        "pins": rows,
        "count": v.get("count").and_then(|c| c.as_i64()).unwrap_or(0),
        "cap": v.get("cap").and_then(|c| c.as_i64()).unwrap_or(200),
        "hidden": v.get("hidden").and_then(|h| h.as_bool()).unwrap_or(false),
        "hidden_count": v.get("hidden_count").and_then(|h| h.as_i64()).unwrap_or(0),
        "why_not": v.get("why_not").and_then(|w| w.as_str()).unwrap_or(""),
    }))
}

/// The list with every row taken out (the private lists are hidden): the
/// count stays, the words and the chats' titles do not leave Rust.
pub(crate) fn redact_message_pins(mut list: serde_json::Value) -> serde_json::Value {
    if let Some(obj) = list.as_object_mut() {
        if let Some(serde_json::Value::Array(items)) = obj.get_mut("pins") {
            let count = items.len();
            items.clear();
            obj.insert("hidden".into(), serde_json::json!(true));
            obj.insert("hidden_count".into(), serde_json::json!(count));
        }
    }
    list
}

/// Every pinned message, newest pin first (`GET /api/history/message-pins`).
/// A read. While the private lists are hidden the rows are taken out here, in
/// Rust, and only the count comes back.
#[tauri::command]
pub async fn brain_message_pins(app: AppHandle) -> Result<serde_json::Value, String> {
    let (status, body) = get(&app, "/api/history/message-pins").await?;
    let answer = message_pins_answer(status, &body)?;
    Ok(if crate::lock::private_hidden(&app) {
        redact_message_pins(answer)
    } else {
        answer
    })
}

/// Pin or unpin ONE message of one kept chat, from the Brain's History. No
/// card (the owner's own bookmark, undone in one tap); refused while the
/// private lists are hidden and held on a stale link.
#[tauri::command]
pub async fn brain_message_pin(
    app: AppHandle,
    id: String,
    pinned: bool,
    idx: Option<i64>,
    text: Option<String>,
    role: Option<String>,
) -> Result<serde_json::Value, String> {
    let body = message_pin_body(&id, pinned, idx, text.as_deref(), role.as_deref())?;
    if crate::lock::private_hidden(&app) {
        return Err(HISTORY_STILL_HIDDEN.to_string());
    }
    require_link_live(&app)?;
    let (status, text) = post(&app, "/api/history/message-pin", body).await?;
    message_pin_answer(status, &text)
}

/// The HUD's answer menu: pin or unpin THE ANSWER ON SCREEN, named by its
/// words (the page does not know the PC's turn number). Always an Atlas
/// answer (`role: "assistant"`), never a turn number, never another chat's
/// message by number - the narrowest form of [`brain_message_pin`]. The page
/// holds no token, so this command is its only door; the same two guards.
#[tauri::command]
pub async fn hud_message_pin(
    app: AppHandle,
    id: String,
    pinned: bool,
    text: String,
) -> Result<serde_json::Value, String> {
    let body = message_pin_body(&id, pinned, None, Some(&text), Some("assistant"))?;
    if crate::lock::private_hidden(&app) {
        return Err(HISTORY_STILL_HIDDEN.to_string());
    }
    require_link_live(&app)?;
    let (status, text) = post(&app, "/api/history/message-pin", body).await?;
    message_pin_answer(status, &text)
}

#[cfg(test)]
mod tests {
    use super::*;

    // ---- pinned messages (JARVIS-API section 18.8) ----

    #[test]
    fn a_message_pin_names_the_message_one_way_only() {
        let by_idx = message_pin_body("conv-0001-aaaa", true, Some(3), None, None).unwrap();
        assert_eq!(
            by_idx,
            serde_json::json!({"id": "conv-0001-aaaa", "pinned": true, "idx": 3})
        );
        let by_words = message_pin_body(
            "conv-0001-aaaa",
            false,
            None,
            Some("Hi."),
            Some("assistant"),
        )
        .unwrap();
        assert_eq!(
            by_words,
            serde_json::json!({"id": "conv-0001-aaaa", "pinned": false, "text": "Hi.", "role": "assistant"})
        );
        // Space is squeezed before the cut, as the PC compares words.
        let spaced =
            message_pin_body("conv-0001-aaaa", true, None, Some("  a\n\n b  "), None).unwrap();
        assert_eq!(spaced["text"], "a b");
        let long = "x ".repeat(3000);
        let cut = message_pin_body("conv-0001-aaaa", true, None, Some(&long), None).unwrap();
        assert_eq!(
            cut["text"].as_str().unwrap().chars().count(),
            MESSAGE_PIN_TEXT_MAX
        );
        // Both, neither, blank words, a bad number, a bad role, a bad id.
        assert!(message_pin_body("conv-0001-aaaa", true, Some(1), Some("x"), None).is_err());
        assert!(message_pin_body("conv-0001-aaaa", true, None, None, None).is_err());
        assert!(message_pin_body("conv-0001-aaaa", true, None, Some("  "), None).is_err());
        assert!(message_pin_body("conv-0001-aaaa", true, Some(-1), None, None).is_err());
        assert!(message_pin_body("conv-0001-aaaa", true, Some(1), None, Some("system")).is_err());
        assert!(message_pin_body("x", true, Some(1), None, None).is_err());
    }

    #[test]
    fn a_long_message_is_cut_on_a_character_boundary() {
        let long = "é".repeat(MESSAGE_PIN_TEXT_MAX + 50);
        let body = message_pin_body("conv-0001-aaaa", true, None, Some(&long), None).unwrap();
        assert_eq!(
            body["text"].as_str().unwrap().chars().count(),
            MESSAGE_PIN_TEXT_MAX
        );
    }

    #[test]
    fn the_message_pin_answers_are_read_plainly() {
        let ok = message_pin_answer(
            200,
            r#"{"ok":true,"id":"conv-0001-aaaa","idx":4,"pinned":true,"count":7,"role":"user"}"#,
        )
        .unwrap();
        assert_eq!(ok["idx"], 4);
        assert_eq!(ok["count"], 7);
        let refused = message_pin_answer(
            404,
            r#"{"ok":false,"error":"not_kept","message":"That message is not kept."}"#,
        )
        .unwrap();
        assert_eq!(refused["error"], "not_kept");
        assert_eq!(refused["message"], "That message is not kept.");
        assert_eq!(
            message_pin_answer(404, r#"{"error":"no such route"}"#).unwrap_err(),
            MESSAGE_PIN_UPDATE
        );
        let list = message_pins_answer(
            200,
            r#"{"ok":true,"pins":[{"id":"conv-0001-aaaa","idx":1,"role":"assistant","text":"Hi","title":"t","at":5,"pinned_at":9}],"count":1,"cap":200}"#,
        )
        .unwrap();
        assert_eq!(list["pins"][0]["text"], "Hi");
        let hidden = redact_message_pins(list);
        assert_eq!(hidden["pins"], serde_json::json!([]));
        assert_eq!(hidden["hidden_count"], 1);
        assert_eq!(message_pins_answer(404, "").unwrap()["available"], false);
    }

    #[test]
    fn an_export_name_is_one_bare_markdown_file_name() {
        // Exactly what the page's exportFileName builds: a title, the chat's
        // short id, and ".md".
        let good = "Standup notes (c1e740b1).md";
        assert_eq!(checked_export_name(good).unwrap(), good);
        assert!(checked_export_name("Chat (2) (abc).md").is_ok());
        for bad in [
            "",
            "   ",
            "chat",
            "chat.txt",
            "chat.md ",
            " chat.md",
            ".md",
            ".hidden.md",
            "a/b.md",
            "a\\b.md",
            "C:chat.md",
            "..\\chat.md",
            "chat?.md",
            "chat*.md",
            "chat.md\t",
            "chat .md",
            "chat..md",
            "CON.md",
            "con.md",
            "LPT1.md",
            "COM9.md",
            "NUL.txt.md",
        ] {
            assert!(
                checked_export_name(bad).is_err(),
                "{bad:?} was accepted as a file name"
            );
        }
        // A name of only reserved words is fine once it is not exactly one.
        assert!(checked_export_name("CONSOLE.md").is_ok());
        assert!(checked_export_name("COM10.md").is_ok());
    }

    #[test]
    fn a_repeated_export_gets_a_numbered_name_and_never_overwrites() {
        let dir = std::path::Path::new("downloads");
        let name = "Standup notes (c1e740b1).md";
        let mut taken: Vec<std::path::PathBuf> = Vec::new();
        let first = next_export_path(dir, name, |p| taken.iter().any(|t| t == p)).unwrap();
        assert_eq!(first, dir.join(name));
        taken.push(first);
        let second = next_export_path(dir, name, |p| taken.iter().any(|t| t == p)).unwrap();
        assert_eq!(second, dir.join("Standup notes (c1e740b1) (2).md"));
        taken.push(second);
        let third = next_export_path(dir, name, |p| taken.iter().any(|t| t == p)).unwrap();
        assert_eq!(third, dir.join("Standup notes (c1e740b1) (3).md"));
        // Every name taken: a refusal, never the first name back.
        assert!(next_export_path(dir, name, |_| true).is_err());
    }

    #[test]
    fn every_export_name_stays_a_child_of_the_downloads_folder() {
        // The check refuses the separators outright, and the numbering joins
        // the name to the one folder - so no accepted name can climb out.
        for bad in [
            "..\\x.md",
            "../x.md",
            "a/b.md",
            "C:x.md",
            "\\\\server\\x.md",
        ] {
            assert!(checked_export_name(bad).is_err(), "{bad:?}");
        }
        let dir = std::path::Path::new("downloads");
        let path = next_export_path(dir, "Chat (abc).md", |_| false).unwrap();
        assert_eq!(path.parent(), Some(dir));
    }

    #[test]
    fn a_page_is_asked_for_within_the_servers_limits() {
        assert_eq!(
            list_path(None, None, None).unwrap(),
            "/api/history?limit=30"
        );
        assert_eq!(
            list_path(Some(0), None, None).unwrap(),
            "/api/history?limit=1"
        );
        assert_eq!(
            list_path(Some(500), None, None).unwrap(),
            "/api/history?limit=100"
        );
        assert_eq!(
            list_path(Some(30), Some(1_790_000_300.0), None).unwrap(),
            "/api/history?limit=30&before=1790000300"
        );
        // A fractional `updated` goes back exactly as it came, never rounded
        // into the next second.
        assert_eq!(
            list_path(None, Some(1_790_000_300.25), None).unwrap(),
            "/api/history?limit=30&before=1790000300.25"
        );
        for bad in [f64::NAN, f64::INFINITY, 0.0, -5.0] {
            assert!(list_path(None, Some(bad), None).is_err(), "{bad}");
        }
    }

    #[test]
    fn a_kind_is_one_of_the_five_or_nothing() {
        assert_eq!(
            list_path(None, None, Some("live")).unwrap(),
            "/api/history?limit=30&kind=live"
        );
        assert_eq!(
            list_path(None, None, Some("")).unwrap(),
            "/api/history?limit=30"
        );
        assert!(list_path(None, None, Some("live&limit=100")).is_err());
        assert!(list_path(None, None, Some("imported")).is_err());
    }

    #[test]
    fn a_tag_filter_is_a_whole_id_or_none() {
        assert_eq!(
            list_path_tagged(None, None, None, Some("3"), false).unwrap(),
            "/api/history?limit=30&tag=3"
        );
        assert_eq!(
            list_path_tagged(None, None, Some("live"), Some("none"), false).unwrap(),
            "/api/history?limit=30&kind=live&tag=none"
        );
        assert_eq!(
            list_path_tagged(None, None, None, Some(""), false).unwrap(),
            "/api/history?limit=30"
        );
        for bad in ["3&limit=100", "-1", "0", "03", "all", "1.5", "None"] {
            assert!(
                list_path_tagged(None, None, None, Some(bad), false).is_err(),
                "{bad}"
            );
        }
    }

    /// The archived list is a list of its own (the owner's ask of 2026-10-29):
    /// the PC's one spelling is `archived=1`, the live list sends nothing, and
    /// asking for the archived list does not stop the other filters combining.
    #[test]
    fn the_archived_list_asks_the_pcs_own_archived_flag() {
        assert_eq!(
            list_path_tagged(None, None, None, None, false).unwrap(),
            "/api/history?limit=30"
        );
        assert_eq!(
            list_path_tagged(None, None, None, None, true).unwrap(),
            "/api/history?limit=30&archived=1"
        );
        assert_eq!(
            list_path_tagged(
                Some(30),
                Some(1_790_000_300.0),
                Some("live"),
                Some("none"),
                true
            )
            .unwrap(),
            "/api/history?limit=30&before=1790000300&kind=live&tag=none&archived=1",
            "the archived list is one more filter, never a second route"
        );
    }

    /// The HUD sidebar's three reads, and only those. The allow-list in
    /// `hud_proxy.rs` takes a path from the page, so this is the one place a
    /// query string is checked before anything is sent: the shapes below are
    /// exactly what `src/hud-history.js` builds, and a parameter that is not
    /// one of them, a repeated one, or a value the PC would not accept is
    /// refused rather than passed on.
    #[test]
    fn the_hud_history_reads_are_the_three_the_sidebar_sends() {
        // The list, with nothing asked for, and with each parameter.
        assert_eq!(history_read_path("/api/history").unwrap(), "/api/history");
        assert_eq!(
            history_read_path("/api/history?limit=100").unwrap(),
            "/api/history?limit=100"
        );
        assert_eq!(
            history_read_path("/api/history?tag=none").unwrap(),
            "/api/history?tag=none"
        );
        assert_eq!(
            history_read_path("/api/history?tag=3&kind=live&before=1790000300.25&limit=30")
                .unwrap(),
            "/api/history?limit=30&before=1790000300.25&kind=live&tag=3",
            "the parameters come back in one fixed order, and `before` keeps the page's digits"
        );
        // The archived list: the sidebar's "Archived" filter (2026-10-29).
        assert_eq!(
            history_read_path("/api/history?limit=100&archived=1").unwrap(),
            "/api/history?limit=100&archived=1"
        );
        assert_eq!(
            history_read_path("/api/history?archived=0").unwrap(),
            "/api/history",
            "archived=0 is the live list, and the live list asks for nothing"
        );
        // One chat, for a click on a row.
        assert_eq!(
            history_read_path("/api/history/conversation?id=conv-aaaa").unwrap(),
            "/api/history/conversation?id=conv-aaaa"
        );
        // The tags, for the groups - and no query at all.
        assert_eq!(
            history_read_path("/api/history/tags").unwrap(),
            "/api/history/tags"
        );
        for bad in [
            "/api/history?",
            "/api/history?",
            "/api/history?limit=",
            "/api/history?limit=0",
            "/api/history?limit=101",
            "/api/history?limit=03",
            "/api/history?limit=10&limit=10",
            "/api/history?before=-1",
            "/api/history?before=1e9",
            "/api/history?before=1790000300.1234567890",
            "/api/history?kind=secret",
            "/api/history?q=hello",
            "/api/history?tag=all",
            "/api/history?archived=2",
            "/api/history?archived=true",
            "/api/history?archived=1&archived=1",
            "/api/history?archived=",
            "/api/history?limit=10&",
            "/api/history?limit=10#frag",
            "/api/history?limit=10&why=1",
            "/api/history/conversation",
            "/api/history/conversation?id=",
            "/api/history/conversation?id=short",
            "/api/history/conversation?id=conv-aaaa&limit=1",
            "/api/history/conversation?id=../../etc/passwd",
            "/api/history/tags?limit=10",
            "/api/history/tags/",
            "/api/history/search?q=hello",
            "/api/history/tags/suggest",
            "/api/conversations/clear",
            "/api/conversations/clear?id=",
            "/api/conversations/clear?id=../../etc/passwd",
            "/api/conversations/clear?id=conv-aaaa&x=1",
            "/api/history?limit=1 0",
        ] {
            assert!(history_read_path(bad).is_none(), "{bad} was passed on");
        }
    }

    /// "Delete the chat and forget 2 facts" (2027-01-02): the ticked ids ride
    /// on the one delete, and nothing ticked is the plain delete.
    #[test]
    fn a_delete_carries_the_ticked_facts_and_asks_whether_it_landed() {
        assert_eq!(
            delete_and_forget_body("conv-aaaa", &[]).unwrap(),
            serde_json::json!({"id": "conv-aaaa"})
        );
        assert_eq!(
            delete_and_forget_body("conv-aaaa", &[7, 9]).unwrap(),
            serde_json::json!({"id": "conv-aaaa", "forget": [7, 9]})
        );
        assert!(delete_and_forget_body("conv-aaaa", &[0]).is_err());
        assert!(delete_and_forget_body("conv-aaaa", &[1; 51]).is_err());
        assert!(delete_and_forget_body("../x", &[7]).is_err());
        assert_eq!(
            history_read_path("/api/conversations/clear?id=conv-aaaa").unwrap(),
            "/api/conversations/clear?id=conv-aaaa"
        );
        let gone = delete_state_answer(200, r#"{"deleted": true, "waiting": false}"#);
        assert_eq!(gone["deleted"], true);
        for (status, body) in [
            (404, "{}"),
            (405, ""),
            (200, "oops"),
            (200, "{}"),
            (500, ""),
        ] {
            let out = delete_state_answer(status, body);
            assert_eq!(out["available"], false, "{status} {body}");
            assert!(out.get("deleted").is_none());
        }
    }

    /// A rename (2026-12-12) is the one History write that carries words: the
    /// id and a trimmed title of at most 80 characters, to its own route, and
    /// a title cannot ride along with any other action.
    #[test]
    fn a_rename_sends_one_id_and_one_trimmed_title() {
        let (route, body) = hud_act_request(
            "rename",
            "conv-aaaa",
            None,
            None,
            None,
            Some("  Boiler   quotes "),
            None,
        )
        .unwrap();
        assert_eq!(route, "/api/conversations/rename");
        assert_eq!(
            body,
            serde_json::json!({ "id": "conv-aaaa", "title": "Boiler quotes" })
        );
        let eighty = "x".repeat(80);
        assert!(rename_body("conv-aaaa", &eighty).is_ok());
        for bad in ["", "   ", "a\u{7}b", "two\nlines", &"y".repeat(81)] {
            assert_eq!(
                rename_body("conv-aaaa", bad).unwrap_err(),
                BAD_TITLE,
                "{bad:?}"
            );
        }
        assert!(rename_body("../etc", "Fine").is_err());
        // No title is no rename.
        assert!(hud_act_request("rename", "conv-aaaa", None, None, None, None, None).is_err());
        // Two actions in one request are refused, both ways round.
        assert!(hud_act_request(
            "rename",
            "conv-aaaa",
            Some(true),
            None,
            None,
            Some("A"),
            None
        )
        .is_err());
        assert!(hud_act_request(
            "rename",
            "conv-aaaa",
            None,
            None,
            Some(true),
            Some("A"),
            None
        )
        .is_err());
        assert!(
            hud_act_request("pin", "conv-aaaa", Some(true), None, None, Some("A"), None).is_err()
        );
        assert!(hud_act_request("delete", "conv-aaaa", None, None, None, Some("A"), None).is_err());
        // Every other action is exactly what hud_act_body sends.
        assert_eq!(
            hud_act_request("pin", "conv-aaaa", Some(true), None, None, None, None).unwrap(),
            hud_act_body("pin", "conv-aaaa", Some(true), None, None).unwrap()
        );
    }

    /// A merge from the HUD is this chat and ONE other, never the same one;
    /// an undo is one id; neither carries any other action's field.
    #[test]
    fn a_merge_sends_two_different_ids_and_an_undo_one() {
        let (route, body) = hud_act_request(
            "merge",
            "conv-aaaa",
            None,
            None,
            None,
            None,
            Some("conv-bbbb"),
        )
        .unwrap();
        assert_eq!(route, "/api/conversations/merge");
        assert_eq!(
            body,
            serde_json::json!({ "ids": ["conv-aaaa", "conv-bbbb"] })
        );
        for bad in ["", "conv-aaaa", "../x"] {
            assert_eq!(
                merge_body("conv-aaaa", bad).unwrap_err(),
                MERGE_NEEDS_TWO,
                "{bad:?}"
            );
        }
        let (route, body) =
            hud_act_request("unmerge", "merge-1234", None, None, None, None, None).unwrap();
        assert_eq!(route, "/api/conversations/unmerge");
        assert_eq!(body, serde_json::json!({ "id": "merge-1234" }));
        // Nothing else rides along, and the other chat goes with no other action.
        let pin = Some(true);
        assert!(
            hud_act_request("merge", "conv-aaaa", pin, None, None, None, Some("conv-b")).is_err()
        );
        assert!(hud_act_request(
            "merge",
            "conv-aaaa",
            None,
            None,
            None,
            Some("T"),
            Some("c-b")
        )
        .is_err());
        assert!(
            hud_act_request("unmerge", "merge-1", None, None, None, None, Some("c-b")).is_err()
        );
        assert!(hud_act_request("pin", "conv-aaaa", pin, None, None, None, Some("c-b")).is_err());
        assert!(hud_act_request(
            "rename",
            "conv-aaaa",
            None,
            None,
            None,
            Some("T"),
            Some("c-b")
        )
        .is_err());
        let ok = merge_answer(
            200,
            r#"{"ok": true, "id": "merge-1", "title": "Merged: x", "turns": 4}"#,
        )
        .unwrap();
        assert_eq!(ok["id"], "merge-1");
        assert_eq!(
            merge_answer(200, r#"{"ok": true}"#).unwrap_err(),
            UNREADABLE
        );
        assert_eq!(
            merge_answer(
                409,
                r#"{"ok": false, "error": "changed", "message": "It has new messages."}"#
            )
            .unwrap_err(),
            "It has new messages."
        );
        assert_eq!(merge_answer(405, "").unwrap_err(), MERGE_NOT_ON_THIS_PC);
    }

    /// The rename's answer: a 2xx must carry `ok` and the title; the PC's own
    /// sentence is said as it is; a bare 404 is an older PC with no route.
    #[test]
    fn the_rename_answer_is_read_plainly() {
        let ok = rename_answer(
            200,
            r#"{"ok": true, "id": "conv-aaaa", "title": "Boiler", "was": "how much", "changed": true}"#,
        )
        .unwrap();
        assert_eq!(ok["title"], "Boiler");
        assert_eq!(
            rename_answer(200, r#"{"ok": true}"#).unwrap_err(),
            UNREADABLE
        );
        assert_eq!(
            rename_answer(
                409,
                r#"{"ok": false, "error": "crisis", "message": "This chat keeps its title."}"#
            )
            .unwrap_err(),
            "This chat keeps its title."
        );
        assert_eq!(
            rename_answer(
                404,
                r#"{"ok": false, "error": "not_found", "message": "That chat is not kept on this PC."}"#
            )
            .unwrap_err(),
            "That chat is not kept on this PC."
        );
        assert_eq!(rename_answer(404, "").unwrap_err(), RENAME_NOT_ON_THIS_PC);
    }

    /// One pin, one tag, one archive or one delete, and nothing else: the body
    /// is built from checked parts, so a page cannot turn this into another
    /// route, another chat, or a request that means two things.
    #[test]
    fn the_hud_history_write_is_one_of_four_actions() {
        let pin = hud_act_body("pin", "conv-aaaa", Some(true), None, None).unwrap();
        assert_eq!(pin.0, "/api/history/pin");
        assert_eq!(
            pin.1,
            serde_json::json!({"id": "conv-aaaa", "pinned": true})
        );
        let unpin = hud_act_body("pin", "conv-aaaa", Some(false), None, None).unwrap();
        assert_eq!(
            unpin.1,
            serde_json::json!({"id": "conv-aaaa", "pinned": false})
        );
        let filed =
            hud_act_body("tag", "conv-aaaa", None, Some(&serde_json::json!(7)), None).unwrap();
        assert_eq!(filed.0, "/api/history/tag");
        assert_eq!(filed.1, serde_json::json!({"id": "conv-aaaa", "tag_id": 7}));
        let unfiled = hud_act_body(
            "tag",
            "conv-aaaa",
            None,
            Some(&serde_json::Value::Null),
            None,
        )
        .unwrap();
        assert_eq!(
            unfiled.1,
            serde_json::json!({"id": "conv-aaaa", "tag_id": null})
        );
        // Archiving, both ways: reversible, one flag, no confirm (2026-10-29).
        let put_away = hud_act_body("archive", "conv-aaaa", None, None, Some(true)).unwrap();
        assert_eq!(put_away.0, "/api/history/archive");
        assert_eq!(
            put_away.1,
            serde_json::json!({"id": "conv-aaaa", "archived": true})
        );
        let brought_back = hud_act_body("archive", "conv-aaaa", None, None, Some(false)).unwrap();
        assert_eq!(
            brought_back.1,
            serde_json::json!({"id": "conv-aaaa", "archived": false})
        );
        let gone = hud_act_body("delete", "conv-aaaa", None, None, None).unwrap();
        assert_eq!(gone.0, "/api/conversations/clear");
        assert_eq!(gone.1, serde_json::json!({"id": "conv-aaaa"}));
        // A pin with no direction, an action that is not one of the four,
        // a field the action does not use, a tag that is not a tag id, and an
        // id that is not this PC's: all refused before anything is sent.
        assert!(hud_act_body("pin", "conv-aaaa", None, None, None).is_err());
        assert!(hud_act_body(
            "pin",
            "conv-aaaa",
            Some(true),
            Some(&serde_json::json!(1)),
            None
        )
        .is_err());
        assert!(hud_act_body("archive", "conv-aaaa", None, None, None).is_err());
        assert!(
            hud_act_body("archive", "conv-aaaa", Some(true), None, Some(true)).is_err(),
            "an archive mixed with a pin is two actions"
        );
        assert!(
            hud_act_body(
                "archive",
                "conv-aaaa",
                None,
                Some(&serde_json::json!(1)),
                Some(true)
            )
            .is_err(),
            "an archive mixed with a tag is two actions"
        );
        assert!(hud_act_body("unarchive", "conv-aaaa", None, None, Some(false)).is_err());
        assert!(hud_act_body("delete", "conv-aaaa", Some(true), None, None).is_err());
        assert!(hud_act_body("delete", "conv-aaaa", None, None, Some(false)).is_err());
        assert!(hud_act_body("tag", "conv-aaaa", Some(true), None, None).is_err());
        assert!(hud_act_body("tag", "conv-aaaa", None, None, Some(true)).is_err());
        assert!(hud_act_body("tag", "conv-aaaa", None, None, None).is_err());
        for bad in [
            serde_json::json!(0),
            serde_json::json!(-1),
            serde_json::json!(1.5),
            serde_json::json!("7"),
            serde_json::json!(true),
            serde_json::json!({}),
        ] {
            assert!(
                hud_act_body("tag", "conv-aaaa", None, Some(&bad), None).is_err(),
                "{bad} was taken as a tag"
            );
        }
        for bad in ["", "short", "conv aaaa", "conv/aaaa", "../../etc/passwd"] {
            assert!(
                hud_act_body("delete", bad, None, None, None).is_err(),
                "{bad} was taken as an id"
            );
            assert!(
                hud_act_body("archive", bad, None, None, Some(true)).is_err(),
                "{bad} was taken as an id"
            );
        }
    }

    /// Filing, archiving and deleting ONE chat are the Brain's own requests,
    /// not a second set of them: the HUD's builder hands back exactly what
    /// [`tag_chat_body`], [`archive_body`] and [`delete_body`] build for the
    /// same chat, so the two windows cannot drift into sending two different
    /// bodies to one route (the Gemini ruling of 2026-10-27: share the
    /// row-action helpers; archiving joined that rule on 2026-10-29).
    #[test]
    fn the_hud_files_archives_and_deletes_with_the_brains_own_bodies() {
        for id in ["conv-aaaa", "conv-0001-abcd"] {
            for tag in [None, Some(1), Some(12)] {
                let value = match tag {
                    None => serde_json::Value::Null,
                    Some(n) => serde_json::json!(n),
                };
                assert_eq!(
                    hud_act_body("tag", id, None, Some(&value), None).unwrap(),
                    ("/api/history/tag", tag_chat_body(id, tag).unwrap()),
                    "the HUD's tag body drifted from the Brain's"
                );
            }
            for archived in [true, false] {
                assert_eq!(
                    hud_act_body("archive", id, None, None, Some(archived)).unwrap(),
                    ("/api/history/archive", archive_body(id, archived).unwrap()),
                    "the HUD's archive body drifted from the Brain's"
                );
            }
            assert_eq!(
                hud_act_body("delete", id, None, None, None).unwrap(),
                ("/api/conversations/clear", delete_body(id).unwrap()),
                "the HUD's delete body drifted from the Brain's"
            );
        }
    }

    /// 202 `waiting` is the PC's approval card being raised, not a delete: the
    /// answer must reach the page whole so it can say "waiting" and keep the row.
    #[test]
    fn a_waiting_card_is_passed_on_and_never_read_as_gone() {
        let body =
            r#"{"ok": true, "waiting": true, "id": "conv-aaaa", "action": "conversation_clear"}"#;
        let out = delete_answer(202, body).unwrap();
        assert_eq!(out["waiting"], serde_json::json!(true));
        assert!(out.get("gone").is_none());
        assert_eq!(
            delete_answer(404, "").unwrap()["gone"],
            serde_json::json!(true)
        );
    }

    /// One flag and one chat, exactly two keys - the body the PC's archive
    /// route takes. A bad id never reaches a URL or a body.
    #[test]
    fn an_archive_body_is_one_chat_and_one_direction() {
        let away = archive_body("conv-0001-abcd", true).unwrap();
        assert_eq!(
            away,
            serde_json::json!({"id": "conv-0001-abcd", "archived": true})
        );
        assert_eq!(away.as_object().unwrap().len(), 2, "{away}");
        let back = archive_body("conv-0001-abcd", false).unwrap();
        assert_eq!(
            back,
            serde_json::json!({"id": "conv-0001-abcd", "archived": false})
        );
        for bad in ["", "short", "conv aaaa", "conv/aaaa", "../../etc/passwd"] {
            assert!(archive_body(bad, true).is_err(), "{bad} was taken as an id");
        }
    }

    /// The Brain's archive reading: a 2xx that says `ok` and which way; any
    /// refusal the PC classified is shown with its own plain sentence (a bad
    /// id, an id naming no chat, or `locked` while the lists are hidden).
    #[test]
    fn an_archive_answer_is_a_direction_or_the_pcs_own_sentence() {
        let away = archive_answer(
            200,
            r#"{"ok":true,"id":"conv-12345678","archived":true,"extra":1}"#,
        )
        .unwrap();
        assert_eq!(away["archived"], true);
        assert_eq!(away["id"], "conv-12345678");
        let back =
            archive_answer(200, r#"{"ok":true,"id":"conv-12345678","archived":false}"#).unwrap();
        assert_eq!(back["archived"], false);
        // A 2xx without the flag is not a success this page can draw from; a
        // 2xx without the id is fine (the command already knows which chat it
        // asked about).
        assert!(archive_answer(200, r#"{"ok":true,"id":"conv-12345678"}"#).is_err());
        assert!(
            archive_answer(200, r#"{"ok":true,"id":"conv-12345678","archived":"yes"}"#).is_err()
        );
        assert_eq!(
            archive_answer(200, r#"{"ok":true,"archived":true}"#).unwrap()["archived"],
            true
        );
        assert!(archive_answer(200, "not json").is_err());
        assert!(archive_answer(200, r#"{"ok":false,"archived":true}"#).is_err());
        // The PC's failures, as it sends them.
        assert_eq!(
            archive_answer(
                404,
                r#"{"ok":false,"error":"not_found","message":"That conversation is no longer kept."}"#
            )
            .unwrap_err(),
            "That conversation is no longer kept."
        );
        assert_eq!(
            archive_answer(
                423,
                r#"{"ok":false,"error":"locked","message":"Your chat history is hidden."}"#
            )
            .unwrap_err(),
            "Your chat history is hidden."
        );
        assert_eq!(
            archive_answer(400, r#"{"ok":false,"error":"bad_request"}"#).unwrap_err(),
            "Bad_request"
        );
        assert_eq!(
            archive_answer(500, r#"{"error":"the history store is locked"}"#).unwrap_err(),
            "The history store is locked"
        );
    }

    /// The Brain's archive command asks the lock and the link, in that order,
    /// before it sends anything - the same two rules every other History write
    /// here keeps. Read from the source, because both live on the Tauri app.
    #[test]
    fn the_archive_command_asks_the_lock_and_the_link() {
        let src = include_str!("history.rs");
        let name = "pub async fn brain_history_archive(";
        let at = src.find(name).expect(name);
        let body = &src[at..at + 900.min(src.len() - at)];
        assert!(body.contains("private_hidden"), "{name} ignores the lock");
        let live = body.find("require_link_live").expect(name);
        assert!(
            live < body.find("post(").unwrap(),
            "{name} posts before rule 4"
        );
    }

    /// The command itself asks the lock and the link, in that order, before
    /// it sends anything - the same two rules every other History write here
    /// keeps. Read from the source, because both live on the Tauri app.
    #[test]
    fn the_hud_history_write_asks_the_hidden_lists_and_the_link_first() {
        let src = include_str!("history.rs");
        let name = "pub async fn hud_history_act(";
        let at = src.find(name).expect(name);
        let body = &src[at..];
        let body = &body[..body.find("\n}").expect("the command's end")];
        assert!(body.contains("private_hidden"), "ignores the lock");
        let live = body.find("require_link_live").expect("rule 4");
        assert!(live < body.find("post(").unwrap(), "posts before rule 4");
    }

    #[test]
    fn a_tag_edit_sends_only_its_own_fields() {
        let add = tags_body(
            "add",
            None,
            Some("  Garage "),
            Some(7),
            Some("wrench"),
            None,
        )
        .unwrap();
        assert_eq!(
            add,
            serde_json::json!({"op": "add", "name": "Garage", "colour": 7, "icon": "wrench"})
        );
        let bare = tags_body("add", Some(9), Some("Garage"), None, None, Some(4)).unwrap();
        assert_eq!(bare, serde_json::json!({"op": "add", "name": "Garage"}));
        let rename = tags_body("rename", Some(2), Some("Study"), Some(1), None, None).unwrap();
        assert_eq!(
            rename,
            serde_json::json!({"op": "rename", "id": 2, "name": "Study"})
        );
        let style = tags_body("style", Some(2), None, Some(5), None, None).unwrap();
        assert_eq!(
            style,
            serde_json::json!({"op": "style", "id": 2, "colour": 5})
        );
        let last = tags_body("move", Some(2), None, None, None, None).unwrap();
        assert_eq!(
            last,
            serde_json::json!({"op": "move", "id": 2, "before": null})
        );
        let before = tags_body("move", Some(2), None, None, None, Some(4)).unwrap();
        assert_eq!(
            before,
            serde_json::json!({"op": "move", "id": 2, "before": 4})
        );
        let del = tags_body("delete", Some(5), Some("x"), None, None, None).unwrap();
        assert_eq!(del, serde_json::json!({"op": "delete", "id": 5}));
    }

    #[test]
    fn a_bad_tag_edit_is_refused_before_it_is_sent() {
        let long = "x".repeat(TAG_NAME_MAX + 1);
        for (op, id, name, colour, icon) in [
            ("add", None, Some(""), None, None),
            ("add", None, Some("   "), None, None),
            ("add", None, None, None, None),
            ("add", None, Some(long.as_str()), None, None),
            ("add", None, Some("a\nb"), None, None),
            ("add", None, Some("ok"), Some(8), None),
            ("add", None, Some("ok"), Some(-1), None),
            ("add", None, Some("ok"), None, Some("smiley")),
            ("rename", None, Some("ok"), None, None),
            ("rename", Some(0), Some("ok"), None, None),
            ("style", Some(1), None, None, None),
            ("move", Some(-3), None, None, None),
            ("delete", None, None, None, None),
            ("erase-everything", Some(1), None, None, None),
        ] {
            assert!(
                tags_body(op, id, name, colour, icon, None).is_err(),
                "{op} {id:?} {name:?} {colour:?} {icon:?}"
            );
        }
        // 24 characters exactly is fine.
        let edge = "x".repeat(TAG_NAME_MAX);
        assert!(tags_body("add", None, Some(&edge), None, None, None).is_ok());
        // Every icon in the shared list is accepted, and colours 0-7.
        for icon in TAG_ICONS {
            assert!(tags_body("add", None, Some("a"), None, Some(icon), None).is_ok());
        }
        for c in 0..8 {
            assert!(tags_body("add", None, Some("a"), Some(c), None, None).is_ok());
        }
    }

    #[test]
    fn filing_a_chat_names_a_real_chat_and_a_real_tag() {
        assert_eq!(
            tag_chat_body("conv-0001-abcd", Some(2)).unwrap(),
            serde_json::json!({"id": "conv-0001-abcd", "tag_id": 2})
        );
        assert_eq!(
            tag_chat_body("conv-0001-abcd", None).unwrap(),
            serde_json::json!({"id": "conv-0001-abcd", "tag_id": null})
        );
        assert!(tag_chat_body("../etc", Some(2)).is_err());
        assert!(tag_chat_body("conv-0001-abcd", Some(0)).is_err());
    }

    #[test]
    fn the_tag_answers_are_read_as_the_contract_says() {
        let read = tags_read_answer(
            200,
            r#"{"ok":true,"tags":[{"id":1,"name":"Work","colour":0,"icon":"briefcase","order":0,"count":3}],"untagged":4}"#,
        )
        .unwrap();
        assert_eq!(read["untagged"], 4);
        assert!(tags_read_answer(200, r#"{"ok":true}"#).is_err());
        assert_eq!(tags_read_answer(404, "").unwrap()["why"], TAGS_UPDATE);
        // A write: success passes on, a classified refusal keeps its code,
        // a made-up code does not count as one.
        assert_eq!(
            tag_write_answer(200, r#"{"ok":true,"id":"c","tag_id":2}"#).unwrap()["tag_id"],
            2
        );
        let taken = tag_write_answer(
            409,
            r#"{"ok":false,"error":"name_taken","message":"already"}"#,
        )
        .unwrap();
        assert_eq!(taken["ok"], false);
        assert_eq!(taken["error"], "name_taken");
        let gone = tag_write_answer(404, r#"{"ok":false,"error":"not_found"}"#).unwrap();
        assert_eq!(gone["error"], "not_found");
        assert!(tag_write_answer(400, r#"{"ok":false,"error":"made_up"}"#).is_err());
        assert_eq!(tag_write_answer(404, "Not Found").unwrap_err(), TAGS_UPDATE);
        assert!(tag_write_answer(200, "<html>").is_err());
        assert!(tag_write_answer(200, r#"{"ok":false}"#).is_err());
    }

    #[test]
    fn hidden_tags_keep_counts_and_nothing_else() {
        let hidden = redact_tags(serde_json::json!({
            "ok": true, "untagged": 4,
            "tags": [
                {"id": 1, "name": "Health worries", "colour": 3, "icon": "star", "order": 0, "count": 3},
                {"id": 2, "name": "Boiler", "colour": 1, "icon": "home", "order": 1, "count": 1},
            ],
        }));
        assert_eq!(hidden["hidden"], true);
        assert_eq!(hidden["untagged"], 4);
        let text = hidden.to_string();
        assert!(
            !text.contains("Health") && !text.contains("Boiler"),
            "{text}"
        );
        let first = &hidden["tags"][0];
        assert_eq!(first["count"], 3);
        assert!(first.get("name").is_none() && first.get("icon").is_none());
    }

    #[test]
    fn every_tag_command_asks_the_lock_and_the_link() {
        // Source check: the three commands share one shape.
        let src = include_str!("history.rs");
        for name in [
            "pub async fn brain_history_tags(",
            "pub async fn brain_history_tags_edit(",
            "pub async fn brain_history_tag(",
        ] {
            let at = src.find(name).expect(name);
            let body = &src[at..at + 900.min(src.len() - at)];
            assert!(body.contains("private_hidden"), "{name} ignores the lock");
        }
        for name in [
            "pub async fn brain_history_tags_edit(",
            "pub async fn brain_history_tag(",
        ] {
            let at = src.find(name).unwrap();
            let body = &src[at..at + 900.min(src.len() - at)];
            let live = body.find("require_link_live").expect(name);
            assert!(
                live < body.find("post(").unwrap(),
                "{name} posts before rule 4"
            );
        }
    }

    #[test]
    fn a_branch_says_which_messages_and_how() {
        let b = branch_body("conv-12345678", &[0, 2], "normal", "ignored").unwrap();
        assert_eq!(
            b,
            serde_json::json!({"id": "conv-12345678", "picks": [0, 2], "mode": "normal"})
        );
        let c = branch_body("conv-12345678", &[1], "cloud", "why?").unwrap();
        assert_eq!(c["question"], "why?");
        assert!(branch_body("conv-12345678", &[], "normal", "").is_err());
        assert!(branch_body("conv-12345678", &[1], "other", "").is_err());
        assert_eq!(
            branch_answer(409, r#"{"ok":false,"message":"No."}"#).unwrap_err(),
            "No."
        );
        assert!(branch_answer(200, r#"{"ok":true,"id":"x"}"#).is_ok());
    }

    #[test]
    fn a_fork_asks_for_exactly_a_chat_and_a_turn() {
        let b = fork_body("conv-12345678", 3).unwrap();
        assert_eq!(b, serde_json::json!({"id": "conv-12345678", "upto": 3}));
        assert_eq!(b.as_object().unwrap().len(), 2);
        assert!(fork_body("conv-12345678", 0).is_ok());
        assert!(fork_body("conv-12345678", -1).is_err());
        assert!(fork_body("../etc", 1).is_err());
        assert!(fork_body("", 1).is_err());
    }

    #[test]
    fn a_fork_answer_is_reduced_to_what_the_page_needs() {
        let ok = fork_answer(
            200,
            r#"{"ok":true,"id":"conv-87654321","title":"Fork of Boiler","turns":4,"tag_id":2,"secret":"x"}"#,
        )
        .unwrap();
        assert_eq!(ok["id"], "conv-87654321");
        assert_eq!(ok["title"], "Fork of Boiler");
        assert_eq!(ok["turns"], 4);
        assert_eq!(ok["tag_id"], 2);
        assert!(ok.get("secret").is_none());
        let untagged = fork_answer(
            200,
            r#"{"ok":true,"id":"conv-87654321","title":"t","turns":1,"tag_id":null}"#,
        )
        .unwrap();
        assert!(untagged["tag_id"].is_null());
        // No usable new id: not a success.
        assert!(fork_answer(200, r#"{"ok":true,"id":"../x","title":"t"}"#).is_err());
        assert!(fork_answer(200, r#"{"ok":true}"#).is_err());
        assert!(fork_answer(200, "not json").is_err());
    }

    #[test]
    fn a_fork_refusal_keeps_its_code_and_sentence() {
        for (status, code) in [
            (400, "bad_request"),
            (404, "not_found"),
            (409, "not_forkable"),
        ] {
            let body = format!(r#"{{"ok":false,"error":"{code}","message":"Plain.","extra":1}}"#);
            let got = fork_answer(status, &body).unwrap();
            assert_eq!(got["ok"], false);
            assert_eq!(got["error"], code);
            assert_eq!(got["message"], "Plain.");
            assert!(got.get("extra").is_none());
        }
        let bare = fork_answer(409, r#"{"ok":false,"error":"not_forkable"}"#).unwrap();
        assert!(bare.get("message").is_none());
        // An unknown code is not passed on as a refusal.
        assert!(fork_answer(400, r#"{"ok":false,"error":"weird","message":"x"}"#).is_err());
        // An older backend with no route.
        assert_eq!(fork_answer(404, "not found").unwrap_err(), FORK_UPDATE);
    }

    #[test]
    fn a_mark_asks_for_exactly_a_chat_a_turn_and_a_direction() {
        let b = mark_body("conv-12345678", 4, true).unwrap();
        assert_eq!(
            b,
            serde_json::json!({"id": "conv-12345678", "idx": 4, "on": true})
        );
        assert_eq!(b.as_object().unwrap().len(), 3);
        assert!(mark_body("conv-12345678", 0, false).is_ok());
        assert!(mark_body("conv-12345678", -1, true).is_err());
        assert!(mark_body("../etc", 1, true).is_err());
    }

    #[test]
    fn a_mark_answer_is_reduced_and_a_refusal_keeps_its_sentence() {
        let ok = mark_answer(
            200,
            r#"{"ok":true,"id":"conv-12345678","idx":4,"on":true,"marks":[2,4],"x":1}"#,
        )
        .unwrap();
        assert_eq!(ok["marks"], serde_json::json!([2, 4]));
        assert!(ok.get("x").is_none());
        assert!(mark_answer(200, r#"{"ok":true}"#).is_err());
        for (status, code) in [
            (400, "bad_request"),
            (404, "not_found"),
            (409, "not_markable"),
            (409, "too_many_marks"),
        ] {
            let body = format!(
                r#"{{"ok":false,"error":"{code}","message":"Plain.","mark_why":"Why.","extra":1}}"#
            );
            let got = mark_answer(status, &body).unwrap();
            assert_eq!(got["error"], code);
            assert_eq!(got["message"], "Plain.");
            assert_eq!(got["mark_why"], "Why.");
            assert!(got.get("extra").is_none());
        }
        assert!(mark_answer(400, r#"{"ok":false,"error":"weird"}"#).is_err());
        assert_eq!(mark_answer(404, "nope").unwrap_err(), MARK_UPDATE);
    }

    #[test]
    fn the_mark_command_asks_the_lock_and_the_link() {
        let src = include_str!("history.rs");
        let name = "pub async fn brain_history_mark(";
        let at = src.find(name).expect(name);
        let body = &src[at..at + 900.min(src.len() - at)];
        assert!(body.contains("private_hidden"), "ignores the lock");
        let live = body.find("require_link_live").expect("rule 4");
        assert!(live < body.find("post(").unwrap(), "posts before rule 4");
    }

    #[test]
    fn the_suggest_switch_is_read_reduced_and_written_only_with_a_live_link() {
        let read = suggest_answer(
            200,
            r#"{"ok":true,"enabled":true,"paused":false,"waiting":2,"last_day":"2026-09-30","x":1}"#,
            false,
        )
        .unwrap();
        assert_eq!(read["enabled"], true);
        assert_eq!(read["waiting"], 2);
        assert_eq!(read["last_day"], "2026-09-30");
        assert!(read.get("x").is_none());
        let pending = suggest_answer(202, r#"{"ok":true,"pending":true}"#, true).unwrap();
        assert_eq!(pending["pending"], true);
        assert!(pending.get("enabled").is_none());
        let refused = suggest_answer(
            409,
            r#"{"ok":false,"error":"no_tags","message":"Make a tag first."}"#,
            true,
        )
        .unwrap();
        assert_eq!(refused["error"], "no_tags");
        assert_eq!(refused["message"], "Make a tag first.");
        assert!(suggest_answer(400, r#"{"ok":false,"error":"weird"}"#, true).is_err());
        assert_eq!(suggest_answer(404, "", false).unwrap()["available"], false);
        assert_eq!(suggest_answer(404, "", true).unwrap_err(), SUGGEST_UPDATE);
        // Source check: the write is held on a stale link, the row is not
        // hidden with the private lists (it holds no chat words).
        let src = include_str!("history.rs");
        let at = src.find("pub async fn brain_history_tag_suggest(").unwrap();
        let body = &src[at..at + 1100.min(src.len() - at)];
        assert!(!body.contains("private_hidden"));
        assert!(body.find("require_link_live").unwrap() < body.find("post(").unwrap());
    }

    #[test]
    fn the_fork_command_asks_the_lock_and_the_link() {
        let src = include_str!("history.rs");
        let name = "pub async fn brain_history_fork(";
        let at = src.find(name).expect(name);
        let body = &src[at..at + 900.min(src.len() - at)];
        assert!(body.contains("private_hidden"), "ignores the lock");
        let live = body.find("require_link_live").expect("rule 4");
        assert!(live < body.find("post(").unwrap(), "posts before rule 4");
    }

    #[test]
    fn which_chat_a_fact_came_from() {
        let got = fact_chat_answer(
            200,
            r#"{"id":3,"conversation":{"id":"conv-1","title":"t","updated":5,"kind":"chat"}}"#,
        )
        .unwrap();
        assert_eq!(got["conversation"]["title"], "t");
        let hidden = redact_fact_chat(got);
        assert!(hidden["conversation"].get("title").is_none());
        assert_eq!(hidden["conversation"]["hidden"], true);
        let none = fact_chat_answer(200, r#"{"id":3,"conversation":null}"#).unwrap();
        assert!(none["conversation"].is_null());
        assert_eq!(
            fact_chat_answer(404, "not found").unwrap()["available"],
            false
        );
        assert!(fact_chat_answer(404, r#"{"error":"no fact with that id"}"#).is_err());
    }

    #[test]
    fn only_a_chat_or_a_live_session_is_carried_on() {
        let chat = r#"{"id":"c1","kind":"chat","turns":[{"role":"user","text":"hi"}]}"#;
        assert!(continue_answer(200, chat).is_ok());
        let live = r#"{"id":"c1","kind":"live","turns":[]}"#;
        assert!(continue_answer(200, live).is_ok());
        let old = r#"{"id":"c1","turns":[{"role":"user","text":"hi"}]}"#;
        assert!(continue_answer(200, old).is_ok(), "an older PC's chat");
        for kind in ["support", "chatbot", "compare", "nonsense"] {
            let body = format!(r#"{{"id":"c1","kind":"{kind}","turns":[]}}"#);
            assert_eq!(
                continue_answer(200, &body).unwrap_err(),
                NOT_CONTINUABLE,
                "{kind}"
            );
        }
        let old_support = r#"{"id":"c1","turns":[{"role":"support","text":"x"}]}"#;
        assert!(
            continue_answer(200, old_support).is_err(),
            "an older PC's support record"
        );
        assert!(continue_answer(404, "").is_err());
    }

    #[test]
    fn only_a_well_formed_id_reaches_a_url() {
        assert!(checked_id("3f2c9a1e-7b4d-4c1a-9e2f-0a1b2c3d4e5f").is_ok());
        for bad in [
            "short",
            "a&limit=100000",
            "a b c d e f g",
            "../../etc/passwd",
        ] {
            assert!(checked_id(bad).is_err(), "{bad}");
        }
    }

    #[test]
    fn the_list_is_passed_on_and_an_older_backend_says_update() {
        let body = r#"{"enabled": true, "recording": true, "why_not": "", "waiting": false,
            "keep_days": 0, "encrypted": true, "conversations": [{"id": "abcdefgh"}]}"#;
        let got = list_answer(200, body).unwrap();
        assert_eq!(got["conversations"][0]["id"], "abcdefgh");
        let old = list_answer(404, "").unwrap();
        assert_eq!(old["available"], false);
        assert!(old["why"].as_str().unwrap().contains("apply-patches.ps1"));
        assert!(list_answer(200, r#"{"ok": true}"#).is_err());
        assert_eq!(
            list_answer(500, r#"{"error": "the history store is locked"}"#).unwrap_err(),
            "The history store is locked"
        );
    }

    #[test]
    fn a_transcript_or_why_not() {
        let got = conversation_answer(200, r#"{"id": "abcdefgh", "turns": []}"#).unwrap();
        assert_eq!(got["id"], "abcdefgh");
        assert!(conversation_answer(404, "")
            .unwrap_err()
            .contains("no longer kept"));
        assert!(conversation_answer(200, "{}").is_err());
    }

    #[test]
    fn deleting_one_already_gone_is_not_a_failure() {
        assert_eq!(delete_answer(200, r#"{"ok": true}"#).unwrap()["ok"], true);
        let gone = delete_answer(404, "").unwrap();
        assert_eq!(gone["gone"], true);
        assert!(delete_answer(500, "").is_err());
    }

    #[test]
    fn one_setting_per_request_and_only_the_four_keep_choices() {
        assert_eq!(
            settings_body(Some(false), None).unwrap(),
            serde_json::json!({ "enabled": false })
        );
        for days in KEEP_DAYS {
            assert_eq!(
                settings_body(None, Some(days)).unwrap(),
                serde_json::json!({ "keep_days": days })
            );
        }
        assert!(settings_body(None, Some(7)).is_err());
        assert!(settings_body(Some(true), Some(30)).is_err());
        assert!(settings_body(None, None).is_err());
    }

    #[test]
    fn a_restore_sends_one_id_and_recently_deleted_is_a_read() {
        let (route, body) =
            hud_act_request("restore", "conv-aaaa", None, None, None, None, None).unwrap();
        assert_eq!(route, RESTORE_ROUTE);
        assert_eq!(body, serde_json::json!({ "id": "conv-aaaa" }));
        assert!(hud_act_request("restore", "../x", None, None, None, None, None).is_err());
        assert!(hud_act_request("restore", "conv-a", Some(true), None, None, None, None).is_err());
        assert!(hud_act_request("restore", "conv-a", None, None, None, Some("t"), None).is_err());
        assert_eq!(
            history_read_path("/api/conversations/deleted").unwrap(),
            "/api/conversations/deleted"
        );
        assert!(history_read_path("/api/conversations/deleted?x=1").is_none());
        assert_eq!(
            restore_answer(200, r#"{"ok": true, "id": "conv-a", "title": "T"}"#).unwrap()["id"],
            "conv-a"
        );
        assert_eq!(restore_answer(405, "").unwrap_err(), RESTORE_NOT_ON_THIS_PC);
        assert_eq!(
            restore_answer(
                404,
                r#"{"ok": false, "error": "not_found", "message": "Gone for good."}"#
            )
            .unwrap_err(),
            "Gone for good."
        );
    }

    #[test]
    fn on_waits_and_a_refusal_is_the_servers_own_sentence() {
        let waiting = settings_answer(202, r#"{"waiting": true, "enabled": false}"#).unwrap();
        assert_eq!(waiting["waiting"], true);
        assert_eq!(
            settings_answer(
                503,
                r#"{"error": "history_enable is not set to ask in jarvis-framework.toml"}"#
            )
            .unwrap_err(),
            "History_enable is not set to ask in jarvis-framework.toml"
        );
        assert_eq!(settings_answer(404, "").unwrap_err(), HISTORY_UPDATE);
    }

    #[test]
    fn a_search_is_sent_only_within_the_pcs_limits_and_cannot_add_a_parameter() {
        assert_eq!(
            search_path("dentist", None, None).unwrap(),
            "/api/history/search?q=dentist&limit=20"
        );
        assert_eq!(
            search_path("  mill   road ", Some(500), None).unwrap(),
            "/api/history/search?q=mill%20road&limit=50"
        );
        // Nothing the owner types can start a second parameter or become a space.
        let odd = search_path("a&limit=100000#x+y=z", Some(3), None).unwrap();
        assert_eq!(
            odd,
            "/api/history/search?q=a%26limit%3D100000%23x%2By%3Dz&limit=3"
        );
        assert!(search_path("café ☕", None, None)
            .unwrap()
            .contains("caf%C3%A9%20%E2%98%95"));
        assert!(search_path("a", None, None).is_err());
        assert!(search_path("   ", None, None).is_err());
        assert!(search_path(&"x".repeat(101), None, None).is_err());
        assert!(
            search_path(&"é".repeat(100), None, None).is_ok(),
            "characters, not bytes"
        );
    }

    #[test]
    fn a_search_can_be_narrowed_to_one_kind_and_only_a_real_one() {
        assert_eq!(
            search_path("dentist", None, Some("live")).unwrap(),
            "/api/history/search?q=dentist&limit=20&kind=live"
        );
        assert_eq!(
            search_path("dentist", None, Some("")).unwrap(),
            "/api/history/search?q=dentist&limit=20"
        );
        assert!(search_path("dentist", None, Some("live&limit=100")).is_err());
        assert!(search_path("dentist", None, Some("imported")).is_err());
    }

    #[test]
    fn a_search_answer_or_title_only_on_an_older_backend() {
        let body = r#"{"query_ok": true, "conversations": [{"id": "abcdefgh",
            "snippet": {"parts": [{"text": "dentist", "hit": true}]}}], "more": false}"#;
        let got = search_answer(200, body).unwrap();
        assert_eq!(got["conversations"][0]["id"], "abcdefgh");
        for status in [404, 501] {
            let old = search_answer(status, "").unwrap();
            assert_eq!(old["available"], false);
            assert_eq!(old["why"], SEARCH_UPDATE);
        }
        assert!(search_answer(200, r#"{"conversations": []}"#).is_err());
        assert_eq!(
            search_answer(500, r#"{"error": "the history store is locked"}"#).unwrap_err(),
            "The history store is locked"
        );
        assert!(SEARCH_STILL_HIDDEN.contains("Windows Hello"));
    }

    #[test]
    fn hidden_lists_keep_the_count_and_the_settings_but_no_conversation() {
        let list = serde_json::json!({
            "enabled": true, "recording": true, "waiting": false, "encrypted": true,
            "keep_days": 30, "undo_minutes": 10,
            "why_not": "Zebra-Quartz-7731 reason",
            "kind": "Zebra-Quartz-7731 kind",
            "conversations": [
                {"id": "abcdefgh", "title": "Dentist Zebra-Quartz-7731"},
                {"id": "ijklmnop", "title": "Second Zebra-Quartz-7731"}
            ]
        });
        let hidden = redact_list(list);
        assert_eq!(hidden["conversations"], serde_json::json!([]));
        assert_eq!(hidden["hidden"], true);
        assert_eq!(hidden["hidden_count"], 2);
        assert_eq!(hidden["keep_days"], 30);
        assert_eq!(hidden["undo_minutes"], 10);
        assert_eq!(hidden["enabled"], true);
        assert_eq!(hidden["recording"], true);
        assert_eq!(hidden["encrypted"], true);
        for word in ["Dentist", "Zebra", "Quartz", "7731", "why_not", "kind"] {
            assert!(
                !hidden.to_string().contains(word),
                "{word} survived the hidden list: {hidden}"
            );
        }
    }

    /// The redaction is closed on both sides (audit finding H-3, 2026-12-31):
    /// no owner word survives in a field the redactor knows, in one it does
    /// not know, or in an unexpected shape, and a PC that already withheld
    /// its rows keeps the real count.
    #[test]
    fn hidden_lists_drop_decoy_fields_and_fail_closed_on_an_unexpected_shape() {
        let title = "Zebra-Quartz-7731 decoy title";
        let decoy = serde_json::json!({
            "ok": true, "undo_minutes": 60, "conversations": [],
            "title": title, "titles": [title], "why_not": title
        });
        let hidden = redact_list(decoy);
        assert_eq!(hidden["hidden"], true);
        assert_eq!(hidden["hidden_count"], 0);
        assert_eq!(hidden["ok"], true);
        assert_eq!(hidden["undo_minutes"], 60);
        for word in ["Zebra", "Quartz", "7731", "titles", "title", "why_not"] {
            assert!(
                !hidden.to_string().contains(word),
                "{word} survived a decoy field: {hidden}"
            );
        }
        // The PC already withheld its rows and kept the count: keep that count.
        let already = serde_json::json!({
            "enabled": true, "hidden": true, "hidden_count": 7, "conversations": []
        });
        let hidden = redact_list(already);
        assert_eq!(hidden["hidden"], true);
        assert_eq!(hidden["hidden_count"], 7);
        assert_eq!(hidden["enabled"], true);
        // Rows that are not objects are still counted and still removed.
        let odd_rows = serde_json::json!({
            "ok": true, "undo_minutes": 10, "conversations": [title, title, title]
        });
        let hidden = redact_list(odd_rows);
        assert_eq!(hidden["hidden"], true);
        assert_eq!(hidden["hidden_count"], 3);
        assert!(!hidden.to_string().contains("Zebra"));
        // A value that is not an object with a conversations array cannot be
        // read as a list: the honest hidden reply, never the original.
        let closed = serde_json::json!({ "available": false, "hidden": true });
        for bad in [
            serde_json::json!(title),
            serde_json::json!([title]),
            serde_json::json!({ "ok": true, "title": title }),
            serde_json::json!({ "conversations": { "title": title } }),
            serde_json::json!({ "conversations": title }),
        ] {
            assert_eq!(
                redact_list(bad.clone()),
                closed,
                "an unexpected shape passed through: {bad}"
            );
        }
    }
}
