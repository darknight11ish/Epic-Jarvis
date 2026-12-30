//! The Brain — everything Atlas knows and everything it can do, in one window.
//!
//! The backend exposes fourteen read-only surfaces that this desktop was
//! ignoring entirely: the memory graph, the model catalogue, the compute plan,
//! installed skills, Long Fuse jobs, the undo shelf (retired 2026-12-13), the audit ledger, the
//! content-risk state, the GitHub watchlist, the memory store, proposed facts,
//! the initiative inbox and the parsed config. Every one of them was reachable
//! over HTTP and rendered nowhere.
//!
//! ## Why a fan-out read rather than one command per endpoint
//!
//! Fourteen `#[tauri::command]`s would be fourteen ACL entries granting the
//! same thing — read a read-only endpoint on the local backend. [`brain_read`]
//! is one command over a **fixed allowlist**: a window names sections, not
//! URLs, so it cannot reach an endpoint this file did not decide it may reach.
//! That keeps the grant honest and lets the window ask for six panes in one
//! round trip instead of six.
//!
//! The writes are the opposite: each is its own command with its own
//! permission, because reverting a file, cancelling a job and removing a skill
//! are three different powers and a window that needs one should not get all
//! three. `/api/config` is a read here and a 501 on the server — the write path
//! rewrites the tiers that decide what Atlas may do unattended, and it needs
//! its own review before any UI drives it.
//!
//! ## What this deliberately does not do
//!
//! There is no route here that approves an approval, clears a rush latch or
//! decides anything in bulk. `/api/content-risk` is read-only by design on the
//! server and it stays read-only here: approving a tool description means a
//! person read the full current text, which happens where the scanner runs.

use std::time::Duration;
use tauri::{AppHandle, Manager};

use crate::commands;

pub mod about;
pub mod auto_learn;
pub mod briefing;
// Atlas's own local calendar's desktop half (2026-10-29): the HUD's two write
// bodies, every field capped, and the read's redaction under App lock.
pub mod calendar;
pub mod chatbot;
pub mod conversation_facts;
pub mod decks;
pub mod fact_history;
pub mod feedback;
pub mod focus;
pub mod forget_range;
pub mod form_review;
pub mod goals;
pub mod guardian;
pub mod history;
pub mod history_import;
pub mod inbox_tidy;
pub mod life_log;
pub mod loose_ends;
pub mod offers;
pub mod people;
pub mod photo_reminder;
pub mod pictures;
pub mod profile;
pub mod progress;
pub mod projects;
pub mod promise;
pub mod quiz;
pub mod quiz_cloud;
pub mod retirement;
mod routes;
pub mod schedule;
pub mod shared;
pub mod sources;
pub mod speed_trends;
pub mod support;
pub mod topics;
// The Undo button under an answer that changed something (2026-12-13):
// reads the receipts that answer named, and asks the PC for ONE Undo card.
pub mod undo_change;
pub mod used;
// Watch a video together (2026-12-23): follow a playing video by its captions.
pub mod watch_along;
pub mod widgets;
pub mod workout;
pub mod youtube;
use routes::{first_line, route_for};

/// Reads are small JSON. The graph (`/api/graph`), which walks several SQLite
/// files and a skills directory, used to have a longer budget of its own; the
/// Brain no longer reads it (Galaxy is drawn from the people-and-things list
/// since 2026-09-28 - privacy finding B1, routes.rs), so one budget is left.
const READ_TIMEOUT: Duration = Duration::from_secs(15);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);

/// ONE repeat edit (2026-10-22, the owner's Reminders Phase 2) waits for the
/// PC's `schedule_repeat` approval card - the answer is the 202, and the gate may
/// wait up to 900 s for the owner. Long enough to outlast it, the same shape
/// `focus_presets.rs` uses for its card-gated apply; every other schedule write
/// keeps `WRITE_TIMEOUT`.
const REPEAT_EDIT_TIMEOUT: Duration = Duration::from_secs(1_200);

/// ONE drawing (the owner's Image mode, 2026-10-24; settled 2026-10-25). The
/// PC's worst case for one drawing is the SUM of its five own ceilings, not
/// one measured draw:
///
///   `jarvis_picture_card.unload_lane(timeout=120.0)`  -> 120 s
///   `jarvis_pictures.DRAW_WAIT_S`                     -> 600 s
///   `free_models()`: `POST /free` at `FREE_WAIT_S`    -> 180 s
///   `free_models()`: its `/system_stats` poll deadline -> 180 s
///   `jarvis_picture_card.warm_lane(timeout=600.0)`    -> 600 s
///   = **1,680 s**
///
/// The two 180 s terms are ONE constant used twice: `free_models()` calls
/// `/free` with `timeout=FREE_WAIT_S` and THEN sets
/// `deadline = time.time() + FREE_WAIT_S` to poll `/system_stats`, so letting
/// go of the picture models costs up to 360 s, not 180. The earlier "four
/// ceilings = 1,500 s" figure missed that second wait.
///
/// A read timeout measures SILENCE, and this one request says nothing at all
/// until the whole swap is done, so this budget must outlast that sum: a
/// legitimate slow draw plus the warm-back must never look like a failure.
/// 1,740 s is the sum plus a minute of headroom (and is divisible by 60).
/// `WRITE_TIMEOUT` would give up on a picture that is still coming, so this is
/// the one budget the make call uses; every other pictures command keeps
/// `WRITE_TIMEOUT`.
const PICTURE_TIMEOUT: Duration = Duration::from_secs(1_740);

// ---------------------------------------------------------------------------
// Reading
// ---------------------------------------------------------------------------

