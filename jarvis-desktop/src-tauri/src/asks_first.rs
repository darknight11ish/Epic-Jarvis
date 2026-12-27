//! Settings -> "What asks first" (the owner's decisions of 2026-09-26, after
//! the approvals audit; backend/asks-first.patch, jarvis_asks_first.py;
//! JARVIS-API.md section 32).
//!
//! Three commands, settings window only (permissions/surfaces.toml,
//! `settings-surface`):
//!
//! * [`get_asks_first`] - `GET /api/asks_first`: every action Jarvis can take
//!   and whether it asks first, in the PC's own words, grouped; which ones
//!   the apps may switch; whether this request may loosen (the PC decides:
//!   only a request from the PC itself); a waiting card; the lights setting.
//!   A read, never held.
//! * [`set_asks_first`] - `POST /api/asks_first/tier {"action", "ask"}` for
//!   ONE action on the short safe list ([`SWITCHABLE`]). `ask: true` makes
//!   it stricter - at once, never a card, and never held on a stale link: it
//!   only makes Jarvis ask more. `ask: false` loosens it - the PC raises ONE
//!   approval card that needs Windows Hello on the PC - so it is held on a
//!   stale link (rule 4). An action off the list is refused HERE too, before
//!   anything is sent; the PC refuses it as well.
//! * [`set_lights_without_card`] - `POST /api/asks_first/lights
//!   {"enabled"}`: "Lights, plugs and fans without a card". OFF at once,
//!   never held; ON raises ONE approval card on the PC, so it is held on a
//!   stale link - the shape of every setting that trusts more.
//! * [`set_tool_enabled`] - `POST /api/asks_first/tools {"tool", "enabled"}`
//!   (the owner's answer of 2026-09-27): whether the AI model is offered
//!   ONE tool ([`TOOLS_SWITCHABLE`]) AT ALL - a DIFFERENT thing from
//!   [`set_asks_first`], which is whether an offered tool asks first.
//!   `enabled: true` is the PC only, one approval card that needs Windows
//!   Hello, so it is held on a stale link; `enabled: false` is at once,
//!   never held, from either app. Since the owner's decision of 2026-11-04
//!   EVERY tool the AI model can be offered may be turned on here, the raw
//!   Tier C set included; ON for one of the three whose own switch decides it
//!   is refused HERE with the PC's own sentence, and the PC refuses it as
//!   well. OFF is the D4 rule (2026-11-04): the Tools page may turn OFF
//!   anything that is on, including a tool enabled in the settings file that
//!   this app has no row for, so any real tool name is sent and the PC
//!   decides.
//!   Desktop only (CLAUDE.md: no deep config editing on the phone).

use std::time::Duration;

use tauri::{AppHandle, Manager};

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const ASKS_FIRST_PATH: &str = "/api/asks_first";
const TIER_PATH: &str = "/api/asks_first/tier";
const LIGHTS_PATH: &str = "/api/asks_first/lights";
const TOOLS_PATH: &str = "/api/asks_first/tools";
const VAULT_PATH: &str = "/api/vault/organizer/enabled";

/// The actions the apps may switch - `jarvis_asks_first.SWITCHABLE`, word for
/// word (tests/fixtures/asks-first-cases.json checks it). Grew from 7 to 12 on
/// 2026-10-08: the audit found five rows running without asking and switchable
/// nowhere. `browse_model_catalog` (leaves this PC) and `rollback_model` (the
/// undo for a switch must never wait) stay off the list, on purpose. Grew to
/// 13 on 2026-11-10 with `github_inspect`: the owner's "make GitHub reads
/// card-free" decision, so the one action the four GitHub read tools share can
/// be turned to don't-ask from the page (ONE card + Windows Hello; READS ONLY -
/// nothing on GitHub changes). Grew to 15 on 2026-12-12 with the owner's phone
/// trust levels: `phone_everyday` (open an app they named, or a media key) and
/// `phone_screen_read` (read the screen of an app they named), then to 16 with
/// `computer_read_named` (read a window they named on the PC; ships asking).
pub(crate) const SWITCHABLE: [&str; 16] = [
    "calendar_read",
    "email_read",
    "notes_search",
    "home_read",
    "append_obsidian_daily",
    "append_logseq_journal",
    "create_joplin_note",
    "read_files_readonly",
    "read_joplin_note",
    "read_logseq_page",
    "create_logseq_page",
    "power_manage",
    "github_inspect",
    "phone_everyday",
    "phone_screen_read",
    "computer_read_named",
];

/// "Reading a website you named" (2026-12-12, `jarvis_asks_first.BROWSER_ACTION`):
/// its own block with three choices, sent through the same route as a switch,
/// as `{"action": BROWSER_ACTION, "mode": ...}`. "ask" is at once and never
/// held; "app" and "file" raise one card on the PC (Windows Hello).
pub(crate) const BROWSER_ACTION: &str = "browser_read_named";
pub(crate) const BROWSER_MODES: [&str; 3] = ["ask", "app", "file"];

/// Lockdown (2026-09-28, `jarvis_asks_first.LOCKDOWN`): not an action but
/// every way out of the PC at once, sent through the same route and command
/// as one action - `ask: true` turns it on at once (never held: it only makes
/// Jarvis ask more), `ask: false` asks for the ONE loosening card, with
/// Windows Hello on the PC, that turns it off (held on a stale link).
pub(crate) const LOCKDOWN: &str = "lockdown";

/// Offline mode (2026-12-22, `jarvis_offline.py`): the same route as Lockdown.
/// `ask: true` turns it on at once; `ask: false` asks for one approval card.
pub(crate) const OFFLINE: &str = "offline";