/// Reads several backend surfaces at once and returns them keyed by section.
///
/// Every section resolves to an object. A section that failed comes back as
/// `{"available": false, "error": "..."}` rather than being dropped, because a
/// pane that renders nothing and a pane whose backend is missing look identical
/// to the user and should not.
///
/// One failing section never fails the call. These are independent modules on
/// the far side — `jarvis_ledger` being absent is not a reason to leave the
/// model catalogue unrendered.
#[tauri::command]
pub async fn brain_read(
    app: AppHandle,
    sections: Vec<String>,
) -> Result<serde_json::Value, String> {
    let base = commands::jarvis_base(&app);
    let headers = commands::jarvis_headers(&app)?;

    let mut wanted: Vec<(String, &'static str)> = Vec::new();
    for section in sections {
        match route_for(&section) {
            Some(path) => wanted.push((section, path)),
            // A name that is not in the table is a bug in the caller, not a
            // request to be satisfied. Say so loudly rather than silently
            // returning fewer panes than were asked for.
            None => return Err(format!("`{section}` is not a readable Brain section")),
        }
    }
    if wanted.is_empty() {
        return Ok(serde_json::json!({}));
    }

    // Fanned out rather than sequential: these are independent modules behind
    // independent SQLite files, and the graph alone can take seconds. Six panes
    // in series would be six round trips the user waits through.
    //
    // `JoinSet` rather than `futures_util::join_all` because tokio is already a
    // direct dependency and futures-util is only a transitive one — a new
    // top-level crate for one combinator is a new thing to audit and pin.
    // The file guardian's history is hidden whole while App lock or the hidden
    // lists are on, and while hidden the section is not even asked for: the
    // answer is the one sentence brain/guardian.rs owns, and not one file name
    // crosses the loopback wire. The commands next door do the same.
    let hide_guardian = guardian::words_hidden(&app);
    let mut set = tokio::task::JoinSet::new();
    for (section, path) in wanted {
        if hide_guardian && (section == "guardian_history" || section == "tool_history") {
            continue;
        }
        let base = base.clone();
        let headers = headers.clone();
        set.spawn(async move {
            (
                section,
                get_json_status(&base, path, headers, READ_TIMEOUT).await,
            )
        });
    }

    let mut out = serde_json::Map::new();
    while let Some(joined) = set.join_next().await {
        // A panicked read task must not take the other panes with it.
        let (section, result) = match joined {
            Ok(pair) => pair,
            Err(err) => {
                eprintln!("[jarvis] a Brain read task failed to join: {err}");
                continue;
            }
        };
        out.insert(
            section,
            match result {
                Ok(body) => body,
                // `read` tells the window which of two very different things
                // happened, because they need different words and only one
                // of them is worth a Retry: `absent` is a 404 or 503 - this
                // backend does not have the module, a fact about the machine
                // - and `failed` is everything else, a fault that may pass.
                // Before this both arrived as the same grey "not available".
                Err((status, err)) => serde_json::json!({
                    "available": false,
                    "error": err,
                    "read": read_kind(status),
                }),
            },
        );
    }

    // "Windows Hello for memory lists and chat history" (lock.rs): the memory lists come
    // back with their entries taken out until Show has passed Windows Hello.
    // Here rather than in brain.js, so a page script cannot read round it.
    if crate::lock::private_hidden(&app) {
        for (section, body) in out.iter_mut() {
            *body = crate::lock::redact_private(section, std::mem::take(body));
        }
        if let Some(body) = out.get_mut("calendar") {
            *body = calendar::redact_read(std::mem::take(body));
        }
    }
    // The file guardian's history names the owner's own files, so it hides
    // under "Hide memory lists and chat history" AND while App lock is locked -
    // the same pair the Pictures gallery keeps, and `brain/guardian.rs` owns
    // the words. The answer becomes one sentence with no path and no count.
    if hide_guardian {
        out.insert(
            "guardian_history".to_owned(),
            guardian::hidden_answer(guardian::HIDDEN_WORDS),
        );
        // The same switch hides which tools were used and when.
        out.insert(
            "tool_history".to_owned(),
            serde_json::json!({
                "ok": false,
                "withheld": true,
                "why": "Turn off Hide memory lists and chat history to see the tool history.",
                "tools": [],
                "changes": [],
            }),
        );
    }
    Ok(serde_json::Value::Object(out))
}

// ---------------------------------------------------------------------------
// Writing — one command per power
// ---------------------------------------------------------------------------

/// Puts something back. JARVIS-API calls this "the one state-changing thing a
/// phone may drive, because it only ever moves toward a state the owner
/// already had".
///
/// Gated on `StreamState.link().stale`, the same check `decide_approval` in
/// commands.rs has and this one did not. The Brain window can be open with a
/// dead event stream - a sleep/wake, a backend restart, a dropped radio - and
/// `brain.js` only ever read `link.stale` to DISPLAY it, never before firing
/// this command. jarvis-client found and fixed the identical shape on its own
/// side for this exact action (`revert`, commit 44a1202) and named it, in its
/// own comment, "the call JARVIS-API singles out as the one state-changing
/// thing a phone may drive" - the desktop's copy of that same action had no
/// gate at all.
pub(crate) fn require_link_live(app: &AppHandle) -> Result<(), String> {
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err(
            "the event stream is stale, so this cannot be confirmed live - \
             nothing can be sent until it reconnects"
                .to_string(),
        );
    }
    Ok(())
}

/// Cancels a Long Fuse job. Works mid-step, and a cancelled job is not
/// resumable — the UI must say so before it calls this, not after.
#[tauri::command]
pub async fn brain_cancel_job(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    // Held on a stale link (require_link_live): cancelling against a
    // job list that could not be confirmed live risks cancelling one that has
    // already finished or already failed on its own.
    require_link_live(&app)?;
    post(&app, "/api/jobs/cancel", serde_json::json!({ "id": id })).await
}

/// Starts ONE Long Fuse job from the owner's own words (2026-10-30,
/// `jobs-routes.patch`; JARVIS-API section 21.10).
///
/// **This command approves nothing, and cannot.** `kind` is the name of a job
/// body this PC has registered — the window offers only what
/// `GET /api/jobs` reported under `status.handlers`, so a page cannot invent
/// one — and `needs` is the capability list the owner ticked for THIS job. It
/// is sent empty by the Work pane on purpose: a job created here runs with no
/// capabilities frozen and PARKS the moment it needs one, which is what the
/// answer command below is for. There is no route and no argument that widens
/// a frozen set, and no branch here reaches an approval.
///
/// Gated on a live link for the same reason `brain_cancel_job` is: creating a
/// job against a list that could not be confirmed live risks a second copy of
/// one the owner already started.
#[tauri::command]
pub async fn brain_create_job(
    app: AppHandle,
    kind: String,
    text: Option<String>,
    needs: Option<Vec<String>>,
) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    post(
        &app,
        "/api/jobs",
        serde_json::json!({
            "kind": kind,
            "text": text.unwrap_or_default(),
            "needs": needs.unwrap_or_default(),
            "by": "hud",
        }),
    )
    .await
}

/// Answers the ONE grant a parked job is waiting on (2026-10-30,
/// `jobs-routes.patch`; JARVIS-API section 21.10).
///
/// The owner's own yes or no, for one job, arriving where a tool call would
/// have been: the server turns it into that job's single pending grant, which
/// is spent on its next use, so a second ask asks again. It is NOT a standing
/// permission and nothing here writes one — a No fails that job and the next
/// job needing the same action parks and asks again. There is deliberately no
/// list form: one tap approves nothing beyond the one question it names.
///
/// Gated on a live link like every write here: answering a card that could not
/// be confirmed live risks deciding one that has already been answered, or
/// whose job has already finished on its own.
#[tauri::command]
pub async fn brain_answer_job(
    app: AppHandle,
    id: String,
    approved: bool,
) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    post(
        &app,
        "/api/jobs/answer",
        serde_json::json!({ "id": id, "approved": approved, "by": "hud" }),
    )
    .await
}

/// Steers one job in the job list (2026-10-08, JARVIS-API section 118):
/// `pause`, `resume`, `cancel`, `retry`, or answers a question a job stopped
/// on (`input`, where `value` is the owner's answer).
///
/// **This command approves nothing, and cannot.** Resume puts a job back in
/// the queue and Retry tries an interrupted step again; either way every
/// step of that job still raises its own approval card when its turn comes,
/// through the same gate as any ordinary tool call. The one thing the gate
/// would never allow — "approve this and everything after it" — has no route
/// here to call.
///
/// Gated on a live link for the same reason `brain_cancel_job` is: steering a
/// job list that could not be confirmed live risks cancelling or resuming
/// work that has already finished or already failed on its own.
#[tauri::command]
pub async fn brain_task_act(
    app: AppHandle,
    id: String,
    act: String,
    value: Option<String>,
) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    let body = match act.as_str() {
        "pause" | "resume" | "cancel" | "retry" => serde_json::json!({ "id": id, "act": act }),
        // Answering a question the job stopped on. The words go into the job
        // list and never leave the PC.
        "input" => serde_json::json!({ "id": id, "answer": value.unwrap_or_default() }),
        other => {
            return Err(format!(
                "\"{other}\" is not something that can be done to a job; \
                 pause, resume, cancel, retry or answer it"
            ))
        }
    };
    let path = if act == "input" {
        "/api/tasks/input"
    } else {
        "/api/tasks/act"
    };
    post(&app, path, body).await
}

/// Stops a message inside its send window.
///
/// A 409 means it has already gone. That is not an error to retry or a spinner
/// to leave running: there is no unsend after the window closes, and saying
/// otherwise would be the lie the feature exists to avoid. The message reaches
/// the caller verbatim so the UI can say exactly that.
#[tauri::command]
pub async fn brain_cancel_hold(
    app: AppHandle,
    handle: String,
) -> Result<serde_json::Value, String> {
    // Same gate: a 409 ("already gone") is the server's backstop for a race,
    // not a reason to send a cancellation we already know is unfounded
    // because the stream that would confirm the hold is still open cannot be
    // confirmed live.
    require_link_live(&app)?;
    post(
        &app,
        "/api/holds/cancel",
        serde_json::json!({ "handle": handle }),
    )
    .await
}

/// Adds a topic to the GitHub watchlist. Leave `query` empty and the name is
/// the query, which is what the server does with a missing one.
#[tauri::command]
pub async fn brain_watch_add(
    app: AppHandle,
    name: String,
    query: Option<String>,
    min_stars: Option<u32>,
    language: Option<String>,
    notify: Option<bool>,
) -> Result<serde_json::Value, String> {
    // Held on a stale link, as the phone's JarvisRuntime.addWatch is:
    // creating a watch turns something ON (apps security audit L4). Removing
    // one and marking findings read are not held, on either app.
    require_link_live(&app)?;
    let mut body = serde_json::Map::new();
    body.insert("name".into(), serde_json::json!(name));
    if let Some(q) = query.filter(|q| !q.trim().is_empty()) {
        body.insert("query".into(), serde_json::json!(q));
    }
    if let Some(s) = min_stars {
        body.insert("min_stars".into(), serde_json::json!(s));
    }
    if let Some(l) = language.filter(|l| !l.trim().is_empty()) {
        body.insert("language".into(), serde_json::json!(l));
    }
    body.insert("notify".into(), serde_json::json!(notify.unwrap_or(false)));
    post(&app, "/api/watch/add", serde_json::Value::Object(body)).await
}

/// Forgets a topic and everything remembered about it. Destructive in a way the
/// UI must confirm: the server does not keep a copy.
#[tauri::command]
pub async fn brain_watch_remove(app: AppHandle, name: String) -> Result<serde_json::Value, String> {
    post(
        &app,
        "/api/watch/remove",
        serde_json::json!({ "name": name }),
    )
    .await
}

/// Marks the current findings read and returns them.
///
/// A POST rather than a GET, and that is the whole design: a link preview or a
/// prefetch must not be able to clear a week of findings on the owner's behalf.
/// `/api/watch/report` is the peek; this is the consume.
#[tauri::command]
pub async fn brain_watch_seen(
    app: AppHandle,
    topic: Option<String>,
) -> Result<serde_json::Value, String> {
    let mut body = serde_json::Map::new();
    if let Some(t) = topic.filter(|t| !t.trim().is_empty()) {
        body.insert("topic".into(), serde_json::json!(t));
    }
    post(&app, "/api/watch/seen", serde_json::Value::Object(body)).await
}

/// Removes a skill. Removal only — there is deliberately no route that installs
/// one, because installing runs the scanner and the gate inside the module and
/// a client that bypassed both would be the whole attack.
#[tauri::command]
pub async fn brain_remove_skill(app: AppHandle, name: String) -> Result<serde_json::Value, String> {
    post(
        &app,
        "/api/skills/decide",
        serde_json::json!({ "name": name, "remove": true }),
    )
    .await
}

/// Keeps or discards ONE proposed fact.
///
/// The extractor fills this queue on its own, so the queue is the one place
/// the owner ever sees what Atlas wanted to remember about them. One integer
/// id, one decision, and no list form anywhere in this file — forgetting is
/// irreversible and a "keep all" would be an approve-all with another name.
#[tauri::command]
pub async fn brain_memory_decide(
    app: AppHandle,
    id: i64,
    accept: bool,
) -> Result<serde_json::Value, String> {
    // The exact same shape as decide_approval (commands.rs): a decision
    // against a review queue that could have changed since this window last
    // synced. The extractor fills this queue on its own, on a background
    // thread, independent of whatever the Brain window last fetched.
    require_link_live(&app)?;
    post(
        &app,
        "/api/memory/decide",
        serde_json::json!({ "id": id, "accept": accept }),
    )
    .await
}

/// Stops a fact being recalled.
///
/// The server retires rather than deletes: the row stays and stops being
/// current, so the history of what was once true survives. There is no undo,
/// and the UI says so before asking.
///
/// `valid_to`, optional: unix seconds for when the fact actually stopped
/// being true, if that was before now — "I moved in January" told in March.
/// Omitted, the server retires at "now" exactly as it always has.
#[tauri::command]
pub async fn brain_memory_forget(
    app: AppHandle,
    id: i64,
    valid_to: Option<f64>,
) -> Result<serde_json::Value, String> {
    // Gated like brain_memory_decide: this acts on a fact the window drew
    // from a read that may be stale, and forgetting cannot be undone.
    require_link_live(&app)?;
    let mut body = serde_json::json!({ "id": id });
    if let Some(vt) = valid_to {
        body["valid_to"] = serde_json::json!(vt);
    }
    post(&app, "/api/memory/forget", body).await
}

/// "Erase the words" (the owner's decision, 2026-09-24): wipes ONE fact's
/// words from the PC for good and keeps only its dates, so the history shows
/// that something was erased there. Works on a forgotten fact too.
///
/// One integer id, an optional `also_delete_conversation`, and nothing else -
/// the server refuses any other key, so there is no list form. Like forget
/// there is no approval card, and the page asks "are you sure?" first; there
/// is no undo at all.
///
/// `also_delete_conversation` (the owner's decision, 2026-09-27): "Also
/// delete the chat it came from" - a second yes/no the page asks right after
/// the first, since there is no checkbox in `window.confirm`. Omitted (the
/// default), the server behaves exactly as before.
#[tauri::command]
pub async fn brain_memory_erase(
    app: AppHandle,
    id: i64,
    also_delete_conversation: Option<bool>,
) -> Result<serde_json::Value, String> {
    // Held on a stale link, like forget: it acts on a fact the window drew
    // from a read that may be stale, and nothing brings the words back.
    require_link_live(&app)?;
    let mut body = serde_json::json!({ "id": id });
    if let Some(also) = also_delete_conversation {
        body["also_delete_conversation"] = serde_json::json!(also);
    }
    post(&app, "/api/memory/erase", body)
        .await
        .map_err(erase_refusal)
}

/// The erase route's refusals in plain words. A 404 is two different
/// things: "no fact with that id" (nothing left to erase) and a PC whose
/// backend has no such route at all - an older one, where the words are
/// still there. A 501 is an older `jarvis_memory.py`. Everything else is
/// passed on as `post` wrote it.
fn erase_refusal(err: String) -> String {
    if err.starts_with("HTTP 404") && err.contains("no fact with that id") {
        "Atlas had no such fact any more.".to_string()
    } else if err.starts_with("HTTP 404") || err.starts_with("HTTP 501") {
        "Not erased: your PC's Atlas cannot erase words yet - run apply-patches.ps1 \
         on the PC to update it."
            .to_string()
    } else {
        err
    }
}

#[cfg(test)]
mod erase_tests {
    use super::erase_refusal;