/// The master GROUP switch (2026-11-10, the owner's ruling): ONE switch that
/// offers/removes the twenty union tools together, sent through the SAME
/// `set_tool_enabled` command and `POST /api/asks_first/tools` body as a tool
/// (`{"tool": "github_tools_group", "enabled": true}`). It is NOT a model tool
/// and NOT an entry in [`TOOLS_SWITCHABLE`]: the PC's `tools.github_group`
/// object carries its row, and its ON card writes the twenty names in one atomic
/// step on the PC. The phone never sends it (it is read-only there).
pub(crate) const GITHUB_TOOLS_GROUP: &str = "github_tools_group";

/// FULL GITHUB MODE (2026-11-25, the owner's ask for "a full github mode ...
/// full parity with less restrictions and less cards"): ONE PC setting that
/// offers all twenty GitHub tools, lets a GitHub question reach the cloud, and -
/// asked in chat, where there is a conversation to scope it to - stops the fix
/// loop asking once per file in that conversation. It is NOT a model tool and
/// NOT an entry in
/// [`TOOLS_SWITCHABLE`]: the PC's `tools.github_mode` object carries its row
/// (`on`, `can_enable`, `effect`, `where`), and it rides the SAME
/// `set_tool_enabled` command and `POST /api/asks_first/tools` body as a tool,
/// with this id. ON is ONE card plus Windows Hello on the PC, which refuses it
/// `403 pc_only` from anywhere else; OFF is one click from either app.
pub(crate) const GITHUB_MODE: &str = "github_mode";

/// The two row ids [`tool_body`] accepts that are NOT model tools: the master
/// GitHub group switch and Full GitHub mode. Every OTHER id must be on
/// [`TOOLS_SWITCHABLE`] to be turned on.
const ROW_SWITCHES: [&str; 2] = [GITHUB_TOOLS_GROUP, GITHUB_MODE];

/// The tools that may be OFFERED to the AI model at all from
/// this app - `jarvis_asks_first.TOOLS_SWITCHABLE`, word for word. 84 at
/// 2026-11-24 (`cancel_scheduled` is the 84th; 83 at
/// 2026-11-20 (75 at 2026-11-14 - the plan store's eight typed tools are the
/// 76th to the 83rd; 74 at 2026-11-11, 67 at 2026-11-10: 62 at 2026-11-09;
/// Wave 13 added the carded
/// repository create, wave 14 the cardless `project_read`; Wave 16 added the
/// read-only PR cockpit, the carded merge and the carded fix-and-push, wave
/// 16E the two local review gates, and the parity pass the full pull-request
/// read plus six more carded writes)
/// was 48 at 2026-11-04, plus the six on-demand GitHub tools then, the four
/// pack-manager tools that ship ON, hands-free's send_text_message and the
/// approval-policy tool's own row): the
/// owner's decision of 2026-11-04 made EVERY tool the AI model can be offered
/// switchable, raw Tier C set and everyday helpers included (21 before that;
/// the 2026-10-31 tiered ruling is superseded). A DIFFERENT list
/// from [`SWITCHABLE`], and desktop only. The four tools that are NOT here
/// are the ones whose own switch decides them ([`TOOLS_NO_SWITCH`]).
pub(crate) const TOOLS_SWITCHABLE: [&str; 95] = [
    // Tier A (13)
    "calendar_read",
    "notes_search",
    "append_obsidian_daily",
    "create_joplin_note",
    "append_logseq_journal",
    "set_timer",
    "set_reminder",
    "todo_add",
    "todo_done",
    "coming_up",
    "cancel_scheduled",
    // The two scheduler verbs (2026-11-30, PR-S1)
    "snooze_scheduled",
    "edit_scheduled",
    "protect_from_jarvis",
    "github_search",
    "send_file_to_phone",
    // Writing to the calendar from chat (2026-12-26, PR 2500)
    "calendar_write",
    // The Obsidian vault's three composites (2026-11-30, PR-N1)
    "vault_read",
    "vault_write",
    "vault_delete",
    // Quiz me (2026-12-02)
    "quiz_me",
    // Tier B (8)
    "email_check",
    "send_email",
    "draft_email",
    "tidy_inbox",
    "home_read",
    "home_control",
    "my_spending",
    "retirement_whatif",
    // Tier C, the raw and powerful ones (8; run_data_script is below). The
    // eighth is android_app, the Android builder's entry point (DEF-068,
    // 2026-11-14): a Gradle build runs another program, so it is Tier C and off
    // by default, which is why it arrives here rather than in the everyday list.
    "shell_exec",
    "control_computer",
    "control_phone",
    "browser_control",
    "read_web_page",
    "read_web_pages",
    "web_archive",
    "connect_account",
    "rea_investigate",
    "android_app",
    // Write one message in Slack or a phone app (2026-12-10): off until switched on
    "send_message",
    // The everyday helpers that used to be "not this slice" (9: wave 14 added
    // the cardless project_read, decided under file_read's own action)
    "calculator",
    "memory_search",
    "file_read",
    "web_search",
    "my_files",
    "propose_plan",
    "change_setting",
    "feature_guide",
    "show_visual",
    "project_read",
    // The two local, cardless pre-push gates (2026-11-10, wave 16E): the
    // review packet and the repository record check. The switch is the only
    // way in, and neither raises a card of its own - they only read a checkout
    // on this PC and write nothing.
    "review_changes",
    "check_records",
    // Jarvis's own tools, which had no switch row before 2026-11-04 (23: the
    // original 12, plus the four pack-manager tools, hands-free's
    // send_text_message and the six on-demand GitHub tools)
    "goals_list",
    "goal_add",
    "goal_progress",
    "goal_done",
    "conversation_find",
    "conversation_open",
    "phone_apps",
    "plugin_list",
    "plugin_switch",
    "pack_list",
    "pack_inspect",
    "pack_install",
    "pack_remove",
    "send_text_message",
    "refresh_abilities",
    "self_portrait",
    "setup_quiz",
    // Your own GitHub, on demand (2026-11-03; a switch row since 2026-11-05)
    "github_list",
    "github_read_file",
    "github_ci_status",
    "github_comment",
    "github_open_issue",
    "github_rerun_workflow",
    // The carded repository create (2026-11-09, Wave 13): one tool, one
    // github_create_repo card before any network call.
    "github_create_repo",
    // Wave 16 (2026-11-10): the read-only PR cockpit, the carded merge-commit
    // merge and the carded fix-and-push each get their own row, so the Tools
    // page can offer them and the PC accepts them when switched on.
    "github_pr_scan",
    "github_merge_pr",
    "github_fix_and_push",
    // Wave 16 parity (2026-11-10): the full pull-request read and the six more
    // carded writes of the 22:30/23:00 rulings. Each has its own switch row on
    // the Tools page; the twenty-name group switch above covers all of them.
    "github_pr_detail",
    "github_open_pr",
    "github_workflow",
    "github_issue_labels",
    "github_edit_pr",
    "github_pr_review",
    "github_issue_state",
    "approval_policy",
    // The plan store's eight typed tools (2026-11-20, PM2), in the PC's own
    // order: the five owner-direct writes (cardless on a clean turn under the
    // shipped `todo_add` line, ONE card after outside text), the import/seed
    // and the decomposed plan (ONE card each), and the one-way Obsidian hub
    // note (the notes editor's own card).
    "project_create",
    "project_seed_plan",
    "project_decompose_plan",
    "work_item_add",
    "work_item_update_status",
    "work_item_link_dependency",
    "project_checkpoint_reflect",
    "project_export_obsidian_hub",
];