    /// A PC without the route must never read as "erased" or "gone".
    #[test]
    fn a_missing_route_is_not_a_missing_fact() {
        assert_eq!(
            erase_refusal("HTTP 404: no fact with that id".into()),
            "Atlas had no such fact any more."
        );
        for old in [
            "HTTP 404: not found",
            "HTTP 404",
            "HTTP 501: this PC's jarvis_memory.py",
        ] {
            assert!(erase_refusal(old.into()).starts_with("Not erased: your PC's Atlas cannot"));
        }
        assert_eq!(
            erase_refusal("HTTP 400: need an integer id".into()),
            "HTTP 400: need an integer id"
        );
    }
}

/// Rewords a fact by superseding it.
///
/// Separate from forget because they are different powers: this one adds a
/// replacement and can be corrected again, that one cannot be undone at all.
///
/// `valid_to`, optional, same meaning as [`brain_memory_forget`]'s: when the
/// fact being replaced stopped being true, if not now.
#[tauri::command]
pub async fn brain_memory_edit(
    app: AppHandle,
    id: i64,
    text: String,
    valid_to: Option<f64>,
) -> Result<serde_json::Value, String> {
    // Gated for the same reason as forget: it retires the fact it rewords.
    require_link_live(&app)?;
    let mut body = serde_json::json!({ "id": id, "text": text });
    if let Some(vt) = valid_to {
        body["valid_to"] = serde_json::json!(vt);
    }
    post(&app, "/api/memory/edit", body).await
}

/// Turns the background learner on or off.
///
/// `JARVIS_EXTRACT` in the environment is a floor this cannot lift, and the
/// server says so in the reply rather than reporting a success it did not
/// achieve — so the UI must render what came back, not what it asked for.
#[tauri::command]
pub async fn brain_memory_learning(
    app: AppHandle,
    enabled: bool,
) -> Result<serde_json::Value, String> {
    // Turning learning ON is held on a stale link (rule 4): the button's
    // label came from a read a stale link cannot confirm, and ON now raises
    // an approval card (learning-asks.patch). OFF is never held - it only
    // narrows what Atlas does, and a stop that refuses when the link is
    // unwell fails exactly when it is wanted.
    if enabled {
        require_link_live(&app)?;
    }
    post(
        &app,
        "/api/memory/learning",
        serde_json::json!({ "enabled": enabled }),
    )
    .await
}

/// Answers the daily overnight-tidy card, and turns the tidy off again.
/// Since 2026-09-28 switching it on starts the overnight tidy
/// (backend/jarvis_tidy.py): once a day it may raise "Still true?" and
/// "Which is true now?" review cards - cards only, no fact changes by
/// itself.
///
/// Independent fields because the card offers independent actions:
/// "enable" sends `enabled`, "stop asking" sends `remind`, and "not now"
/// sends `not_now` (backend/briefing.patch): each "not now" keeps the card
/// quiet on the PC for 1 day, then 7, then 30 (jarvis_backoff.py). An older
/// PC answers it with nothing written - the card then returns tomorrow, as
/// before. "Turn off overnight tidying" sends `enabled: false` alone.
#[tauri::command]
pub async fn brain_memory_sleep_time(
    app: AppHandle,
    enabled: Option<bool>,
    remind: Option<bool>,
    not_now: Option<bool>,
) -> Result<serde_json::Value, String> {
    if enabled.is_none() && remind.is_none() && not_now == Some(true) {
        // "Not now" only makes Atlas quieter, so it is not held on a stale
        // link - the phone sends it the same way (JarvisRuntime.sleepNotNow).
        return post(
            &app,
            "/api/memory/sleep_time",
            serde_json::json!({ "not_now": true }),
        )
        .await;
    }
    if enabled == Some(false) && remind.is_none() && not_now.is_none() {
        // Turning the overnight tidy OFF only makes Atlas do less (no more
        // nightly cards), so, like "not now", it is never held on a stale
        // link (2026-09-28; the phone's JarvisRuntime.setSleepTime agrees).
        return post(
            &app,
            "/api/memory/sleep_time",
            serde_json::json!({ "enabled": false }),
        )
        .await;
    }
    // Gated like brain_memory_decide above: this answers a card the Brain
    // drew from a read that may be stale, and the phone refuses the same
    // answer while its link is stale (JarvisRuntime.setSleepTime).
    require_link_live(&app)?;
    let mut body = serde_json::json!({});
    if let Some(e) = enabled {
        body["enabled"] = serde_json::json!(e);
    }
    if let Some(r) = remind {
        body["remind"] = serde_json::json!(r);
    }
    post(&app, "/api/memory/sleep_time", body).await
}

/// "Both are true": the third answer on a correction card
/// (memory-intake.patch). Keeps the new fact AND leaves the old one current -
/// nothing is retired or deleted. One proposal id, one decision, exactly like
/// [`brain_memory_decide`], and gated on a live link the same way. The window
/// offers it only on a card whose `keep_both_ok` is true, which only a
/// patched backend sends.
#[tauri::command]
pub async fn brain_memory_keep_both(app: AppHandle, id: i64) -> Result<serde_json::Value, String> {
    require_link_live(&app)?;
    post(
        &app,
        "/api/memory/keep_both",
        serde_json::json!({ "id": id }),
    )
    .await
}

/// Every fact and every pending proposal, saved to a file the owner picks.
///
/// A command rather than a read section because it is large and wanted rarely;
/// putting it in the section table would fetch the whole store every time the
/// pane opened.
///
/// A FILE, not the clipboard. It used to be copied to the clipboard, and
/// Windows can sync the clipboard to the owner's other devices through their
/// Microsoft account ("Sync across your devices") - so everything Atlas knows
/// about the owner could leave the machine with nobody deciding it should
/// (rule 1). The standard Windows "Save as" dialog is opened here, by the app,
/// so the window itself gets no file access at all; the only file written is
/// the one the owner named in that dialog.
///
/// Returns `{"saved": <path>, "facts": <count>}`, or `{"cancelled": true}`
/// when the owner closed the dialog. The facts themselves never go back to
/// the window.
#[tauri::command]
pub async fn brain_memory_export(app: AppHandle) -> Result<serde_json::Value, String> {
    // Every fact at once: held while the memory lists are hidden (lock.rs).
    crate::lock::require_private_shown(&app)?;
    let base = commands::jarvis_base(&app);
    let headers = commands::jarvis_headers(&app)?;
    // Read first: a backend that cannot answer is said before a dialog opens.
    let export = get_json(&base, "/api/memory/export", headers, READ_TIMEOUT).await?;
    let count = export
        .get("facts")
        .and_then(|f| f.as_array())
        .map_or(0, Vec::len);
    let text = serde_json::to_string_pretty(&export)
        .map_err(|e| format!("could not write the export as JSON: {e}"))?;
    let name = export_file_name(unix_now());
    let (tx, rx) = tokio::sync::oneshot::channel();
    // Its own thread: the dialog needs a single-threaded COM apartment, which
    // a shared runtime worker thread cannot promise.
    std::thread::spawn(move || {
        let _ = tx.send(save_dialog::pick(&name));
    });
    let picked = rx
        .await
        .map_err(|_| "the save dialog closed unexpectedly".to_string())??;
    let Some(path) = picked else {
        return Ok(serde_json::json!({ "cancelled": true }));
    };
    std::fs::write(&path, text).map_err(|e| format!("could not save {}: {e}", path.display()))?;
    Ok(serde_json::json!({ "saved": path.display().to_string(), "facts": count }))
}

fn unix_now() -> u64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map_or(0, |d| d.as_secs())
}

/// The name the dialog suggests: `jarvis-memory-2026-09-23.json` (UTC date).
fn export_file_name(unix_seconds: u64) -> String {
    // Days since 1970-01-01 to a civil date (Howard Hinnant's algorithm), so
    // no date crate is pulled in for one file name.
    let days = (unix_seconds / 86_400) as i64;
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z - era * 146_097;
    let yoe = (doe - doe / 1_460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = yoe + era * 400 + i64::from(m <= 2);
    format!("jarvis-memory-{y:04}-{m:02}-{d:02}.json")
}

/// What a "Save as" dialog offers: its file type, extension and title.
pub(crate) struct SaveAs {
    pub name: &'static str,
    pub spec: &'static str,
    pub ext: &'static str,
    pub title: &'static str,
}

/// The memory export's dialog.
pub(crate) const JSON_FILE: SaveAs = SaveAs {
    name: "JSON file",
    spec: "*.json",
    ext: "json",
    title: "Save everything Atlas remembers",
};

/// The Windows "Save as" dialog, and nothing else.
#[cfg(windows)]
pub(crate) mod save_dialog {
    use super::SaveAs;
    use std::path::PathBuf;
    use windows::core::{HSTRING, PCWSTR};
    use windows::Win32::Foundation::ERROR_CANCELLED;
    use windows::Win32::System::Com::{
        CoCreateInstance, CoInitializeEx, CoTaskMemFree, CoUninitialize, CLSCTX_INPROC_SERVER,
        COINIT_APARTMENTTHREADED, COINIT_DISABLE_OLE1DDE,
    };
    use windows::Win32::UI::Shell::Common::COMDLG_FILTERSPEC;
    use windows::Win32::UI::Shell::{
        FileSaveDialog, IFileSaveDialog, FOS_FORCEFILESYSTEM, FOS_OVERWRITEPROMPT,
        SIGDN_FILESYSPATH,
    };

    /// A support chat's transcript ("Export transcript", brain/support.rs).
    pub(crate) const TEXT_FILE: SaveAs = SaveAs {
        name: "Text file",
        spec: "*.txt",
        ext: "txt",
        title: "Save the support chat's transcript",
    };

    /// `Ok(None)` when the owner cancelled.
    pub fn pick(suggested: &str) -> Result<Option<PathBuf>, String> {
        pick_as(suggested, &super::JSON_FILE)
    }

    /// The dialog for `kind`. `Ok(None)` when the owner cancelled.
    pub fn pick_as(suggested: &str, kind: &SaveAs) -> Result<Option<PathBuf>, String> {
        // SAFETY: plain COM calls on this thread, which is ours alone and is
        // initialised as a single-threaded apartment first. Every pointer
        // handed out by COM is released: the interfaces by their Drop, the
        // path string by CoTaskMemFree.
        unsafe {
            let init = CoInitializeEx(None, COINIT_APARTMENTTHREADED | COINIT_DISABLE_OLE1DDE);
            if init.is_err() {
                return Err(format!("could not open the save dialog: {init:?}"));
            }
            let out = show(suggested, kind);
            CoUninitialize();
            out
        }
    }

    unsafe fn show(suggested: &str, kind: &SaveAs) -> Result<Option<PathBuf>, String> {
        let fail = |e: windows::core::Error| format!("the save dialog failed: {e}");
        let dialog: IFileSaveDialog =
            CoCreateInstance(&FileSaveDialog, None, CLSCTX_INPROC_SERVER).map_err(fail)?;
        // Kept alive until the dialog has read them: the filter holds bare
        // pointers into these two strings.
        let name = HSTRING::from(kind.name);
        let spec = HSTRING::from(kind.spec);
        let types = [COMDLG_FILTERSPEC {
            pszName: PCWSTR(name.as_ptr()),
            pszSpec: PCWSTR(spec.as_ptr()),
        }];
        dialog.SetFileTypes(&types).map_err(fail)?;
        dialog
            .SetDefaultExtension(&HSTRING::from(kind.ext))
            .map_err(fail)?;
        dialog.SetTitle(&HSTRING::from(kind.title)).map_err(fail)?;
        dialog
            .SetFileName(&HSTRING::from(suggested))
            .map_err(fail)?;
        let options = dialog.GetOptions().map_err(fail)?;
        dialog
            .SetOptions(options | FOS_OVERWRITEPROMPT | FOS_FORCEFILESYSTEM)
            .map_err(fail)?;
        if let Err(e) = dialog.Show(None) {
            if e.code() == ERROR_CANCELLED.to_hresult() {
                return Ok(None);
            }
            return Err(fail(e));
        }
        let item = dialog.GetResult().map_err(fail)?;
        let raw = item.GetDisplayName(SIGDN_FILESYSPATH).map_err(fail)?;
        let path = raw.to_string();
        CoTaskMemFree(Some(raw.0 as *const _));
        path.map(|p| Some(PathBuf::from(p)))
            .map_err(|e| format!("the chosen file name could not be read: {e}"))
    }
}

/// Not Windows: this app is only built for Windows; say so rather than guess.
#[cfg(not(windows))]
pub(crate) mod save_dialog {
    use super::SaveAs;

    pub(crate) const TEXT_FILE: SaveAs = SaveAs {
        name: "Text file",
        spec: "*.txt",
        ext: "txt",
        title: "Save the support chat's transcript",
    };

    pub fn pick(_suggested: &str) -> Result<Option<std::path::PathBuf>, String> {
        Err("saving the memory export needs the Windows save dialog".to_string())
    }

    pub fn pick_as(_suggested: &str, _kind: &SaveAs) -> Result<Option<std::path::PathBuf>, String> {
        Err("saving a file needs the Windows save dialog".to_string())
    }
}

#[cfg(test)]
mod export_name_tests {
    use super::export_file_name;

    #[test]
    fn the_suggested_name_carries_the_date() {
        assert_eq!(export_file_name(0), "jarvis-memory-1970-01-01.json");
        // 2026-09-23 12:00:00 UTC
        assert_eq!(
            export_file_name(1_790_164_800),
            "jarvis-memory-2026-09-23.json"
        );
        // A leap day.
        assert_eq!(
            export_file_name(1_709_208_000),
            "jarvis-memory-2024-02-29.json"
        );
    }
}

/// What Atlas believed at a past moment, right or wrong.
///
/// The transaction-time half of the bi-temporal store. `valid_from`/`valid_to`
/// say when a fact was true; `created`/`retired_at` say when this machine
/// thought so. A fact learned on Tuesday and retired on Friday belongs in
/// Wednesday's answer and not in today's, and only the second pair can tell
/// you that.
///
/// Its own command rather than a `brain_read` section because the section
/// table maps a name to a fixed path with no parameters — deliberately, so the
/// grant is auditable by reading one array. Rather than let a window append a
/// query string to an allowlisted path, the timestamp is formatted here, from
/// an `f64` that cannot carry anything but a number.
///
/// Read-only in both directions: the server returns the rows and offers no way
/// to change them, because the past is not editable.
#[tauri::command]
pub async fn brain_memory_as_of(app: AppHandle, when: f64) -> Result<serde_json::Value, String> {
    // NaN and the infinities format as "NaN" and "inf", which the server would
    // reject as unparseable and answer with today's facts instead — the wrong
    // answer rendered under an "as of" banner, which is worse than an error.
    if !when.is_finite() || when <= 0.0 {
        return Err(format!("{when} is not a moment in time"));
    }
    // The same facts in another shape: held while the lists are hidden.
    crate::lock::require_private_shown(&app)?;
    let base = commands::jarvis_base(&app);
    let headers = commands::jarvis_headers(&app)?;
    // Whole seconds. Sub-second precision means nothing here and a float in
    // exponential notation would not survive the server's float() intact.
    let path = format!("/api/memory/facts?known_at={:.0}", when);
    get_json(&base, &path, headers, READ_TIMEOUT).await
}

/// Installs, switches or rolls back a model.
///
/// Three routes behind one command because they are one power — deciding which
/// weights answer the owner's questions — and splitting them would let a
/// capability file grant `switch` while withholding `rollback`, which is the
/// wrong way round: rollback is the safe direction and is tier `auto` on the
/// server precisely so it never waits.
///
/// Install returns **202** and reports progress as `model` events; the caller
/// must treat a 202 as "started", not "done".
#[tauri::command]
pub async fn brain_model(
    app: AppHandle,
    action: String,
    reference: Option<String>,
) -> Result<serde_json::Value, String> {
    // Rule 4: nothing acts on a stale link. Switch and install only raise a
    // card, but they raise it against a model list this window read from a
    // link that has stopped updating; rollback is tier `auto` and acts at
    // once, which is the stronger reason. The phone's canAct gate is the same.
    require_link_live(&app)?;
    let path = match action.as_str() {
        "install" => "/api/models/install",
        "switch" => "/api/models/switch",
        "rollback" => "/api/models/rollback",
        // Removing a model (2026-12-21): raises one card; the PC refuses a
        // loaded or in-use model before the card exists.
        "remove" => "/api/models/remove",
        other => return Err(format!("`{other}` is not a model action")),
    };
    let body = match (&action[..], reference) {
        ("rollback", _) => serde_json::json!({}),
        (_, Some(r)) if !r.trim().is_empty() => serde_json::json!({ "ref": r }),
        _ => return Err(format!("{action} needs a model reference")),
    };
    post(&app, path, body).await
}

// ---------------------------------------------------------------------------
// The model advisor (2026-10-28)
// ---------------------------------------------------------------------------

/// The model advisor's four POST budgets. They are different jobs, so they get
/// different waits, each from what the PC has to do before it can answer:
///
/// * `check` asks the PC to look on Hugging Face, so the wait is the internet —
///   the same 120 s the desktop gives every other network command
///   (`invoke-budget.js`'s `NETWORK_BUDGET_MS`).
/// * `recommend` asks the PC to work out preset changes; `opinion` asks again
///   with the owner's own words, which the PC classifies with deterministic
///   rules (no model is asked what they meant) — so the opinion gets the longer
///   of the two.
/// * `benchmark` loads a model on the graphics card and measures it: minutes of
///   real work rather than a wait. Nine minutes is the ceiling for a wedged run,
///   not an expected wait. The page's own budget is a little longer again, so
///   the PC's honest refusal arrives before the page gives up on it.
const CHECK_TIMEOUT: Duration = Duration::from_secs(120);
const RECOMMEND_TIMEOUT: Duration = Duration::from_secs(90);
const OPINION_TIMEOUT: Duration = Duration::from_secs(150);
const BENCHMARK_TIMEOUT: Duration = Duration::from_secs(540);

/// A note to Atlas about a proposed preset change is a sentence or two, not an
/// essay. Longer than this is not something the owner typed into the box, so it
/// is refused here rather than sent.
const OPINION_MAX_CHARS: usize = 2_000;

/// Looks for newer models, measures one that is already installed, and asks what
/// the focus presets should change to — then asks again with the owner's own
/// opinion (the owner's request of 2026-10-28: *"a one click check for new models
/// button … give me a card to approve a download and a bench mark testing
/// locally, then it will recommend changing the presets … and i can approve or
/// give my opinion"*).
///
/// Four routes behind ONE command and a fixed allowlist of action names, so the
/// window names an action and never a URL — the same shape [`brain_model`] uses
/// for its three. **Nothing here downloads or applies anything.** A download is
/// the EXISTING carded `/api/models/install` ([`brain_model`]) and applying a
/// preset is the EXISTING carded `/api/work/apply` (`focus_presets.rs`), so this
/// command adds no power to change the machine: it only asks questions.
///
/// `check` is the one action that leaves the PC (a Hugging Face lookup, sent by
/// the PC's own advisor) and it carries nothing about the owner — the body is
/// empty. Nothing here logs the pairing token, and `opinion`'s words are never
/// logged either.
#[tauri::command]
pub async fn brain_model_recommend(
    app: AppHandle,
    action: String,
    reference: Option<String>,
    text: Option<String>,
) -> Result<serde_json::Value, String> {
    let (path, body, budget) = model_recommend_request(&action, reference, text)?;
    // Rule 4: nothing acts on a stale link. Benchmarking loads a model on the
    // graphics card, which is an action, so it is held. A lookup is not: it
    // changes nothing here, and refusing a question because the event stream is
    // catching up would be a refusal about the wrong thing — the request's own
    // failure is said plainly instead.
    if action == "benchmark" {
        require_link_live(&app)?;
    }
    post_with(&app, path, body, budget).await
}

/// The benchmark choices box (2026-12-16; the owner: "Add to the PR now"):
/// opens the chat window and puts ONE benchmark sentence in its box, for the
/// owner to read and send. It sends nothing, starts nothing and raises no card;
/// the PC's own chat door checks every size when the owner sends it. The page
/// builds the sentence from fixed words (src/bench-choices.js), so anything
/// else is refused here rather than put in front of the owner as if the box
/// had written it.
#[tauri::command]
pub fn brain_bench_in_chat(app: AppHandle, text: String) -> Result<(), String> {
    use tauri::Emitter;
    let words = bench_chat_words(&text)?;
    crate::windows::show_hud(&app)?;
    app.emit_to(crate::HUD_LABEL, crate::events::PREFILL_CHAT, words)
        .map_err(|e| format!("could not put that in the chat box: {e}"))
}

/// The longest sentence the box can build, with room to spare.
const BENCH_CHAT_MAX_CHARS: usize = 200;

/// A benchmark sentence as the choices box builds it, or why not.
fn bench_chat_words(text: &str) -> Result<String, String> {
    let t = text.split_whitespace().collect::<Vec<_>>().join(" ");
    let plain = t
        .chars()
        .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || matches!(c, ' ' | ',' | '-'));
    if t.is_empty()
        || t.chars().count() > BENCH_CHAT_MAX_CHARS
        || !plain
        || !t.starts_with("run the ")
        || !t.contains(" suite")
    {
        return Err("that is not a benchmark the choices box builds".to_string());
    }
    Ok(t)
}