/// The four known tools with no switch of their own, each with the PC's own
/// sentence - `jarvis_asks_first.NO_SWITCH_NOTE`, word for word (checked
/// against the contract file). They are here because the turn IGNORES their
/// line in `[tools].enabled`: `run_data_script` is offered by its own switch
/// (Settings, Data sandbox), `product_check` by the settings file's own
/// `[product_check] enabled` line (2026-11-04), and the two web-search tools
/// ride with `web_search`. Refusing them with "this PC does not know that name"
/// would be false, so the PC's own explanation is sent before the request is
/// made.
pub(crate) const TOOLS_NO_SWITCH: [(&str, &str); 6] = [
    (
        "github_plan",
        "This one rides with the GitHub tools that can change something: when one of them is offered, the AI is offered this too, so it can ask for a whole job on one card. It has no switch of its own, so nothing was changed here.",
    ),
    (
        "run_data_script",
        "The data and maths sandbox has its own switch: Settings, Data sandbox \
         (or the sandbox row on the What asks first page). That switch is what \
         offers this tool, so a line in [tools].enabled would change nothing. \
         Nothing was changed here.",
    ),
    (
        "product_check",
        "The product check has its own switch: the line [product_check] enabled \
         = true in jarvis-framework.toml. That line is what offers this tool, \
         so a line in [tools].enabled would change nothing. Nothing was changed \
         here.",
    ),
    (
        "approve_web_search_for_conversation",
        "This one rides with Web search: with Web search offered, the AI is \
         offered this too, and without it this tool could not search anyway. It \
         has no switch of its own, so nothing was changed here.",
    ),
    (
        "stop_web_search_approval",
        "This one rides with Web search: with Web search offered, the AI is \
         offered this too. It has no switch of its own, so nothing was changed \
         here.",
    ),
    (
        "cloud_escalation",
        "This one is not a switch of its own: it rides with \"Change one of Jarvis's own settings\", \
         and while that tool is offered the AI is offered this too. Its card is the Presets menu's \
         Cloud row switch, so nothing was changed here.",
    ),
];

/// What a backend without `jarvis_asks_first.py` is told. The phone says
/// the same (`AsksFirst.MISSING`), and so does the PC.
pub(crate) const ASKS_FIRST_MISSING: &str = "Your PC's Jarvis cannot show what asks first yet - \
     run apply-patches.ps1 on the PC.";

/// An action off the list - `jarvis_asks_first.NOT_ON_LIST`, word for word.
pub(crate) const NOT_ON_LIST: &str = "Only reading your calendar, email, notes, home status \
     and files, adding to your notes, and the power mode, can be changed from an app. \
     Everything else changes only in your settings file (jarvis-framework.toml), and some \
     things always ask.";

/// A name this PC does not know at all - `jarvis_asks_first.TOOLS_NOT_ON_LIST`,
/// word for word. NOT the old "not offered in-app by this slice" note: no tool
/// is refused for being raw any more (2026-11-04), so this answer is only for a
/// name the PC has never heard of.
pub(crate) const TOOLS_NOT_ON_LIST: &str =
    "This PC does not know a tool by that name, so nothing was changed.";

const STALE: &str =
    "The connection to Jarvis is catching up, so nothing can be sent until it does.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const READ_TIMEOUT: Duration = Duration::from_secs(15);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

fn missing(code: u16, body: &str) -> bool {
    code == 404
        || (code == 503
            && serde_json::from_str::<serde_json::Value>(body)
                .ok()
                .and_then(|v| v.get("available").and_then(|a| a.as_bool()))
                == Some(false))
}

/// [`get_asks_first`]'s reading of the answer, tested against the contract
/// file (the real `view()`).
pub(crate) fn asks_first_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("groups").is_some_and(|g| g.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status, body) {
        return Ok(serde_json::json!({ "available": false, "why": ASKS_FIRST_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// The body of the browser choice, or why not: only one of [`BROWSER_MODES`].
pub(crate) fn browser_body(mode: &str) -> Result<serde_json::Value, String> {
    if !BROWSER_MODES.contains(&mode) {
        return Err("That is not one of the three choices, so nothing was changed.".to_string());
    }
    Ok(serde_json::json!({ "action": BROWSER_ACTION, "mode": mode }))
}

/// The body of one switch, or why not: only an action on [`SWITCHABLE`], or
/// [`LOCKDOWN`].
pub(crate) fn tier_body(action: &str, ask: bool) -> Result<serde_json::Value, String> {
    if action != LOCKDOWN && action != OFFLINE && !SWITCHABLE.contains(&action) {
        return Err(NOT_ON_LIST.to_string());
    }
    Ok(serde_json::json!({ "action": action, "ask": ask }))
}

/// The three choices of "Allow, ask or block" (2026-12-19), the PC's own
/// words for them (`jarvis_asks_first.CHOICES`).
pub(crate) const CHOICES: [&str; 3] = ["allow", "ask", "block"];

/// The body of one "Allow, ask or block" press, or why not. "allow" is the
/// same loosening as [`tier_body`] with `ask: false`, so it is refused HERE for
/// an action off [`SWITCHABLE`], exactly as before. "ask" and "block" only make
/// Atlas ask more or do less, so any well-formed action name is sent and the PC
/// decides (it refuses anything that is not a row of its page, and the few
/// actions that cannot be blocked).
pub(crate) fn choice_body(action: &str, choice: &str) -> Result<serde_json::Value, String> {
    if !CHOICES.contains(&choice)
        || action == LOCKDOWN
        || action == OFFLINE
        || !plausible_tool_name(action)
    {
        return Err(NOT_ON_LIST.to_string());
    }
    if choice == "allow" && !SWITCHABLE.contains(&action) {
        return Err(NOT_ON_LIST.to_string());
    }
    Ok(serde_json::json!({ "action": action, "choice": choice }))
}

/// The body of one "offer this to the AI model" switch, or why not.
///
/// ON is for any tool on [`TOOLS_SWITCHABLE`] - every tool the AI model can be
/// offered since the owner's decision of 2026-11-04. A name off that list gets
/// the PC's own sentence when it is one of [`TOOLS_NO_SWITCH`] (its own switch
/// decides it), and "does not know that name" otherwise. OFF is unchanged from
/// D4 (2026-11-04): the Tools page may turn OFF anything that is on, including
/// a tool enabled in `[tools].enabled` that this app has no switch row for - so
/// every real tool name is sent, and the PC itself decides (200 and the line is
/// removed, or its own 403 when nothing is on by that name).
pub(crate) fn tool_body(tool: &str, enabled: bool) -> Result<serde_json::Value, String> {
    if !plausible_tool_name(tool) {
        return Err(TOOLS_NOT_ON_LIST.to_string());
    }
    // The master GitHub group switch (2026-11-10) and FULL GITHUB MODE
    // (2026-11-25) are the two names this command accepts although neither is a
    // model tool: the PC writes the twenty names for the group, and the mode is
    // its own PC setting. Both are accepted in both directions; OFF is the same
    // instant "narrow it" change every tool's OFF is.
    if enabled && !ROW_SWITCHES.contains(&tool) && !TOOLS_SWITCHABLE.contains(&tool) {
        if let Some((_, note)) = TOOLS_NO_SWITCH.iter().find(|(name, _)| *name == tool) {
            return Err((*note).to_string());
        }
        return Err(TOOLS_NOT_ON_LIST.to_string());
    }
    Ok(serde_json::json!({ "tool": tool, "enabled": enabled }))
}

/// A name the backend's own `[tools].enabled` writer accepts: a lowercase
/// letter, then lowercase letters, digits or `_` (`rewrite_tools`'s own rule).
/// A malformed name is refused here so no pointless request is sent.
fn plausible_tool_name(tool: &str) -> bool {
    let bytes = tool.as_bytes();
    (2..=61).contains(&bytes.len())
        && bytes[0].is_ascii_lowercase()
        && bytes
            .iter()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || *b == b'_')
}

/// Whether a change is held while the event stream is stale: loosening
/// (a card) and turning the lights setting on (a card) are; making
/// something stricter, and turning the lights setting off, never are.
pub(crate) fn held_on_stale(loosens: bool) -> bool {
    loosens
}

/// A change's answer: the PC's own body on a 2xx (200 done, 202 a card is
/// up), [`ASKS_FIRST_MISSING`] from a PC without the route, and the PC's
/// own sentence otherwise (403 "the PC only", 409, 503).
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.is_object())
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status, body) {
        return Err(ASKS_FIRST_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// Every action and whether it asks first: `GET /api/asks_first`. A read.
#[tauri::command]
pub async fn get_asks_first(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{ASKS_FIRST_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    asks_first_answer(status, &body)
}

async fn post(
    app: &AppHandle,
    path: &str,
    body: serde_json::Value,
) -> Result<serde_json::Value, String> {
    let base = jarvis_base(app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{path}"))
        .headers(jarvis_headers(app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    change_answer(status, &text)
}

fn stale(app: &AppHandle) -> bool {
    app.state::<crate::stream::StreamState>().link().stale
}

/// "Ask me first" on ONE action of the short safe list. Stricter at once and
/// never held; looser raises one card (Windows Hello on the PC) and is held
/// on a stale link.
///
/// With `choice` ("Allow, ask or block", 2026-12-19) the body is
/// [`choice_body`]'s instead, and `ask: false` then means "this press shows
/// an approval card" (running freely, or unblocking), so it is held on a stale
/// link the same way; "Never" and plain "Ask first" are never held.
#[tauri::command]
pub async fn set_asks_first(
    app: AppHandle,
    action: String,
    ask: bool,
    choice: Option<String>,
) -> Result<serde_json::Value, String> {
    let body = match choice.as_deref() {
        Some(c) => choice_body(&action, c)?,
        None => tier_body(&action, ask)?,
    };
    if held_on_stale(!ask) && stale(&app) {
        return Err(STALE.to_string());
    }
    post(&app, TIER_PATH, body).await
}

/// The security level (2026-12-26, `jarvis_security_level.NAME`): Minimal,
/// Moderate or Maximum, sent through the same route as a switch.
pub(crate) const SECURITY_LEVEL: &str = "security_level";
pub(crate) const SECURITY_LEVELS: [&str; 3] = ["minimal", "moderate", "maximum"];

/// The body of a level change, or why not.
pub(crate) fn level_body(level: &str) -> Result<serde_json::Value, String> {
    if !SECURITY_LEVELS.contains(&level) {
        return Err("That is not a security level, so nothing was changed.".to_string());
    }
    Ok(serde_json::json!({ "action": SECURITY_LEVEL, "level": level }))
}

/// Whether a level change is held on a stale link: only one that lowers it
/// (a card). Maximum is the top, so picking it never lowers anything.
pub(crate) fn level_loosens(level: &str, lower: bool) -> bool {
    lower && level != "maximum"
}

/// Change the security level. Higher is at once and never held; lower raises
/// ONE approval card (Windows Hello on the PC) and is held on a stale link.
/// The PC itself decides what lower means - `lower` only says whether to hold.
#[tauri::command]
pub async fn set_security_level(
    app: AppHandle,
    level: String,
    lower: bool,
) -> Result<serde_json::Value, String> {
    let body = level_body(&level)?;
    if held_on_stale(level_loosens(&level, lower)) && stale(&app) {
        return Err(STALE.to_string());
    }
    post(&app, TIER_PATH, body).await
}

/// "Remembering how to use an app" (2026-12-12, `jarvis_asks_first.APP_NOTES_ACTION`):
/// three choices sent through the same route as a switch, as
/// `{"action": APP_NOTES_ACTION, "mode": ...}`, or one saved note forgotten as
/// `{"action": APP_NOTES_ACTION, "forget": id}`. "offer" and "off" are at once
/// and never held; "auto" raises one card on the PC (Windows Hello).
pub(crate) const APP_NOTES_ACTION: &str = "app_notes";
pub(crate) const APP_NOTES_MODES: [&str; 3] = ["offer", "auto", "off"];

/// The body of an app-notes change, or why not: exactly one of a mode from
/// [`APP_NOTES_MODES`] or a note id to forget (letters, digits, `-` or `_`).
pub(crate) fn app_notes_body(
    mode: Option<&str>,
    forget: Option<&str>,
) -> Result<serde_json::Value, String> {
    match (mode, forget) {
        (Some(m), None) if APP_NOTES_MODES.contains(&m) => {
            Ok(serde_json::json!({ "action": APP_NOTES_ACTION, "mode": m }))
        }
        (None, Some(id))
            if !id.is_empty()
                && id.len() <= 64
                && id
                    .chars()
                    .all(|c| c.is_ascii_alphanumeric() || c == '-' || c == '_') =>
        {
            Ok(serde_json::json!({ "action": APP_NOTES_ACTION, "forget": id }))
        }
        _ => Err("That is not one of the three choices, so nothing was changed.".to_string()),
    }
}

/// "Remembering how to use an app": "offer" or "off" at once, never held, and
/// a Forget at once; "auto" raises ONE card on the PC (Windows Hello), so it is
/// held on a stale link.
#[tauri::command]
pub async fn set_app_notes(
    app: AppHandle,
    mode: Option<String>,
    forget: Option<String>,
) -> Result<serde_json::Value, String> {
    let body = app_notes_body(mode.as_deref(), forget.as_deref())?;
    if held_on_stale(mode.as_deref() == Some("auto")) && stale(&app) {
        return Err(STALE.to_string());
    }
    post(&app, TIER_PATH, body).await
}

/// "Reading a website you named": "ask" at once, never held; "app" or "file"
/// raises ONE card on the PC (Windows Hello), so it is held on a stale link.
#[tauri::command]
pub async fn set_browser_trust(app: AppHandle, mode: String) -> Result<serde_json::Value, String> {
    let body = browser_body(&mode)?;
    if held_on_stale(mode != "ask") && stale(&app) {
        return Err(STALE.to_string());
    }
    post(&app, TIER_PATH, body).await
}

/// "Lights, plugs and fans without a card": OFF at once, never held; ON
/// raises ONE approval card on the PC, so it is held on a stale link.
#[tauri::command]
pub async fn set_lights_without_card(
    app: AppHandle,
    enabled: bool,
) -> Result<serde_json::Value, String> {
    if held_on_stale(enabled) && stale(&app) {
        return Err(STALE.to_string());
    }
    post(&app, LIGHTS_PATH, serde_json::json!({ "enabled": enabled })).await
}

/// Offer ONE reading tool to the AI model at all, or stop offering it - a
/// DIFFERENT thing from [`set_asks_first`] (whether the AI model is offered
/// the tool at all, not whether it asks first once offered). `enabled: true`
/// raises ONE approval card that needs Windows Hello on the PC, so it is
/// held on a stale link; `enabled: false` is at once, never held.
#[tauri::command]
pub async fn set_tool_enabled(
    app: AppHandle,
    tool: String,
    enabled: bool,
) -> Result<serde_json::Value, String> {
    let body = tool_body(&tool, enabled)?;
    if held_on_stale(enabled) && stale(&app) {
        return Err(STALE.to_string());
    }
    post(&app, TOOLS_PATH, body).await
}

/// SEVERAL tools ON together (the owner, 2026-12-01): ONE approval card that
/// names every tool, and one Windows Hello. ON only - OFF stays per tool and
/// instant - so it is always held on a stale link. Every name is checked the
/// same way [`set_tool_enabled`] checks one, and one bad name refuses the lot.
#[tauri::command]
pub async fn set_tools_enabled_many(
    app: AppHandle,
    tools: Vec<String>,
) -> Result<serde_json::Value, String> {
    let body = tools_many_body(&tools)?;
    if stale(&app) {
        return Err(STALE.to_string());
    }
    post(&app, TOOLS_PATH, body).await
}

/// `{"tools": [...], "enabled": true}`, or the first refusal a name earns.
pub(crate) fn tools_many_body(tools: &[String]) -> Result<serde_json::Value, String> {
    if tools.is_empty() {
        return Err("Tick at least one ability first.".to_string());
    }
    if tools.len() > 60 {
        return Err("At most 60 abilities on one card - untick a few.".to_string());
    }
    for tool in tools {
        if tool == GITHUB_TOOLS_GROUP || tool == GITHUB_MODE {
            return Err(TOOLS_NOT_ON_LIST.to_string());
        }
        tool_body(tool, true)?;
    }
    Ok(serde_json::json!({ "tools": tools, "enabled": true }))
}

/// The vault organizer's own switch - a separate route from the tool
/// switches (`POST /api/vault/organizer/enabled`). ON is ONE card plus
/// Windows Hello on the PC; OFF is instant. Desktop only.
#[tauri::command]
pub async fn set_vault_organizer_enabled(
    app: AppHandle,
    enabled: bool,
) -> Result<serde_json::Value, String> {
    post(&app, VAULT_PATH, serde_json::json!({ "enabled": enabled })).await
}

#[cfg(test)]
mod tests {
    use super::{
        asks_first_answer, change_answer, choice_body, held_on_stale, tier_body, tool_body,
        tools_many_body, ASKS_FIRST_MISSING, CHOICES, GITHUB_MODE, GITHUB_TOOLS_GROUP, LOCKDOWN,
        NOT_ON_LIST, SWITCHABLE, TOOLS_NOT_ON_LIST, TOOLS_NO_SWITCH, TOOLS_SWITCHABLE,
    };

    /// The real answers, made by `tools/gen_asks_first_cases.py`.
    const CASES: &str = include_str!("../../tests/fixtures/asks-first-cases.json");

    #[test]
    fn a_choice_goes_in_its_own_body_and_running_freely_keeps_the_short_list() {
        assert_eq!(
            choice_body("send_email", "block").unwrap(),
            serde_json::json!({ "action": "send_email", "choice": "block" })
        );
        assert_eq!(choice_body("send_email", "ask").unwrap()["choice"], "ask");
        assert_eq!(
            choice_body("send_email", "allow").unwrap_err(),
            NOT_ON_LIST,
            "running freely is still only the short safe list"
        );
        assert_eq!(
            choice_body(SWITCHABLE[0], "allow").unwrap()["choice"],
            "allow"
        );
        assert!(choice_body("send_email", "maybe").is_err());
        assert!(
            choice_body(LOCKDOWN, "block").is_err(),
            "Lockdown has its own switch"
        );
        assert!(choice_body("Not A Name", "block").is_err());
        let doc: serde_json::Value = serde_json::from_str(CASES).expect("asks-first-cases.json");
        let words: Vec<&str> = doc["cases"]["pc_shipped"]["rules"]["choices"]
            .as_array()
            .expect("the PC names its choices")
            .iter()
            .map(|x| x.as_str().unwrap())
            .collect();
        assert_eq!(words, CHOICES.to_vec());
    }

    #[test]
    fn several_tools_go_in_one_body_and_one_bad_name_refuses_the_lot() {
        let a = TOOLS_SWITCHABLE[0].to_string();
        let b = TOOLS_SWITCHABLE[1].to_string();
        let body = tools_many_body(&[a.clone(), b.clone()]).expect("two good names");
        assert_eq!(
            body,
            serde_json::json!({ "tools": [a, b], "enabled": true })
        );
        assert!(tools_many_body(&[]).is_err());
        assert!(tools_many_body(&[a.clone(), "not_a_tool_here".to_string()]).is_err());
        assert!(tools_many_body(&[a, GITHUB_TOOLS_GROUP.to_string()]).is_err());
    }

    #[test]
    fn every_real_view_is_passed_on_unchanged_and_the_words_match() {
        let doc: serde_json::Value = serde_json::from_str(CASES).expect("asks-first-cases.json");
        for (name, view) in doc["cases"].as_object().expect("cases") {
            let got =
                asks_first_answer(200, &view.to_string()).unwrap_or_else(|e| panic!("{name}: {e}"));
            assert_eq!(&got, view, "{name}");
        }
        let list: Vec<&str> = doc["switchable"]
            .as_array()
            .unwrap()
            .iter()
            .map(|x| x.as_str().unwrap())
            .collect();
        assert_eq!(list, SWITCHABLE.to_vec());
        let tools_list: Vec<&str> = doc["tools_switchable"]
            .as_array()
            .unwrap()
            .iter()
            .map(|x| x.as_str().unwrap())
            .collect();
        assert_eq!(tools_list, TOOLS_SWITCHABLE.to_vec());
        assert_eq!(
            doc["words"]["missing"].as_str().unwrap(),
            ASKS_FIRST_MISSING
        );
        assert_eq!(doc["words"]["not_on_list"].as_str().unwrap(), NOT_ON_LIST);
        assert_eq!(
            doc["words"]["tools_not_on_list"].as_str().unwrap(),
            TOOLS_NOT_ON_LIST
        );
        assert_eq!(doc["words"]["lockdown_action"].as_str().unwrap(), LOCKDOWN);
        // 2026-11-10: the master GitHub group switch's id and words are the
        // PC's own, and the group is a separate object - never an item of the
        // per-tool list, so that list's count does not move for it.
        assert_eq!(
            doc["words"]["github_group"].as_str().unwrap(),
            GITHUB_TOOLS_GROUP
        );
        let group_tools: Vec<&str> = doc["words"]["github_group_tools"]
            .as_array()
            .unwrap()
            .iter()
            .map(|x| x.as_str().unwrap())
            .collect();
        assert_eq!(group_tools.len(), 20, "the group speaks for twenty tools");
        assert_eq!(
            doc["words"]["github_group_title"].as_str().unwrap(),
            "Offer GitHub tools to the AI model"
        );
        assert!(doc["words"]["github_group_what"]
            .as_str()
            .unwrap()
            .contains("every use is still decided by \"Ask me first\""));
        let group = &doc["cases"]["pc_github_group_on"]["tools"]["github_group"];
        assert_eq!(group["id"].as_str().unwrap(), GITHUB_TOOLS_GROUP);
        assert_eq!(group["on"], true);
        assert_eq!(group["on_count"], 20);
        assert_eq!(group["total"], 20);
        let partial = &doc["cases"]["pc_github_group_partial"]["tools"]["github_group"];
        assert_eq!(partial["on"], false, "a partial list is never shown as on");
        assert_eq!(partial["partial"], true);
        assert_eq!(
            doc["cases"]["pc_github_group_card_waiting"]["tools"]["github_group"]["waiting"],
            true
        );
        for case in [
            "pc_shipped",
            "pc_github_group_on",
            "pc_github_group_partial",
        ] {
            let items = doc["cases"][case]["tools"]["items"].as_array().unwrap();
            assert!(
                items
                    .iter()
                    .all(|i| i["id"].as_str().unwrap() != GITHUB_TOOLS_GROUP),
                "{case}: the group is NOT a per-tool item"
            );
        }
        // 2026-11-04: the three no-switch sentences are the PC's own words, so
        // the app can never refuse a name it DOES know with "does not know it".
        let notes = doc["words"]["no_switch_note"].as_object().unwrap();
        for (name, note) in TOOLS_NO_SWITCH {
            assert_eq!(notes[name].as_str().unwrap(), note, "{name}");
        }
        assert_eq!(notes.len(), TOOLS_NO_SWITCH.len());
    }

    #[test]
    fn the_app_notes_choice_and_its_forget_go_by_the_same_route() {
        for mode in super::APP_NOTES_MODES {
            let body = super::app_notes_body(Some(mode), None).unwrap();
            assert_eq!(body["action"], super::APP_NOTES_ACTION);
            assert_eq!(body["mode"], mode);
        }
        let body = super::app_notes_body(None, Some("a1b2c3d4e5f6")).unwrap();
        assert_eq!(body["forget"], "a1b2c3d4e5f6");
        assert!(super::app_notes_body(Some("always"), None).is_err());
        assert!(super::app_notes_body(None, Some("../x")).is_err());
        assert!(super::app_notes_body(None, Some("")).is_err());
        assert!(super::app_notes_body(None, None).is_err());
        assert!(super::app_notes_body(Some("off"), Some("a1")).is_err());
    }

    #[test]
    fn the_browser_choice_goes_by_the_same_route_and_only_three_words_pass() {
        for mode in super::BROWSER_MODES {
            let body = super::browser_body(mode).unwrap();
            assert_eq!(body["action"], super::BROWSER_ACTION);
            assert_eq!(body["mode"], mode);
        }
        assert!(super::browser_body("always").is_err());
        assert!(super::browser_body("").is_err());
        assert!(!super::held_on_stale(false));
        assert!(super::held_on_stale(true));
    }

    #[test]
    fn the_security_level_takes_three_names_and_only_lowering_is_held() {
        for level in super::SECURITY_LEVELS {
            let body = super::level_body(level).unwrap();
            assert_eq!(body["action"], super::SECURITY_LEVEL);
            assert_eq!(body["level"], level);
        }
        assert!(super::level_body("off").is_err());
        assert!(super::level_loosens("moderate", true));
        assert!(!super::level_loosens("moderate", false));
        assert!(
            !super::level_loosens("maximum", true),
            "nothing is above Maximum"
        );
    }

    #[test]
    fn lockdown_goes_by_the_same_route_on_at_once_off_held() {
        let on = tier_body(LOCKDOWN, true).unwrap();
        assert_eq!(on["action"], "lockdown");
        assert_eq!(on["ask"], true);
        assert_eq!(tier_body(LOCKDOWN, false).unwrap()["ask"], false);
        // Turning it on only makes Jarvis ask more: never held. Off is a card.
        assert!(!held_on_stale(false));
        assert!(held_on_stale(true));
    }

    #[test]
    fn every_known_tool_can_be_turned_on_but_anything_on_can_be_turned_off() {
        for t in TOOLS_SWITCHABLE {
            assert!(tool_body(t, false).is_ok());
            assert!(tool_body(t, true).is_ok(), "ON must be sent: {t}");
        }
        // 2026-11-04: the seven raw Tier C tools and the everyday helpers are
        // on the switchable list now - the exact tools that used to be refused.
        for t in [
            "browser_control",
            "shell_exec",
            "read_web_page",
            "connect_account",
            "control_computer",
            "control_phone",
            "rea_investigate",
            "calculator",
            "propose_plan",
            "web_search",
            "plugin_switch",
        ] {
            assert!(tool_body(t, true).is_ok(), "formerly refused: {t}");
            assert!(tool_body(t, false).is_ok(), "OFF must be sent: {t}");
        }
        // The three whose own switch decides it get the PC's own sentence.
        for (name, note) in TOOLS_NO_SWITCH {
            assert_eq!(tool_body(name, true).unwrap_err(), note, "{name}");
            assert!(tool_body(name, false).is_ok(), "OFF is still sent: {name}");
        }
        // A name this PC does not know still says so, in both directions.
        for t in ["plugin_scan", "nonsense"] {
            assert_eq!(tool_body(t, true).unwrap_err(), TOOLS_NOT_ON_LIST, "{t}");
        }
        for t in ["", "Not A Tool", "_tool", "9tool"] {
            assert_eq!(tool_body(t, false).unwrap_err(), TOOLS_NOT_ON_LIST);
            assert_eq!(tool_body(t, true).unwrap_err(), TOOLS_NOT_ON_LIST);
        }
        assert!(held_on_stale(true));
        assert!(!held_on_stale(false));
    }

    #[test]
    fn the_github_group_switch_goes_by_the_same_command_both_ways() {
        // 2026-11-10: the master group switch is accepted by the SAME command
        // and body as a tool, in both directions. ON raises the PC's one card
        // (Windows Hello) and is held on a stale link; OFF is instant.
        let on = tool_body(GITHUB_TOOLS_GROUP, true).unwrap();
        assert_eq!(on["tool"], GITHUB_TOOLS_GROUP);
        assert_eq!(on["enabled"], true);
        let off = tool_body(GITHUB_TOOLS_GROUP, false).unwrap();
        assert_eq!(off["enabled"], false);
        assert!(held_on_stale(true), "ON is loosening: held on a stale link");
        assert!(!held_on_stale(false), "OFF is never held");
        // It is not a model tool and not a per-tool row, so the app must never
        // pretend it is one: the contract's own list does not contain it.
        assert!(!TOOLS_SWITCHABLE.contains(&GITHUB_TOOLS_GROUP));
    }

    #[test]
    fn full_github_mode_goes_by_the_same_command_both_ways() {
        // 2026-11-25: ONE mode row beside the group switch, accepted by the SAME
        // command and body as a tool, in both directions. ON raises the PC's one
        // card (Windows Hello) and is held on a stale link; OFF is instant, from
        // either app, and is never held.
        let on = tool_body(GITHUB_MODE, true).unwrap();
        assert_eq!(on["tool"], "github_mode");
        assert_eq!(on["enabled"], true);
        let off = tool_body(GITHUB_MODE, false).unwrap();
        assert_eq!(off["enabled"], false);
        assert!(held_on_stale(true), "ON is loosening: held on a stale link");
        assert!(!held_on_stale(false), "OFF is never held");
        // It is a mode, not a model tool: the contract's own list has no such id,
        // and it is a different name from the group switch it sits beside.
        assert!(!TOOLS_SWITCHABLE.contains(&GITHUB_MODE));
        assert_ne!(GITHUB_MODE, GITHUB_TOOLS_GROUP);
    }

    #[test]
    fn only_the_short_list_is_sent_and_only_loosening_is_held() {
        for a in SWITCHABLE {
            assert!(tier_body(a, false).is_ok());
            assert!(tier_body(a, true).is_ok());
        }
        for a in [
            "send_email",
            "home_control",
            "wiki_update",
            "loosen_what_asks_first",
            "",
        ] {
            assert_eq!(tier_body(a, false).unwrap_err(), NOT_ON_LIST);
        }
        assert!(held_on_stale(true));
        assert!(!held_on_stale(false));
    }

    #[test]
    fn an_older_pc_says_so_and_a_refusal_is_the_pcs_own_sentence() {
        for code in [404u16, 503] {
            let got = asks_first_answer(code, r#"{"available": false}"#).unwrap();
            assert_eq!(got["why"], ASKS_FIRST_MISSING);
            assert_eq!(
                change_answer(code, r#"{"available": false}"#).unwrap_err(),
                ASKS_FIRST_MISSING
            );
        }
        assert!(asks_first_answer(200, "not json").is_err());
        let refused = change_answer(403, r#"{"ok": false, "error": "The PC only."}"#);
        assert_eq!(refused.unwrap_err(), "The PC only.");
        let up = change_answer(202, r#"{"ok": true, "waiting": true}"#).unwrap();
        assert_eq!(up["waiting"], true);
    }
}