/// "Ask Atlas about this" on one entry of the change log ("What's new"): opens
/// the chat window and puts the question in its box. Like
/// [`brain_bench_in_chat`] it sends nothing; the owner presses Send. The
/// sentence is built here from the entry's title and date, so the page cannot
/// put any other words there.
#[tauri::command]
pub fn brain_ask_about_update(app: AppHandle, title: String, date: String) -> Result<(), String> {
    use tauri::Emitter;
    let words = change_log_question(&title, &date)?;
    crate::windows::show_hud(&app)?;
    app.emit_to(crate::HUD_LABEL, crate::events::PREFILL_CHAT, words)
        .map_err(|e| format!("could not put that in the chat box: {e}"))
}

/// The question about one change-log entry, or why not. The same sentence the
/// phone builds (`WhatsNew.question`) and `jarvis_atlas_facts.py` recognises.
fn change_log_question(title: &str, date: &str) -> Result<String, String> {
    let title = title
        .chars()
        .map(|c| if c.is_control() { ' ' } else { c })
        .collect::<String>()
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ");
    let date_ok = date.len() <= 10 && date.chars().all(|c| c.is_ascii_digit() || c == '-');
    if title.is_empty() || title.chars().count() > 300 || !date_ok {
        return Err("that is not an entry of the change log".to_string());
    }
    let date = if date.is_empty() { "no date" } else { date };
    Ok(format!(
        "Tell me about the change log entry \"{title}\" ({date})."
    ))
}

#[cfg(test)]
mod change_log_question_tests {
    use super::change_log_question;

    #[test]
    fn builds_one_line_and_refuses_junk() {
        assert_eq!(
            change_log_question("Test\nthis model", "2026-12-21").unwrap(),
            "Tell me about the change log entry \"Test this model\" (2026-12-21)."
        );
        assert!(change_log_question("  ", "2026-12-21").is_err());
        assert!(change_log_question("A title", "tomorrow").is_err());
    }
}

/// What one advisor action sends, checked before a request is built: the exact
/// route, the body, and the wait. Pure, so the contract can be asserted without
/// a window, a Tauri app or a network.
fn model_recommend_request(
    action: &str,
    reference: Option<String>,
    text: Option<String>,
) -> Result<(&'static str, serde_json::Value, Duration), String> {
    match action {
        "check" => Ok(("/api/models/check", serde_json::json!({}), CHECK_TIMEOUT)),
        "recommend" => Ok((
            "/api/presets/recommend",
            serde_json::json!({}),
            RECOMMEND_TIMEOUT,
        )),
        "benchmark" => {
            let reference = reference.unwrap_or_default().trim().to_string();
            if reference.is_empty() {
                return Err("a benchmark needs the name of the model to measure".to_string());
            }
            // A model reference is a name and a tag, not a paragraph.
            if reference.chars().count() > 200 {
                return Err("that model name is too long to be one".to_string());
            }
            Ok((
                "/api/models/benchmark",
                serde_json::json!({ "ref": reference }),
                BENCHMARK_TIMEOUT,
            ))
        }
        "opinion" => {
            let words = text.unwrap_or_default().trim().to_string();
            if words.is_empty() {
                return Err("type what you think first — an empty note changes nothing".to_string());
            }
            if words.chars().count() > OPINION_MAX_CHARS {
                return Err(format!(
                    "that note is longer than {OPINION_MAX_CHARS} characters — shorten it and try again"
                ));
            }
            Ok((
                "/api/presets/recommend/opinion",
                serde_json::json!({ "text": words }),
                OPINION_TIMEOUT,
            ))
        }
        other => Err(format!("`{other}` is not a model recommendation action")),
    }
}

// ---------------------------------------------------------------------------
// Plumbing
// ---------------------------------------------------------------------------

/// `"absent"` for a 404 or a 503 (the backend does not have this module),
/// `"failed"` for anything else, including no answer at all.
fn read_kind(status: Option<u16>) -> &'static str {
    match status {
        Some(404) | Some(503) => "absent",
        _ => "failed",
    }
}

/// [`get_json`], keeping the HTTP status of a refusal so [`brain_read`] can
/// tell a missing module from a fault. `None` when there was no answer.
async fn get_json_status(
    base: &str,
    path: &str,
    headers: reqwest::header::HeaderMap,
    budget: Duration,
) -> Result<serde_json::Value, (Option<u16>, String)> {
    let client = reqwest::Client::builder()
        .connect_timeout(READ_TIMEOUT)
        .timeout(budget)
        .no_proxy()
        // Never follow a redirect: reqwest would carry X-Jarvis-Token to
        // wherever it points (apps security audit L1).
        .redirect(reqwest::redirect::Policy::none())
        .build()
        .map_err(|e| (None, format!("could not build an HTTP client: {e}")))?;
    let response = client
        .get(format!("{base}{path}"))
        .headers(headers)
        .send()
        .await
        .map_err(|e| {
            let why = if e.is_connect() {
                format!("could not reach the Atlas server at {base}")
            } else if e.is_timeout() {
                format!("{path} did not answer within {}s", budget.as_secs())
            } else {
                format!("{path}: {e}")
            };
            (None, why)
        })?;
    let status = response.status();
    if !status.is_success() {
        let body = response.text().await.unwrap_or_default();
        return Err((
            Some(status.as_u16()),
            format!(
                "{path} answered HTTP {}{}",
                status.as_u16(),
                first_line(&body)
            ),
        ));
    }
    response
        .json()
        .await
        .map_err(|e| (None, format!("{path} returned something unreadable: {e}")))
}

/// A GET that refuses to treat an error body as data.
///
/// The status is checked before the body is parsed, because this server answers
/// perfectly valid JSON on a 401 and a 500. Parsing that into a pane would
/// render an authoritative-looking empty ledger over a request that was
/// refused.
async fn get_json(
    base: &str,
    path: &str,
    headers: reqwest::header::HeaderMap,
    budget: Duration,
) -> Result<serde_json::Value, String> {
    get_json_status(base, path, headers, budget)
        .await
        .map_err(|(_, why)| why)
}

/// A POST that hands the server's own words back on failure.
///
/// The 409s matter here: "already decided", "already sent", "already gone". The
/// UI is asked to say what happened rather than show a generic failure, so the
/// status code and the body both survive into the error string.
async fn post(
    app: &AppHandle,
    path: &str,
    body: serde_json::Value,
) -> Result<serde_json::Value, String> {
    post_with(app, path, body, WRITE_TIMEOUT).await
}

/// [`post`] with a wait of its own.
///
/// A lookup or a benchmark is not an ordinary write and must not be cut off at
/// the 20 s every other write gets: [`brain_model_recommend`]'s four actions say
/// their own budgets (see [`CHECK_TIMEOUT`]). Everything else about the request
/// and the failure wording is [`post`]'s, unchanged.
async fn post_with(
    app: &AppHandle,
    path: &str,
    body: serde_json::Value,
    budget: Duration,
) -> Result<serde_json::Value, String> {
    let base = commands::jarvis_base(app);
    let client = reqwest::Client::builder()
        .connect_timeout(READ_TIMEOUT)
        .timeout(budget)
        .no_proxy()
        // Never follow a redirect: reqwest would carry X-Jarvis-Token to
        // wherever it points (apps security audit L1).
        .redirect(reqwest::redirect::Policy::none())
        .build()
        .map_err(|e| format!("could not build an HTTP client: {e}"))?;
    let response = client
        .post(format!("{base}{path}"))
        .headers(commands::jarvis_headers(app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("could not reach the Atlas server at {base}")
            } else if e.is_timeout() {
                format!("{path} did not answer within {}s", budget.as_secs())
            } else {
                format!("{path} failed: {e}")
            }
        })?;
    let status = response.status();
    let text = response.text().await.unwrap_or_default();
    if !status.is_success() {
        return Err(format!("HTTP {}{}", status.as_u16(), first_line(&text)));
    }
    Ok(serde_json::from_str(&text)
        .unwrap_or_else(|_| serde_json::json!({ "ok": true, "status": status.as_u16() })))
}

#[cfg(test)]
mod bench_chat_tests {
    use super::*;

    /// Every sentence the choices box can build, from the shared table, is
    /// accepted as it is; anything else is refused.
    #[test]
    fn the_box_sentences_pass_and_nothing_else_does() {
        let doc: serde_json::Value =
            serde_json::from_str(include_str!("../../../contract/bench-choices.json")).unwrap();
        for case in doc["cases"].as_array().unwrap() {
            let s = case["sentence"].as_str().unwrap();
            assert_eq!(bench_chat_words(s).unwrap(), s);
        }
        for bad in [
            "",
            "delete my files",
            "run the suite; then email everyone",
            "Run the coding suite",
            "run the coding suite and send https://x.y",
        ] {
            assert!(bench_chat_words(bad).is_err(), "{bad} was accepted");
        }
        assert!(bench_chat_words(&format!("run the {} suite", "a".repeat(300))).is_err());
    }
}

#[cfg(test)]
mod model_recommend_tests {
    use super::*;

    /// The four routes are the contract the backend half builds against, written
    /// down once. A renamed route on either side fails here rather than in a
    /// window nobody is looking at.
    #[test]
    fn every_action_posts_its_own_route_and_nothing_else() {
        assert_eq!(
            model_recommend_request("check", None, None).unwrap().0,
            "/api/models/check"
        );
        assert_eq!(
            model_recommend_request("recommend", None, None).unwrap().0,
            "/api/presets/recommend"
        );
        assert_eq!(
            model_recommend_request("benchmark", Some("qwen3:8b".into()), None)
                .unwrap()
                .0,
            "/api/models/benchmark"
        );
        assert_eq!(
            model_recommend_request("opinion", None, Some("use the smaller one".into()))
                .unwrap()
                .0,
            "/api/presets/recommend/opinion"
        );
        // The three writes that DO change the machine are not reachable here:
        // they are the existing carded commands (brain_model, apply_focus_preset)
        // and stay there, so this command can never become a second, uncarded
        // road to a download or an applied preset.
        for action in ["install", "switch", "rollback", "apply", "download", ""] {
            assert!(
                model_recommend_request(action, Some("qwen3:8b".into()), None).is_err(),
                "`{action}` was offered through the advisor"
            );
        }
    }

    /// Only the field each action needs is sent: no `ref` on a lookup, no free
    /// text on a benchmark, and the owner's note trimmed rather than padded.
    #[test]
    fn each_body_carries_only_its_own_field() {
        let (_, check, _) =
            model_recommend_request("check", Some("ignored:1b".into()), None).unwrap();
        assert_eq!(check, serde_json::json!({}));
        let (_, recommend, _) = model_recommend_request("recommend", None, None).unwrap();
        assert_eq!(recommend, serde_json::json!({}));
        let (_, benchmark, _) = model_recommend_request(
            "benchmark",
            Some("  qwen3:8b  ".into()),
            Some("ignore me".into()),
        )
        .unwrap();
        assert_eq!(benchmark, serde_json::json!({ "ref": "qwen3:8b" }));
        let (_, opinion, _) = model_recommend_request(
            "opinion",
            Some("qwen3:8b".into()),
            Some("  slower is fine\n".into()),
        )
        .unwrap();
        assert_eq!(opinion, serde_json::json!({ "text": "slower is fine" }));
    }

    /// A missing or empty name, an empty note and an essay are refused before a
    /// request is built, with words the window can show as they are.
    #[test]
    fn what_cannot_be_sent_is_refused_before_it_is_built() {
        assert!(model_recommend_request("benchmark", None, None).is_err());
        assert!(model_recommend_request("benchmark", Some("   ".into()), None).is_err());
        assert!(
            model_recommend_request("benchmark", Some("x".repeat(201)), None).is_err(),
            "a 201-character model name was sent"
        );
        assert!(model_recommend_request("opinion", None, None).is_err());
        assert!(model_recommend_request("opinion", None, Some("\n\t ".into())).is_err());
        assert!(
            model_recommend_request("opinion", None, Some("x".repeat(OPINION_MAX_CHARS + 1)))
                .is_err(),
            "an over-long note was sent"
        );
        // The boundary itself is allowed, so the cap cannot drift downwards.
        assert!(
            model_recommend_request("opinion", None, Some("x".repeat(OPINION_MAX_CHARS))).is_ok()
        );
    }

    /// A benchmark is minutes of work and the page must not give up before the
    /// PC does; a lookup must not be bounded like one.
    #[test]
    fn the_waits_are_sized_for_the_work_each_action_does() {
        assert!(
            BENCHMARK_TIMEOUT > CHECK_TIMEOUT,
            "a benchmark is bounded like an internet lookup"
        );
        assert!(
            BENCHMARK_TIMEOUT.as_secs() >= 300,
            "a model load plus a measurement can take minutes"
        );
        assert!(
            CHECK_TIMEOUT.as_secs() >= 60,
            "a Hugging Face lookup is not a loopback read"
        );
        // The benchmark is the only action that touches the graphics card, so
        // it is the only one held on a stale link (see brain_model_recommend).
        assert_eq!(OPINION_MAX_CHARS, 2_000);
    }
}

#[cfg(test)]
mod read_kind_tests {
    use super::read_kind;

    /// A missing module is a fact, not a fault: no Retry for it.
    #[test]
    fn a_404_or_503_is_absent_and_anything_else_failed() {
        assert_eq!(read_kind(Some(404)), "absent");
        assert_eq!(read_kind(Some(503)), "absent");
        assert_eq!(read_kind(Some(500)), "failed");
        assert_eq!(read_kind(Some(401)), "failed");
        assert_eq!(read_kind(None), "failed");
    }
}

#[cfg(test)]
mod picture_timeout_tests {
    use super::PICTURE_TIMEOUT;

    /// The PC's worst case for ONE drawing, in seconds: the sum of its five
    /// own ceilings, each a backend source line rather than a guess.
    ///
    ///   `jarvis_picture_card.unload_lane(timeout=120.0)`   -> 120
    ///   `jarvis_pictures.DRAW_WAIT_S`                      -> 600
    ///   `free_models()`: `/free` at `FREE_WAIT_S`          -> 180
    ///   `free_models()`: its `/system_stats` poll deadline -> 180
    ///   `jarvis_picture_card.warm_lane(timeout=600.0)`     -> 600
    ///
    /// The two 180s are the same constant twice, one after the other: the
    /// `/free` call's own timeout, then the poll deadline set after it.
    ///
    /// A read timeout measures SILENCE, so the desktop's budget must outlast
    /// the whole sum - not just one measured draw of about 380 s.
    const PC_WORST_CASE_S: u64 = 120 + 600 + 180 + 180 + 600;

    #[test]
    fn a_drawing_budget_outlasts_the_pcs_worst_case() {
        // If a ceiling in the backend moves, this is where it has to be
        // re-derived rather than quietly left behind.
        assert_eq!(PC_WORST_CASE_S, 1_680, "the PC's five ceilings changed");
        assert!(
            PICTURE_TIMEOUT.as_secs() > PC_WORST_CASE_S,
            "PICTURE_TIMEOUT of {} s must outlast the PC's {PC_WORST_CASE_S} s worst case",
            PICTURE_TIMEOUT.as_secs()
        );
        // The settled number (2026-10-25): 1,740 s, one minute over the sum.
        assert!(
            PICTURE_TIMEOUT.as_secs() >= 1_740,
            "PICTURE_TIMEOUT of {} s is below the settled 1,740 s",
            PICTURE_TIMEOUT.as_secs()
        );
    }
}
