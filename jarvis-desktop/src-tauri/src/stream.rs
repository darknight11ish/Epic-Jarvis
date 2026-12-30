//! The one event-stream connection, owned by Rust and fanned out to every
//! surface.
//!
//! Three windows need the same news: the quickbar renders approval gates, the
//! widget renders them too, and the tray icon carries the colour. Before this
//! module each of those subscribed for itself, which is three sockets, three
//! reconnect timers, three copies of the resume point, and — the part that
//! actually bites — three places that can disagree about whether an approval
//! is still open, and so three chances at the same 409 race.
//!
//! So: one `GET /api/events`, held open here, and `app.emit` to everyone.
//! JARVIS-API §3 is the contract this implements:
//!
//! * resume with `Last-Event-ID` (persisted, so a restart resumes too);
//! * `hello.stale == true` means re-fetch everything, do not replay;
//! * `: keepalive` every ~20 s, and its *absence* means the socket is dead
//!   even when the OS has not noticed;
//! * an event is a doorbell, not a database — on `approval` this module
//!   re-fetches `/api/pending` once and hands the result to all three
//!   surfaces, rather than letting each of them fetch it.
//!
//! ## Why not the webview's own `EventSource`
//!
//! JARVIS-API §3 offers the choice and names the reason to take this one:
//! "If you'd rather stream in Rust (to update the tray icon without the window
//! open)". A tray icon that only knows what Atlas is doing while a window
//! happens to be open is the tray icon not working. There are two more:
//! `EventSource` cannot set a request header, so a token has to ride in the
//! query string, and the server's stream ends by design after an hour —
//! reconnecting is not an error path here, it is the normal one.

use std::future::Future;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Manager};

use crate::commands;
use crate::sse::{Event, Frame};

/// Backoff floor. The server tells us `retry: 3000`; this is what we use until
/// it has, and the value we return to after a clean connect.
const BASE_BACKOFF: Duration = Duration::from_millis(3_000);
/// Backoff ceiling. A backend that is simply not running must not be hammered.
const MAX_BACKOFF: Duration = Duration::from_secs(30);
/// A connection that lasted at least this long did its job, so the next
/// reconnect starts from the floor again.
const PRODUCTIVE_CONNECTION: Duration = Duration::from_secs(30);
/// How long a silent socket is given before it is treated as dead.
///
/// JARVIS-API §3: keepalives arrive every ~20 s and "their absence for much
/// longer than that means the connection is dead even if the socket hasn't
/// noticed". Three missed keepalives is that, with room for a stalled laptop.
const SILENCE_TIMEOUT: Duration = Duration::from_secs(70);
/// Connect timeout. Loopback either answers at once or is not there.
const CONNECT_TIMEOUT: Duration = Duration::from_secs(5);
/// Timeout for the small side-fetches this module makes (`/api/version`,
/// `/api/pending`). Never applied to the stream itself, which is meant to hang.
const FETCH_TIMEOUT: Duration = Duration::from_secs(10);
/// How often the resume point is allowed to reach disk. The bus only publishes
/// on change, so this is nearly always idle; it exists so that a burst cannot
/// turn into a write per event.
const RESUME_SAVE_INTERVAL: Duration = Duration::from_secs(5);
/// Largest line the stream may send before it is treated as broken. The bus
/// publishes small JSON objects; a megabyte without a newline is a fault.
const MAX_LINE_BYTES: usize = 1024 * 1024;
/// The silence timeout above is 70 s; this is how often the queue is re-read
/// while a card is waiting. 30 s is the same beat the HUD page's own
/// `apprPoll` safety net has used since before this (`jarvis_hud.html`,
/// `setInterval(..., 30000)`), and the same number the phone's `QueueBeat`
/// re-reads on - so "how stale can a card be" has one answer. It is not the
/// only read on the PC: while the HUD is visible and a card waits, its own
/// 30 s `apprPoll` and this beat are two independent safety-net reads of the
/// same route. That is deliberate (either can fail without silencing the
/// other), and `docs/ARCHITECTURE.md` §6 names both as the exception to
/// "state changes come from the bus and nowhere else".
const QUEUE_BEAT: Duration = Duration::from_secs(30);

/// Store key holding the resume point across restarts.
const RESUME_KEY: &str = "events.last_id";

/// Store key holding the PC program's "start number" from its last hello.
const BOOT_KEY: &str = "events.boot";

/// What every surface — and the tray — is told about the one stream.
///
/// `stale` is the field with teeth: DESKTOP-BUILD's checklist says "disable
/// approve/deny while the stream is stale", because answering a queue you
/// cannot confirm is live is how you approve something twice.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct LinkState {
    /// The stream is connected and has said hello.
    pub connected: bool,
    /// Nothing on this machine can be trusted to be current. True before the
    /// first connect, and again from the moment a connection drops.
    pub stale: bool,
    /// The base the stream is pointed at, so a surface can say where.
    pub base: String,
    /// Last event id seen, which is also the resume point.
    pub last_id: u64,
    /// The PC program's "start number" from the last hello (`hello.boot`),
    /// new after every restart. "" until one is heard, or from an older PC.
    #[serde(default)]
    pub boot: String,
    /// Power mode: `active`, `quiet` or `standby`. Whether Atlas is available.
    pub power: String,
    /// What put Atlas in that mode — `override` for a hand-set one, or
    /// `schedule` / `idle` / `auto`. JARVIS-API §4: "Talking to Atlas does not
    /// cancel a Quiet the user set by hand", so the tray has to be able to say
    /// which kind of Quiet this is.
    pub power_set_by: Option<String>,
    /// Activity: `idle`, `listening`, `thinking`, `speaking`, `working`,
    /// `error`. What Atlas is doing. The visual spec binds colour to this one.
    pub activity: String,
    /// What it is doing, in words - "Using calculator..." - when the backend
    /// said, from the same `activity` event (`value.detail`). jarvis-link.js
    /// reads this as `activity_detail` for the progress line; nothing carried
    /// it before, so that line could never show.
    #[serde(default)]
    pub activity_detail: Option<String>,
    /// How many approvals are waiting on a human. Not the digest count —
    /// see [`crate::attention::Attention::pending`] for that one.
    pub approvals: usize,
    /// The interruption budget, the digest count and the server's `banked`
    /// flag. Carried on the link rather than in a channel of its own so that
    /// the tray, the quickbar and the widget cannot disagree about how many
    /// things are waiting: one struct, one broadcast, one repaint.
    pub attention: crate::attention::Attention,
    /// Why the stream is down, when it is. `None` while connected.
    pub error: Option<String>,
    /// Lockdown is on (backend jarvis_asks_first.py, 2026-09-28): every way
    /// out of the PC asks first, or has stopped. From `/api/version`'s
    /// `capabilities.lockdown.on` at connect, then the `lockdown` event.
    /// False from a PC without it. Every window shows "Lockdown is on" from
    /// this one field, so they cannot disagree.
    #[serde(default)]
    pub lockdown: bool,
    /// Trusted mode (backend jarvis_trusted.py, 2026-12-23): the bar's line
    /// while it is on, "" otherwise. From `trusted` in `/api/asks_first` at
    /// connect, then the `trusted` event. The PC writes the words.
    #[serde(default)]
    pub trusted: String,
    /// The summary of the last window that ended, "" if none.
    #[serde(default)]
    pub trusted_ended: String,
}

impl Default for LinkState {
    fn default() -> Self {
        Self {
            connected: false,
            // Nothing has been heard yet, so nothing is known. Starting at
            // `false` would enable the approve buttons for the first second of
            // every launch, against a queue nobody has read.
            stale: true,
            base: String::new(),
            last_id: 0,
            boot: String::new(),
            power: "active".to_string(),
            power_set_by: None,
            activity: "idle".to_string(),
            activity_detail: None,
            approvals: 0,
            attention: crate::attention::Attention::default(),
            error: None,
            lockdown: false,
            trusted: String::new(),
            trusted_ended: String::new(),
        }
    }
}

/// Managed state: the link, plus the pending queue as this process last read
/// it. The queue lives here rather than in each window so that all three render
/// the same list from the same fetch.
#[derive(Default)]
pub struct StreamState {
    link: Mutex<LinkState>,
    pending: Mutex<Vec<serde_json::Value>>,
    /// False until the first successful read of `/api/pending`.
    ///
    /// The desktop toasts an arriving gate, and on the very first read every
    /// gate already in the queue would look like an arrival — five toasts at
    /// launch for five decisions the owner may have parked days ago. The first
    /// read establishes the baseline and says nothing.
    seeded: std::sync::atomic::AtomicBool,
    /// True only while the queue on screen came from a successful read of
    /// `/api/pending` made on THIS connection. Reset to false every time a
    /// connection opens, set by [`refresh_pending`] on each read.
    ///
    /// The `hello` branch needs it: the queue is read once just before the
    /// hello frame arrives, and a failure there used to be forgotten - a
    /// following `hello {stale: false}` then cleared `stale` and re-enabled
    /// Approve and Deny over the last run's queue.
    queue_read: std::sync::atomic::AtomicBool,
}

impl StreamState {
    pub fn link(&self) -> LinkState {
        self.lock_link().clone()
    }

    pub fn pending(&self) -> Vec<serde_json::Value> {
        self.pending
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
            .clone()
    }

    fn lock_link(&self) -> std::sync::MutexGuard<'_, LinkState> {
        self.link
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
    }

    /// Applies a change and reports whether anything actually moved, so a
    /// no-op does not cost an IPC broadcast to three windows and an icon
    /// redraw.
    fn update<F: FnOnce(&mut LinkState)>(&self, edit: F) -> Option<LinkState> {
        let mut guard = self.lock_link();
        let before = guard.clone();
        edit(&mut guard);
        if same_link(&before, &guard) {
            None
        } else {
            Some(guard.clone())
        }
    }
}

fn same_link(a: &LinkState, b: &LinkState) -> bool {
    a.connected == b.connected
        && a.stale == b.stale
        && a.base == b.base
        && a.last_id == b.last_id
        && a.power == b.power
        && a.power_set_by == b.power_set_by
        && a.activity == b.activity
        && a.activity_detail == b.activity_detail
        && a.approvals == b.approvals
        && a.attention == b.attention
        && a.error == b.error
        && a.lockdown == b.lockdown
        && a.trusted == b.trusted
        && a.trusted_ended == b.trusted_ended
}

// ---------------------------------------------------------------------------
// Commands the surfaces call instead of streaming for themselves
// ---------------------------------------------------------------------------

/// The current link state. A window calls this once when it loads, then lives
/// off the [`crate::events::JARVIS_LINK`] broadcasts.
#[tauri::command]
pub fn get_link_state(app: AppHandle) -> LinkState {
    app.state::<StreamState>().link()
}

/// The approval queue as this process last read it. Same contract: read once
/// on load, then follow [`crate::events::APPROVALS_CHANGED`].
#[tauri::command]
pub fn get_pending_approvals(app: AppHandle) -> serde_json::Value {
    let state = app.state::<StreamState>();
    let mut items = state.pending();
    hide_private_cards(&mut items, crate::lock::private_hidden(&app));
    serde_json::json!({
        "count": items.len(),
        "items": items,
        "stale": state.link().stale,
    })
}

/// Asks the stream to reconnect now instead of waiting out its backoff — what
/// the tray's "Reconnect" item and a settings change both want.
#[tauri::command]
pub fn refresh_link(app: AppHandle) {
    kick(&app);
}

// ---------------------------------------------------------------------------
// The connection
// ---------------------------------------------------------------------------

/// Signal used to cut a connection short: a settings change, or an explicit
/// reconnect. Held in [`StreamState`]'s task rather than in managed state
/// because only the loop and [`kick`] ever touch it.
static WAKE: std::sync::OnceLock<Arc<tokio::sync::Notify>> = std::sync::OnceLock::new();

fn wake() -> &'static Arc<tokio::sync::Notify> {
    WAKE.get_or_init(|| Arc::new(tokio::sync::Notify::new()))
}

/// Drops whatever connection is open and reconnects without serving out the
/// backoff.
///
/// `notify_one`, not `notify_waiters`. The latter is a no-op when nobody is
/// parked, and the loop is unparked for long stretches — the two side-fetches
/// after a connect are up to 10 s each, plus every `dispatch`, plus the tail of
/// the outer loop. A kick landing in one of those evaporated, so "Reconnect"
/// and the post-start nudge could silently do nothing and the user waited out
/// a 30 s backoff staring at "offline".
///
/// `notify_one` leaves a permit instead, so the kick is honoured at the next
/// wait. The cost is that a permit can cut one healthy connection short; that
/// costs a reconnect, which is exactly what was asked for anyway.
pub fn kick(app: &AppHandle) {
    let _ = app;
    wake().notify_one();
}

/// Starts the one connection. Called once from `setup`.
pub fn spawn(app: AppHandle) {
    // Resume where the last run left off, so a restart is not a re-read.
    let resume = load_resume(&app);
    app.state::<StreamState>().lock_link().boot = load_boot(&app);
    if resume > 0 {
        app.state::<StreamState>().lock_link().last_id = resume;
        println!("[jarvis] event stream resuming from id {resume}");
    }

    tauri::async_runtime::spawn(async move {
        let mut backoff = BASE_BACKOFF;
        loop {
            // An address the owner configured that is refused (off their own
            // networks - CLAUDE.md, 2026-09-26) is never connected to, and
            // never quietly swapped for another: the link stays offline with
            // the reason, which every window shows like any other connection
            // error, until Settings saves an address (which kicks this loop).
            if let Some(problem) = commands::base_problem(&app) {
                publish_link(&app, |link| {
                    link.base = String::new();
                    link.connected = false;
                    link.stale = true;
                    link.error = Some(problem);
                });
                tokio::select! {
                    _ = tokio::time::sleep(MAX_BACKOFF) => {}
                    _ = wake().notified() => {}
                }
                backoff = BASE_BACKOFF;
                continue;
            }
            let base = commands::jarvis_base(&app);
            publish_link(&app, |link| {
                link.base = base.clone();
            });

            let opened_at = Instant::now();
            let outcome = connect_once(&app, &base).await;

            let message = match outcome {
                Ok(reason) => {
                    // A clean end is the normal case, not a failure: the server
                    // closes the stream after an hour by design. Reconnecting
                    // promptly is correct, so the backoff is reset — but only
                    // if the connection actually did some work. A server that
                    // 200s the headers and immediately closes the body also
                    // arrives here, and resetting for that meant reconnecting
                    // every 3 s for ever with the tray flapping.
                    if opened_at.elapsed() >= PRODUCTIVE_CONNECTION {
                        backoff = BASE_BACKOFF;
                    }
                    reason
                }
                Err(err) => {
                    eprintln!("[jarvis] event stream: {err}");
                    err
                }
            };

            publish_link(&app, |link| {
                link.connected = false;
                link.stale = true;
                link.error = Some(message.clone());
            });
            save_resume(&app, true);

            // Grow the backoff BEFORE waiting, so the two resets below are not
            // undone one line later — which is what used to happen: a clean
            // hourly close reconnected at 5.4 s instead of 3 s, and a
            // user-requested reconnect climbed on every press.
            let wait = backoff;
            backoff = std::cmp::min(backoff.mul_f64(1.8), MAX_BACKOFF);

            // Wait out the backoff, unless something asks for a reconnect now.
            tokio::select! {
                _ = tokio::time::sleep(wait) => {}
                _ = wake().notified() => { backoff = BASE_BACKOFF; }
            }
        }
    });
}

/// What one wait in the read loop ended with.
#[derive(Debug)]
enum ReadStep<T> {
    /// The body produced something: bytes, its clean end, or an error.
    Chunk(T),
    /// The queue's safety-net beat is due; the stream itself is unchanged.
    Beat,
    /// Nothing has arrived for `SILENCE_TIMEOUT`.
    Silence,
}

/// Waits for whichever comes first: the next stream chunk, the queue beat, or
/// the socket's absolute silence deadline.
///
/// The deadline is a PARAMETER, computed by the caller as `last_chunk_at +
/// SILENCE_TIMEOUT`. It is deliberately not `tokio::time::timeout` around
/// `read`: that starts a fresh clock when the future is built, and the loop
/// rebuilds the read future on every pass - so a beat arm winning every 30 s
/// restarted the 70 s clock and the silence branch could never run. Here only
/// the caller's `last_chunk_at` can move the deadline, and only a real chunk
/// moves that.
///
/// `biased`, so a chunk that is already waiting is read before a timer, and a
/// due silence is decided before a due beat (a dead socket is not a reason to
/// fetch the queue first).
async fn next_read_step<R, F>(
    read: F,
    beat_at: tokio::time::Instant,
    silence_at: tokio::time::Instant,
) -> ReadStep<R>
where
    F: Future<Output = R>,
{
    tokio::select! {
        biased;
        read = read => ReadStep::Chunk(read),
        _ = tokio::time::sleep_until(silence_at) => ReadStep::Silence,
        _ = tokio::time::sleep_until(beat_at) => ReadStep::Beat,
    }
}

/// Holds one connection open until it ends. `Ok` carries why it ended cleanly;
/// `Err` carries why it failed.
async fn connect_once(app: &AppHandle, base: &str) -> Result<String, String> {
    let client = reqwest::Client::builder()
        .connect_timeout(CONNECT_TIMEOUT)
        // Deliberately no total timeout: this request is *meant* to hang for
        // an hour. Silence is caught by the absolute deadline in the read loop
        // below, which is the only thing that can tell a healthy idle stream
        // from a dead one.
        .no_proxy()
        // Never follow a redirect: reqwest would carry X-Jarvis-Token to
        // wherever it points (apps security audit L1).
        .redirect(reqwest::redirect::Policy::none())
        .build()
        .map_err(|e| format!("unable to build the stream client: {e}"))?;

    let mut headers = commands::jarvis_headers(app)?;
    let resume = app.state::<StreamState>().link().last_id;
    if resume > 0 {
        // The header, not `?since=`. Both work — the server reads the query
        // string only when the header is absent — but the token also travels
        // as a header here, and putting either in a URL is how they end up in
        // a log.
        if let Ok(value) = reqwest::header::HeaderValue::from_str(&resume.to_string()) {
            headers.insert("Last-Event-ID", value);
        }
    }
    headers.insert(
        reqwest::header::ACCEPT,
        reqwest::header::HeaderValue::from_static("text/event-stream"),
    );

    let mut response = client
        .get(format!("{base}/api/events"))
        .headers(headers)
        .send()
        .await
        .map_err(|e| {
            // Plain words first, the technical part after: the tray and the
            // quickbar show only the first sentence (tray.rs first_sentence,
            // jarvis-link.js linkWords), and Settings shows the whole thing.
            if e.is_connect() {
                format!(
                    "Atlas is not running at {base}. Start it, or check the \
                     address in Settings. Technical detail: could not reach the \
                     Atlas server at {base}."
                )
            } else {
                format!(
                    "Could not connect to Atlas. Technical detail: the event \
                     stream could not be opened: {e}"
                )
            }
        })?;

    let status = response.status();
    if !status.is_success() {
        let body = response.text().await.unwrap_or_default();
        let body = body.trim();
        return Err(match status.as_u16() {
            // The server's own words for these two, so the message names the
            // fix rather than the symptom.
            // A key the owner removed or retired on the PC says so, in
            // words (docs/PAIRING-DESIGN.md 5.3), rather than "paste it
            // again" - pasting the same key again would not help.
            401 => match crate::devices::refused_key_words(body) {
                Some(words) => format!(
                    "{words} Technical detail: the server refused the event stream \
                     (HTTP 401)."
                ),
                None => "Atlas refused this app's token. Open Settings, then \
                         Connection, and paste the token again. Technical detail: the \
                         server refused the event stream (HTTP 401, bad or missing token)."
                    .to_string(),
            },
            403 => "Atlas refused this app. Technical detail: the server refused \
                    the event stream as cross-origin. The desktop client sends \
                    X-Jarvis-Client: hud, so this means JARVIS_HUD_ORIGINS does \
                    not cover this client."
                .to_string(),
            code if body.is_empty() => format!(
                "Atlas answered with an error. Technical detail: the event \
                 stream answered HTTP {code}."
            ),
            code => format!(
                "Atlas answered with an error. Technical detail: the event \
                 stream answered HTTP {code}: {body}"
            ),
        });
    }

    println!("[jarvis] event stream open against {base}");

    // The activity state is *pushed*, never polled, so a client that connects
    // mid-turn has no event to learn it from — and, despite what DESKTOP-BUILD
    // §6 says, the SSE `hello` frame does not carry it either: `jarvis_events
    // .stream()` builds that frame from `resumed_from / stale / latest /
    // retry_ms` alone. The `activity` field lives on `GET /api/version`'s
    // hello. So the tray asks for it here, once per connect.
    prime_from_version(app, base).await;
    // Same reasoning for the queue: `note()` only publishes on change, so a
    // client that connects while three approvals are already waiting hears
    // nothing at all until a fourth arrives.
    //
    // The result is recorded in `queue_read` rather than returned here,
    // because the decision it feeds is made later, when `hello` arrives. It
    // used to be thrown away (`let _ =`), with a comment saying there was no
    // `stale = false` to guard - but there was one, in the `hello` branch, and
    // a clean `hello {stale: false}` after a failed read here cleared `stale`
    // over the previous run's queue. The phone never had this gap: it clears
    // `stale` only after a successful re-read (JarvisRuntime.onOpen).
    app.state::<StreamState>()
        .queue_read
        .store(false, std::sync::atomic::Ordering::Relaxed);
    refresh_pending(app, base).await;

    let mut frame = Frame::default();
    // Lines are cut from raw bytes so a multi-byte character split across two
    // network chunks is never decoded half-way.
    let mut buffer: Vec<u8> = Vec::with_capacity(8 * 1024);
    // When the queue's own safety-net read runs next. Absolute, not rebuilt
    // from "time since the last pass": a keepalive arriving every 20 s must not
    // push it out of reach, and a slow read must not let two beats fire back
    // to back.
    let mut beat_at = tokio::time::Instant::now() + QUEUE_BEAT;
    // When the socket is declared dead, unless a real chunk arrives first.
    //
    // ABSOLUTE ON PURPOSE (the defect this replaced): the 70 s clock used to
    // live inside `tokio::time::timeout` around a `response.chunk()` future
    // that was re-created on every pass. The beat arm wins every 30 s, which
    // dropped that future and rebuilt the timeout - so the silence clock
    // restarted every 30 s and `"Atlas went quiet"` could never fire. The
    // deadline now belongs to the caller, and ONLY the `Some(bytes)` arm below
    // moves `last_chunk_at`; the beat does not touch it.
    let mut last_chunk_at = tokio::time::Instant::now();

    loop {
        let step = tokio::select! {
            step = next_read_step(
                response.chunk(),
                beat_at,
                last_chunk_at + SILENCE_TIMEOUT,
            ) => step,
            _ = wake().notified() => {
                return Ok("reconnecting at the client's request".to_string());
            }
        };

        let chunk = match step {
            ReadStep::Silence => {
                return Err(format!(
                    "Atlas went quiet: nothing heard for {} seconds. \
                     Technical detail: no keepalive for {}s, so the event \
                     stream is treated as dead.",
                    SILENCE_TIMEOUT.as_secs(),
                    SILENCE_TIMEOUT.as_secs()
                ))
            }
            // The queue's fallback beat. See `queue_beat_due`. It re-arms from
            // NOW, and it deliberately does not touch `last_chunk_at`.
            ReadStep::Beat => {
                beat_at = tokio::time::Instant::now() + QUEUE_BEAT;
                let link = app.state::<StreamState>().link();
                if queue_beat_due(link.connected, link.approvals) {
                    refresh_pending(app, base).await;
                }
                continue;
            }
            // A real chunk is the only thing that extends the silence
            // deadline. No bytes this pass would have left it untouched.
            ReadStep::Chunk(Ok(Some(bytes))) => {
                last_chunk_at = tokio::time::Instant::now();
                bytes
            }
            ReadStep::Chunk(Ok(None)) => {
                // The server ends the stream after an hour by design.
                return Ok("the server closed the stream; reconnecting".to_string());
            }
            ReadStep::Chunk(Err(e)) => {
                return Err(format!(
                    "The connection to Atlas dropped. Technical detail: the \
                     event stream broke: {e}"
                ))
            }
        };

        buffer.extend_from_slice(&chunk);
        // A body that never sends a newline would otherwise grow this until the
        // process dies. No legitimate SSE frame is anywhere near this large.
        if buffer.len() > MAX_LINE_BYTES {
            return Err(format!(
                "the event stream sent {} bytes with no line break; treating it as broken",
                buffer.len()
            ));
        }
        while let Some(newline) = buffer.iter().position(|b| *b == b'\n') {
            let line: Vec<u8> = buffer.drain(..=newline).collect();
            let text = String::from_utf8_lossy(&line[..line.len() - 1])
                .trim_end_matches('\r')
                .to_string();
            if let Some(event) = frame.feed(&text) {
                dispatch(app, base, event).await;
            }
        }
    }
}

/// Whether the queue after an event holds a card the queue before it did not.
///
/// The `approval` event is a POLLER diffing the pending ids
/// (`jarvis_events._poll_approvals`), so it rings when a card is answered
/// elsewhere as well as when one arrives. Only an ARRIVAL may raise the window:
/// popping the HUD up because the owner just denied a card in the bar would be
/// the opposite of the ask.
fn brings_a_new_card(before: &[String], after: &[String]) -> bool {
    after.iter().any(|id| !before.contains(id))
}

/// The ids the queue holds right now, in the shape the comparison above needs.
fn pending_ids(app: &AppHandle) -> Vec<String> {
    app.state::<StreamState>()
        .pending()
        .iter()
        .filter_map(approval_id)
        .collect()
}

/// What one stream event asks of the HUD window: raise it for a card that has
/// just arrived, nothing for anything else.
///
/// THE one place "which events pull the card up" is decided, so the rule can be
/// tested without a window server: `raise` runs only for an `"approval"` event
/// that brought a NEW card. `dispatch`'s own `"approval"` arm calls it with the
/// real show, and the test module calls this same seam with a recorder - it is
/// not a re-reading of the source.
///
/// `"hello"` deliberately does NOT raise: a reconnect re-reads the queue, but
/// popping the window on every reconnection (and at login, where the HUD is
/// built hidden on purpose) would be the opposite of the owner's ask. Every
/// other event is about state that is not a decision.
fn raise_hud_for_event(name: &str, new_card: bool, raise: impl FnOnce()) {
    if name == "approval" && new_card {
        raise();
    }
}

/// Applies one event: updates what the tray needs, re-fetches what the doorbell
/// rang for, and hands the raw event to every window.
async fn dispatch(app: &AppHandle, base: &str, event: Event) {
    if let Some(id) = event.id {
        publish_link(app, |link| {
            // Monotonic: a replayed backlog must not walk the resume point
            // backwards if the server ever renumbers.
            if id > link.last_id {
                link.last_id = id;
            }
        });
        // A `schedule` event is written at once, not within five seconds:
        // an alarm that went off must not be replayed - and ring again -
        // after only this app restarts (bug audit 2026-09-26, #4).
        save_resume(app, event.name == "schedule");
    }

    match event.name.as_str() {
        "hello" => {
            let stale = event.data["stale"].as_bool().unwrap_or(false);
            // `latest` is the server's newest id. If it is BEHIND our resume
            // point, the bus has been renumbered — `jarvis_events.Bus` is in
            // memory and `_next` restarts at 1 on every backend restart. Its
            // `since()` then returns `stale = False` against an empty ring, so
            // we are told we are caught up while the monotonic guard below
            // silently discards every event for ever. Nothing else lowers the
            // resume point, so without this a routine restart killed the stream
            // permanently and only clearing the settings store brought it back.
            let latest = event.data["latest"].as_u64();
            let boot = event.data["boot"].as_str().unwrap_or("").to_string();
            let before = app.state::<StreamState>().link();
            let renumbered = bus_restarted(&before.boot, &boot, latest, before.last_id);
            if renumbered {
                println!("[jarvis] the event bus restarted; resetting the resume point");
            }

            // `stale` is cleared only once the queue has actually been read
            // on this connection - see `hello_may_clear_stale`. It used to be
            // cleared here unconditionally, which enabled Approve and Deny for
            // two network round-trips against a queue that had just been
            // declared untrustworthy; and after that, on `!stale` alone, which
            // did the same whenever the read just before hello had failed.
            let queue_read = app
                .state::<StreamState>()
                .queue_read
                .load(std::sync::atomic::Ordering::Relaxed);
            let settled = hello_may_clear_stale(stale, renumbered, queue_read);
            publish_link(app, |link| {
                link.connected = true;
                link.error = None;
                if settled {
                    link.stale = false;
                }
                if renumbered {
                    link.last_id = latest.unwrap_or(0);
                }
                if !boot.is_empty() {
                    link.boot = boot.clone();
                }
            });
            if renumbered || before.boot != boot {
                save_resume(app, true);
            }

            if stale || renumbered {
                // Rule 2 of §3: we fell off the back of the 512-event ring.
                // Everything local is suspect — re-read it, do not replay.
                println!("[jarvis] resume point unusable; re-reading all state");
                prime_from_version(app, base).await;
                // An `appearance` event may be among the ones missed.
                crate::appearance::refresh_from_server(app).await;
                let reread = refresh_pending(app, base).await;
                crate::attention::refresh(app, base).await;
                // Only if the queue actually came back. This used to clear
                // `stale` unconditionally, one line after a call whose every
                // failure path sets `stale` and keeps the PREVIOUS queue -
                // so a backend that restarted and answered /api/pending with
                // a 503 while its gate module loaded left the windows
                // rendering pre-restart cards with live buttons, and
                // `decide_approval`'s own staleness gate passed. The owner
                // could approve an id the restarted backend had reassigned.
                //
                // The comment above this branch promised exactly this
                // behaviour ("cleared only once the re-read below has
                // landed") while the code did not do it, which is why it went
                // unnoticed.
                if reread {
                    publish_link(app, |link| link.stale = false);
                }
            } else {
                // A clean hello, but the queue read just before it failed.
                // Try once more now; `stale` stays set unless it lands.
                if !settled && refresh_pending(app, base).await {
                    publish_link(app, |link| link.stale = false);
                }
                // A clean resume still needs one read. The `attention` event
                // only fires on a change, so a desktop that connects to a
                // quiet system would sit on `known: false` — and therefore on
                // "waiting: unknown" — until the budget happened to move.
                crate::attention::refresh(app, base).await;
            }
            // Every (re)connection, not only a stale one: most kinds of
            // information send no signal that survives a gap, so every window
            // reads what it is showing again. Reads only.
            crate::emit_all(app, crate::events::JARVIS_RESYNC, ());
        }

        // The one event kind that carries its own state rather than ringing a
        // doorbell. §4 documents the payload and the update order says "use
        // the event, poll only on resume"; `_publish_state` sends it only when
        // one of the five fields actually moves, so applying it directly costs
        // nothing and re-fetching would cost a round trip per change.
        "attention" => {
            let data = event.data.clone();
            publish_link(app, |link| link.attention.apply_event(&data));
        }

        // The doorbell. §3 rule 1: the event says something changed, so read
        // the thing that changed — once, here, not once per window.
        // A failure has already set `stale`; a success while connected is
        // exactly what "the queue is confirmed live" means, and
        // `queue_read_landed` clears a `stale` left by an earlier failed read -
        // the same rule the phone's watchdog follows. Without that, one failed
        // read left the buttons disabled until the stream reconnected.
        "approval" => {
            // What was waiting BEFORE the read, so a card being answered
            // elsewhere (which rings this same doorbell) raises nothing: only an
            // arrival does.
            let before = pending_ids(app);
            let read = refresh_pending(app, base).await;
            let new_card = read && brings_a_new_card(&before, &pending_ids(app));
            // The owner's ask of 2026-10-17: a card that has just arrived PULLS
            // THE HUD UP, instead of leaving him to find the bar and type
            // "approve". After the read, so the queue the page polls when it
            // becomes visible is the one this event rang for. Quietly - see
            // windows::show_hud_quietly: hidden only, never under App lock, and
            // `show` without `set_focus`, the gentlest show there is.
            raise_hud_for_event(&event.name, new_card, || {
                // "Family is here" (stories.rs): the card goes to the small
                // always-on-top bar, which shows over the full-screen desk.
                let shown = if crate::stories::family_on() {
                    crate::windows::show_quickbar_quietly(app).map(|()| {
                        crate::emit_quickbar(app, crate::events::SHOW_APPROVAL, ());
                    })
                } else {
                    crate::windows::show_hud_quietly(app)
                };
                if let Err(err) = shown {
                    eprintln!("[jarvis] could not raise the HUD for an approval: {err}");
                }
            });
        }

        "activity" => {
            if let Some(state) = activity_state(&event.data) {
                let state = state.to_string();
                let detail = activity_detail(&event.data);
                publish_link(app, |link| {
                    link.activity = state.clone();
                    link.activity_detail = detail.clone();
                });
            }
        }

        // `bus.note()` wraps a changed value as {key, value}; for power the
        // value is `jarvis_power.current()`, which is the mode string.
        "power" => {
            if let Some(mode) = event.data["value"].as_str() {
                let mode = mode.to_string();
                // The event carries the mode and nothing else, so who set it
                // has to come from /api/version. Cheap, and only on a change.
                // Read FIRST, so the mode and who set it reach the faces
                // together: a focus session's Quiet published on its own for
                // the length of that read would put the animal to sleep for a
                // moment before the focus buddy took over. Only if that read
                // failed does the event's own mode go out.
                if !prime_from_version(app, base).await {
                    publish_link(app, |link| link.power = mode.clone());
                }
            }
        }

        // The phone (or another window) saved a face or state colours. The
        // event is a doorbell - `appearance.patch` publishes it on every
        // save - so read the document once, here, and let `adopt` repaint
        // the tray, every window and the HUD. Without this a face chosen on
        // the phone reached the desktop only when a window was reopened or
        // the app restarted. `refresh_from_server` never writes back, so a
        // save on this machine does not echo into a loop.
        "appearance" => {
            crate::appearance::refresh_from_server(app).await;
        }

        // Lockdown turned on or off (backend jarvis_asks_first.py,
        // 2026-09-28): `{"on": bool}` and nothing else. Carried on the link,
        // like the power mode, so the Atlas bar and Settings agree; fanned
        // out below too, and Settings reads "What asks first" again on it.
        "lockdown" => {
            if let Some(on) = lockdown_on(&event.data) {
                publish_link(app, |link| link.lockdown = on);
            }
        }

        // Trusted mode opened, acted or ended (backend jarvis_trusted.py).
        "trusted" => {
            let (line, ended) = trusted_words(&event.data);
            publish_link(app, |link| {
                link.trusted = line;
                link.trusted_ended = ended;
            });
        }

        // A deep question finished (backend/big-model.patch): `{"id",
        // "state": "done"|"failed"}` and nothing else - never the question or
        // the answer. Nothing here reads anything for it: the only window
        // that shows deep questions is the Brain, and it holds the one
        // command that can (`get_deep`, brain-deep). It is fanned out below
        // like everything else, and brain.js reads `GET /api/deep` on it
        // (ARCHITECTURE.md section 6: the handler ships with the event).
        "deep" => {}

        // "record this meeting" / "stop recording the meeting" said or typed to
        // Atlas on this PC (backend/jarvis_call_notes.py, 2026-12-20):
        // `{"action": "start" | "stop", "at"}` and never a word of a meeting.
        // The recorder ignores a replayed one (meeting.rs `fresh`), and the PC
        // raises its record_call card before anything is kept.
        "meeting_record" => crate::meeting::on_event(app, &event.data),

        // Facts saved without a card (JARVIS-API.md section 19): `{"ids":
        // [...]}` and never the words. The Brain shows "Atlas remembered 2
        // things" from it - but the Brain is destroyed when it is closed, so
        // a save that came while it was closed would never be counted. Rust
        // keeps the ids for it (brain/auto_learn.rs), and the frame is fanned
        // out below as well, for a Brain that is open.
        "memory_saved" => crate::brain::auto_learn::note_saved(&event.data),

        // A timer, an alarm or a reminder went off, or Coming up changed
        // (backend/schedule.patch): `{"id", "kind", "state": "fired" |
        // "changed", "late"?}` and never the words. On "fired" the words
        // are read by id and a Windows toast is shown - on its own task, so
        // a slow read never holds the stream up - with only the kind's
        // lock-screen words while App lock is on or the private lists are
        // hidden (brain/schedule.rs toast_fired). The frame is fanned out
        // below as well; the Brain reads Coming up again on it.
        "schedule" if event.data["state"].as_str() == Some("fired") => {
            tauri::async_runtime::spawn(crate::brain::schedule::toast_fired(
                app.clone(),
                base.to_string(),
                crate::brain::schedule::with_event_id(&event.data, event.id),
            ));
        }

        // The owner said yes to opening a program at its time (backend
        // jarvis_schedule.py, 2026-12-26): `{"id", "state": "open_app"}`,
        // never a name. This PC takes the one-time offer and opens it
        // (reminder_open.rs open_scheduled).
        "schedule" if event.data["state"].as_str() == Some("open_app") => {
            if let Some(id) = event.data["id"].as_str() {
                tauri::async_runtime::spawn(crate::reminder_open::open_scheduled(
                    app.clone(),
                    id.to_string(),
                ));
            }
        }

        // A job changed - snoozed, deleted or done on the phone, by voice or
        // in the Brain: its "went off" toast goes, and a ringing alarm stops
        // (brain/schedule.rs on_changed). Fanned out below too.
        "schedule" if event.data["state"].as_str() == Some("changed") => {
            crate::brain::schedule::on_changed(&event.data);
        }

        // A morning briefing is put together (backend/briefing.patch):
        // `{"id", "kind": "briefing", "state": "ready"}`. The toast says
        // only "Atlas: your morning briefing is ready." - never a line of
        // it (brain/briefing.rs toast_ready). Fanned out below too; the
        // Brain reads the briefing again on it.
        "schedule" if event.data["state"].as_str() == Some("ready") => {
            tauri::async_runtime::spawn(crate::brain::briefing::toast_ready(
                app.clone(),
                base.to_string(),
                event.data.clone(),
            ));
        }

        // A "tell me when" matched (backend jarvis_tellme.py): `{"id",
        // "kind": "tellme", "state": "matched", "urgent"}` - never a word.
        // The toast reads the job's `alert` by id ("An email from Alex
        // arrived."), says only the generic words while App lock is on or
        // the private lists are hidden, and keeps ringing until dismissed
        // when it is urgent (brain/schedule.rs toast_matched). It only
        // tells: nothing here acts. Fanned out below too; the Brain reads
        // Coming up again on it.
        "schedule" if event.data["state"].as_str() == Some("matched") => {
            tauri::async_runtime::spawn(crate::brain::schedule::toast_matched(
                app.clone(),
                base.to_string(),
                crate::brain::schedule::with_event_id(&event.data, event.id),
            ));
        }

        // A "tell me when" cannot look (backend jarvis_tellme.py,
        // 2026-09-28): `{"id", "kind": "tellme", "state": "broken"}` - never
        // a word. The PC says it once per problem; the toast reads the
        // job's `broken` sentence by id, says only the generic words while
        // App lock is on or the private lists are hidden, and never rings
        // (brain/schedule.rs toast_broken). Fanned out below too.
        "schedule" if event.data["state"].as_str() == Some("broken") => {
            tauri::async_runtime::spawn(crate::brain::schedule::toast_broken(
                app.clone(),
                base.to_string(),
                crate::brain::schedule::with_event_id(&event.data, event.id),
            ));
        }

        // A background job changed (backend jarvis_jobs.py's `_emit`): `{"id",
        // "state", "progress", "label", "note", "tainted", "surface"}` and nothing else -
        // a label and a state, never the result and never the params. Every
        // state is fanned out below, where the Brain's Work tab re-reads the
        // list on it; on `done` or `failed` the owner is also TOLD, on its own
        // task, because a job usually ends while he is in another app and a
        // Work tab he has to open is not a notification (toast_job_done).
        // A job the owner asked for from the phone is told on the phone, not
        // here (2026-12-12): the PC marks each job's `surface`, and an
        // unmarked one ("" or missing - an older PC, a script) is still told.
        "job"
            if matches!(event.data["state"].as_str(), Some("done" | "failed"))
                && event.data["surface"].as_str() != Some("phone") =>
        {
            tauri::async_runtime::spawn(toast_job_done(app.clone(), event.data.clone()));
        }

        // An answer ended with things to pick from (backend
        // jarvis_face_extras.py `choice_waiting`, 2026-12-22): only how many.
        // Told while no window of this app is in front, and never at night.
        "choice" if event.data["state"].as_str() == Some("waiting") => {
            toast_choice(app, event.data["n"].as_u64().unwrap_or(0));
        }

        // A Live errand ended (backend jarvis_live_errands.py, 2026-12-19):
        // `{"id", "state", "device"}` - never the question or the answer. One
        // asked on THIS PC is told here when Live is no longer on here (the
        // bar says it aloud when it is); one asked on the phone is told there.
        "live_errand"
            if matches!(event.data["state"].as_str(), Some("done" | "failed"))
                && event.data["device"].as_str() == Some("desktop")
                && !crate::live::on_here() =>
        {
            tauri::async_runtime::spawn(toast_errand_done(app.clone(), event.data.clone()));
        }

        // A focus session has a line to say (backend/focus.patch):
        // `{"state": "callout", "seq"}` - a number, never words. The sound is
        // fetched from THIS PC only and played by the Atlas bar
        // (brain/focus.rs play_callout); the words name what was in front,
        // so they never travel. Fanned out below too; the Brain and the
        // widget read the session again on every `focus` event.
        "focus" if event.data["state"].as_str() == Some("callout") => {
            tauri::async_runtime::spawn(crate::brain::focus::play_callout(
                app.clone(),
                base.to_string(),
                event.data.clone(),
            ));
        }

        // "Watch with me" changed (backend jarvis_screen.py): the same fixed
        // words and numbers as GET /api/screen - never a program, a site, a
        // title or a word from the screen. The sign (the badge, the tray's
        // row, the bar's strip) follows it (look.rs). Fanned out below too.
        "screen_watch" => crate::look::on_event(app, &event.data),

        // "Show me where to click" (backend jarvis_show_where.py, 2026-12-13):
        // `{"state": "show", "x", "y", "w", "h", "seconds"}` or `{"state":
        // "clear"}` - screen pixels and a count, never a word. A frame that
        // clicks go through is drawn there and goes by itself (show_where.rs).
        // Nothing is pressed. Fanned out below too.
        "show_where" => crate::show_where::on_event(app, &event.data),
        // Pointing and notes on screen: an id and a count only; the marks are
        // read from /api/screen-notes (show_where.rs).
        "screen_notes" => crate::show_where::on_notes_event(app, &event.data),

        // A captcha or sign-in page is waiting for the owner (backend jarvis_handoff.py).
        // Shows a toast telling the owner which site needs them ("{site} needs you"),
        // or generic words under App lock.
        "handoff" => {
            tauri::async_runtime::spawn(toast_handoff(app.clone(), event.data.clone()));
        }

        // finding | persona | model | voice — nothing here consumes them, and
        // nothing here should: they are fanned out below like everything else,
        // and the surface that renders one owns what it means.
        _ => {}
    }

    crate::hangout::note_event(&event.name, &event.data);

    let frame = serde_json::json!({
        "kind": event.name,
        "id": event.id,
        "data": event.data,
    });
    crate::emit_all(app, crate::events::JARVIS_EVENT, frame.clone());
    // The HUD gets the same frame by a different road; see `push_to_hud`.
    crate::push_to_hud(app, "event", &frame);
}

/// Shows a toast when a captcha or sign-in page is waiting for the owner
/// (backend jarvis_handoff.py). While App lock or "Hide memory lists" is on,
/// only generic words are shown so the site name is not exposed.
async fn toast_handoff(app: AppHandle, data: serde_json::Value) {
    if data["available"].as_bool() != Some(true) {
        return;
    }
    // The "Website needs you" switch, and quiet hours (notifications.rs): a
    // captcha can wait until morning, which is the whole reason a handoff is
    // one of the three kinds quiet hours are allowed to hold back.
    if !crate::notifications::may_post(&app, crate::notifications::Kind::Handoff) {
        return;
    }
    let locked = crate::commands::toast_privacy_on(&app);
    let (title, body) = if locked {
        (
            "A website needs you".to_string(),
            "A website Atlas is using needs you. Unlock to see which.".to_string(),
        )
    } else {
        let site = data["site"].as_str().unwrap_or("A website");
        let reason_words = data["reason_words"]
            .as_str()
            .unwrap_or("a captcha or sign-in page");
        (
            format!("{site} needs you"),
            format!("Atlas paused: {reason_words}. Solve it on your PC or tap to solve it on your phone."),
        )
    };
    crate::commands::notify(&app, &title, &body);
}

/// "Atlas has a question for you": the owner asked for one when a multiple
/// choice waits (2026-12-22; "Tell me when a choice is waiting"). The PC never
/// says what is asked, so neither can this.
fn toast_choice(app: &AppHandle, n: u64) {
    if app
        .webview_windows()
        .values()
        .any(|w| w.is_focused().unwrap_or(false))
        || !crate::notifications::may_post(app, crate::notifications::Kind::Choice)
    {
        return;
    }
    let body = if n > 1 {
        format!("{n} things to pick from. Open Atlas to answer.")
    } else {
        "Open Atlas to answer.".to_string()
    };
    crate::commands::notify(app, "Atlas has a question for you", &body);
}

/// Tells the owner a background job ENDED (backend jarvis_jobs.py, 2026-11-16;
/// the owner's ask: "send me notifications when I ask on task that takes a
/// while").
///
/// The frame is the module's own smallest copy - `{id, state, progress,
/// label, note, tainted}` - and this reads `id`, `state` and `label` and
/// **not** `note`, which used to carry a failure's error text (the PC no
/// longer sends it; see `jarvis_jobs._finish`). Nothing here reads the
/// result or the params: they never travel.
///
/// It is [`crate::notifications::Kind::Other`] on purpose. The owner was
/// never offered a switch for "a job finished", so there is none to honour,
/// and quiet hours leave it alone for the same reason they leave that kind
/// alone: this module names the four kinds that may wait, and a job he
/// started and is waiting on is not one of them.
async fn toast_job_done(app: AppHandle, data: serde_json::Value) {
    if !crate::notifications::may_post(&app, crate::notifications::Kind::Other) {
        return;
    }
    let Some(id) = data["id"].as_str().filter(|s| !s.is_empty()) else {
        return;
    };
    let state = data["state"].as_str().unwrap_or_default();
    let label = data["label"].as_str().unwrap_or_default().trim();
    let locked = crate::commands::toast_privacy_on(&app);
    let (title, body) = job_done_words(label, state, locked);
    // A Windows toast, tagged so a re-announcement replaces its own. On a
    // platform this app does not ship for, the same words through the one
    // plain door the other toasts use.
    #[cfg(windows)]
    crate::winrt_toast::notify_job_done(&app, &title, &body, id);
    #[cfg(not(windows))]
    crate::commands::notify(&app, &title, &body);
}

/// Shows a toast when a Live errand asked on this PC ends while Live is not on
/// here. The fixed words only (`errand_done_words`): the answer is in the
/// Atlas bar's chat, never on a toast.
async fn toast_errand_done(app: AppHandle, data: serde_json::Value) {
    if !crate::notifications::may_post(&app, crate::notifications::Kind::Other) {
        return;
    }
    let state = data["state"].as_str().unwrap_or_default();
    let locked = crate::commands::toast_privacy_on(&app);
    let (title, body) = errand_done_words(state, locked);
    crate::commands::notify(&app, &title, &body);
}

/// What a finished Live errand's toast says - the backend's own fixed words
/// (`jarvis_live_errands.NOTICE`, held to it by tests/live-errands.mjs).
/// Never the question and never the answer; a locked screen gets the kind of
/// thing only, as for a finished job.
pub(crate) fn errand_done_words(state: &str, locked: bool) -> (String, String) {
    let finished = state == "done";
    let body = match (locked, finished) {
        (true, true) => "An errand finished.",
        (true, false) => "An errand stopped.",
        (false, true) => "Your errand from Live is done. The answer is in your chat.",
        (false, false) => "Your errand from Live didn't finish.",
    };
    ("Atlas".to_string(), body.to_string())
}

/// What a finished job's toast says: the job's own label and its state,
/// never its result and never its error. Pure, so it is tested without a
/// window - the shape `commands::failure_body` uses for the same reason.
///
/// A locked screen (App lock on, or the private lists hidden) gets only the
/// KIND of thing: a job's label is the owner's own words, and a toast is
/// the one surface that can be read over a shoulder. That is the same rule
/// the handoff toast follows two functions up.
pub(crate) fn job_done_words(label: &str, state: &str, locked: bool) -> (String, String) {
    let finished = state == "done";
    if locked {
        return (
            "Atlas".to_string(),
            if finished {
                "A background job finished.".to_string()
            } else {
                "A background job stopped.".to_string()
            },
        );
    }
    let title = if label.is_empty() {
        "A background job".to_string()
    } else {
        label.to_string()
    };
    let body = if finished {
        "Finished. Open Tasks to see what it found."
    } else {
        "Stopped. Open Tasks to see what went wrong."
    };
    (title, body.to_string())
}

/// The state out of an `activity` event. Two shapes: the state at the top
/// level, or the rebuilt bus's `note()` shape, `{key, value: {state,
/// detail}}` (backend/rebuilt/jarvis_events.py `set_activity`). Reading only
/// the first left the tray on "idle" through every turn on the second.
fn activity_state(data: &serde_json::Value) -> Option<&str> {
    data["state"]
        .as_str()
        .or_else(|| data["value"]["state"].as_str())
}

/// The sentence out of an `activity` event, if it has one: `value.detail` on
/// the rebuilt bus (`set_activity`), or a top-level `detail` /
/// `activity_detail`. Blank means nothing to say. Capped at 500 characters,
/// the same cap jarvis-link.js applies.
fn activity_detail(data: &serde_json::Value) -> Option<String> {
    let text = data["value"]["detail"]
        .as_str()
        .or_else(|| data["detail"].as_str())
        .or_else(|| data["activity_detail"].as_str())?
        .trim();
    (!text.is_empty()).then(|| text.chars().take(500).collect())
}

/// Reads the activity state and the power mode at connect time (and again
/// on every `power` event, whose payload is only the mode string).
///
/// `GET /api/version` first. It did not carry either: the rebuilt
/// `jarvis_events.hello()` had no top-level `activity`, and
/// `capabilities.power` was a bare `true`, so `["power"]["mode"]` was always
/// absent and the desktop sat on "active" through quiet hours until the mode
/// next changed. `hello()` now sends both (backend/rebuilt/jarvis_events.py),
/// but the owner's server may be older - so anything still missing is read
/// from `GET /api/status`, which reports the power mode and is what the phone
/// reads (`StatusInfo.power`). Nothing here is guessed: absent stays absent.
///
/// True when it published a power mode (the caller of a `power` event falls
/// back to the event's own mode when it did not).
async fn prime_from_version(app: &AppHandle, base: &str) -> bool {
    let Some(version) = fetch_json(app, base, "/api/version").await else {
        return false;
    };
    let mut activity = version["activity"].as_str().map(str::to_string);
    let mut power = power_mode(&version["capabilities"]["power"]);
    let mut set_by = power_set_by(&version["capabilities"]["power"]);

    if activity.is_none() || power.is_none() {
        if let Some(status) = fetch_json(app, base, "/api/status").await {
            if activity.is_none() {
                activity = status["activity"].as_str().map(str::to_string);
            }
            if power.is_none() {
                power = power_mode(&status["power"]);
                set_by = power_set_by(&status["power"]).or_else(|| power_set_by(&status));
            }
        }
    }
    let activity = activity.unwrap_or_else(|| "idle".to_string());
    let published = power.is_some();
    // Lockdown's state rides on the handshake like the power mode; a PC
    // without it says nothing, and the link says off.
    let lockdown = lockdown_on(&version["capabilities"]["lockdown"]).unwrap_or(false);
    publish_link(app, |link| {
        link.activity = activity;
        if let Some(power) = power {
            link.power = power;
            link.power_set_by = set_by.clone();
        }
        link.lockdown = lockdown;
    });
    // Trusted mode may have been opened while this app was away. A PC without
    // it answers nothing here, and the bar says nothing.
    let trusted = fetch_json(app, base, "/api/asks_first")
        .await
        .map(|view| trusted_words(&view["trusted"]))
        .unwrap_or_default();
    publish_link(app, |link| {
        link.trusted = trusted.0;
        link.trusted_ended = trusted.1;
    });
    published
}

/// The `trusted` event's data (and `trusted` in `/api/asks_first`): the line
/// shown while the window is open, and the summary of the one that ended.
pub(crate) fn trusted_words(value: &serde_json::Value) -> (String, String) {
    let text = |key: &str| value[key].as_str().unwrap_or("").to_string();
    if value["on"].as_bool() == Some(true) {
        (text("line"), String::new())
    } else {
        (String::new(), text("ended"))
    }
}

/// `{"on": bool}` - the `lockdown` event's data, or `capabilities.lockdown`
/// in `/api/version`. `None` for anything else.
pub(crate) fn lockdown_on(value: &serde_json::Value) -> Option<bool> {
    value.get("on").and_then(|v| v.as_bool())
}

/// One authenticated GET, as JSON. `None` (and a line on stderr) on any
/// failure: a 401 body parses fine and would otherwise be read as state.
async fn fetch_json(app: &AppHandle, base: &str, path: &str) -> Option<serde_json::Value> {
    let client = reqwest::Client::builder()
        .connect_timeout(CONNECT_TIMEOUT)
        .timeout(FETCH_TIMEOUT)
        .no_proxy()
        // Never follow a redirect: reqwest would carry X-Jarvis-Token to
        // wherever it points (apps security audit L1).
        .redirect(reqwest::redirect::Policy::none())
        .build()
        .ok()?;
    let headers = commands::jarvis_headers(app).ok()?;
    match client
        .get(format!("{base}{path}"))
        .headers(headers)
        .send()
        .await
    {
        Ok(response) => {
            let status = response.status();
            if !status.is_success() {
                eprintln!("[jarvis] {path} answered HTTP {}", status.as_u16());
                return None;
            }
            match response.json().await {
                Ok(body) => Some(body),
                Err(err) => {
                    eprintln!("[jarvis] {path} returned something unreadable: {err}");
                    None
                }
            }
        }
        Err(err) => {
            eprintln!("[jarvis] {path} unavailable: {err}");
            None
        }
    }
}

/// The power mode out of either shape a server sends: the mode string itself
/// (`/api/status`'s `power`), or `jarvis_power.status()`'s dict with `mode`
/// (`/api/version`'s `capabilities.power`). A bare `true`/`false` - "the
/// module is installed" - carries no mode, and is `None`.
fn power_mode(value: &serde_json::Value) -> Option<String> {
    value
        .as_str()
        .or_else(|| value["mode"].as_str())
        .filter(|m| !m.is_empty())
        .map(str::to_string)
}

/// Who put Atlas in its current mode, in the words `tray.rs` understands:
/// "override" (a person), "schedule" (quiet hours), "idle" (the idle timer),
/// "standby_schedule" (the standby schedule, a job on the scheduler) or
/// "focus" (a focus session, which puts Atlas on Quiet - the faces show the
/// focus buddy for it, not a sleeping animal: owner, 2026-09-29).
///
/// `set_by` if the server sends it. `jarvis_power.status()` does not - it
/// has `why`, a sentence ("the owner, from this PC", "startup", ...) - so the
/// word is derived from that, and from `quiet_hours`, which is how the mode
/// can read "quiet" while the stored mode is still "active". Anything else is
/// `None`, which the tray shows as nothing rather than a guess.
fn power_set_by(value: &serde_json::Value) -> Option<String> {
    if let Some(explicit) = value["set_by"].as_str().filter(|s| !s.is_empty()) {
        return Some(explicit.to_string());
    }
    let why = value["why"].as_str().unwrap_or("").to_ascii_lowercase();
    // The standby schedule (backend jarvis_standby_schedule.py) records
    // itself as "the standby schedule" - not a person, and not quiet hours.
    if why == "the standby schedule" {
        return Some("standby_schedule".to_string());
    }
    // backend/jarvis_focus.py `WHY`, recorded by jarvis_power when a focus
    // session goes Quiet. A Quiet the owner sets afterwards replaces it with
    // "the owner, ..." (below), so a hand-set Quiet stays asleep.
    if why == "the focus session" {
        return Some("focus".to_string());
    }
    if why.starts_with("the owner") {
        return Some("override".to_string());
    }
    if why.contains("idle") {
        return Some("idle".to_string());
    }
    if value["quiet_hours"].as_bool() == Some(true) && value["mode"].as_str() == Some("quiet") {
        return Some("schedule".to_string());
    }
    None
}

/// Whether the queue's fallback re-read should run now.
///
/// THE bug this exists for (the owner's report of 2026-10-29): a card answered
/// on the phone stayed on the Atlas bar and the widget. Nothing on the desktop
/// re-reads `/api/pending` on a clock - `refresh_pending` runs on connect, on
/// resume and on an `approval` event - and that event is a poller diffing ids
/// (`jarvis_events._poll_approvals`), which catches its own exceptions and
/// publishes only on CHANGE. So a pump that is not running, that failed its one
/// database read, or a backend that restarted since, rings nothing: the card
/// sits there with live-looking Approve/Deny until the stream reconnects on its
/// own (the server closes it hourly) or the window is reloaded.
///
/// The conditions are the same two the phone's `QueueBeat.due` uses, for the
/// same reasons:
///
/// * `approvals > 0` - nothing is drawn from the queue otherwise, so there is
///   nothing a stale read could hold open, and an idle PC makes no request at
///   all. This is what keeps it from being a poll of the backend.
/// * `connected` - a stream that is down has its own recovery (`connect_once`'s
///   backoff loop), and `connected` is false from the moment it drops, so a
///   read that cannot work is never attempted.
///
/// `stale` is deliberately NOT a condition. A failed read is exactly what this
/// beat must recover from: every failure path (`mark_queue_unread`) sets
/// `stale`, and a successful read on a connected link clears it again
/// (`queue_read_landed`). A `!stale` term here - which this function had -
/// meant one transient `/api/pending` failure stopped the only retry that
/// could clear it, so Approve stayed refused until the hourly reconnect while
/// Deny still worked. The phone never had that term: `QueueBeat.due` has
/// always been `waiting > 0 && connected`, and a success there is the recovery
/// too. Two conditions, both platforms.
fn queue_beat_due(connected: bool, approvals: usize) -> bool {
    connected && approvals > 0
}

/// What a queue read leaves on the link when it FAILS.
///
/// The queue on screen is the last one we knew, not the current one, so the
/// link is `stale` and rule 4 refuses to act on it. Every failure path in
/// [`refresh_pending`] funnels through here.
fn queue_read_failed(link: &mut LinkState) {
    link.stale = true;
}

/// What a queue read leaves on the link when it LANDS: the new queue size, and
/// - only while the stream is connected - `stale` cleared.
///
/// The second half is the recovery rule, and it is deliberately here rather
/// than in each caller: one transient failure sets `stale` (see
/// [`queue_read_failed`]), and the next successful read is what makes the queue
/// trustworthy again. `dispatch`'s `approval` arm and the queue beat both need
/// exactly this, so it lives in one pure function they share - which is also
/// what lets a test drive failed-then-good with no app handle and no backend.
///
/// `connected` guards the connect-time read: [`refresh_pending`] runs once
/// before the `hello` frame, and a success there must not clear `stale` before
/// `hello` has said whether the resume point was still usable (that is
/// [`hello_may_clear_stale`]'s job).
fn queue_read_landed(link: &mut LinkState, approvals: usize) {
    link.approvals = approvals;
    if link.connected {
        link.stale = false;
    }
}

/// Re-reads the approval queue and hands the same list to all three surfaces.
///
/// This is the single place the desktop learns what is pending. Before the
/// fan-out the quickbar and the widget each fetched it on their own timers,
/// which meant two lists, two moments, and two chances to offer a decision on
/// something the other had already answered.
/// Re-reads `/api/pending`.
///
/// @return true only when the queue was actually re-read. The caller needs
/// that: every failure path below leaves the PREVIOUS queue in place and sets
/// `stale`, and a caller that then cleared `stale` unconditionally - which is
/// what `dispatch`'s `hello` branch did - re-enabled Approve and Deny over a
/// queue the code had just declared untrustworthy. Returning `()` is what made
/// that mistake invisible.
async fn refresh_pending(app: &AppHandle, base: &str) -> bool {
    let Ok(client) = reqwest::Client::builder()
        .connect_timeout(CONNECT_TIMEOUT)
        .timeout(FETCH_TIMEOUT)
        .no_proxy()
        // Never follow a redirect: reqwest would carry X-Jarvis-Token to
        // wherever it points (apps security audit L1).
        .redirect(reqwest::redirect::Policy::none())
        .build()
    else {
        return false;
    };
    let Ok(headers) = commands::jarvis_headers(app) else {
        return false;
    };

    // The status is checked before the body is trusted. It used to go straight
    // to `.json()`, and a 401/403/500 error body parses perfectly well — the
    // `or_else` chain below then yielded an empty list, so a refused request
    // silently WIPED the approval queue on all three surfaces while `stale`
    // stayed false and the approve buttons stayed live. A queued shell command
    // simply vanished.
    let body: serde_json::Value = match client
        .get(format!("{base}/api/pending"))
        .headers(headers)
        .send()
        .await
    {
        Ok(response) => {
            let status = response.status();
            if !status.is_success() {
                eprintln!(
                    "[jarvis] /api/pending answered HTTP {}; keeping the last known queue",
                    status.as_u16()
                );
                // Not knowing is not the same as knowing there is nothing.
                mark_queue_unread(app);
                return false;
            }
            match response.json().await {
                Ok(body) => body,
                Err(err) => {
                    eprintln!("[jarvis] /api/pending returned something unreadable: {err}");
                    mark_queue_unread(app);
                    return false;
                }
            }
        }
        Err(err) => {
            eprintln!("[jarvis] /api/pending unavailable: {err}");
            mark_queue_unread(app);
            return false;
        }
    };

    // The server has answered `{"pending": [...]}` and a bare array at
    // different points in its life; accept either rather than show an empty
    // queue when there is one.
    // `{"available": false, "pending": []}` means the gate module is not
    // installed — which is not the same as an empty queue, and the API spec
    // says a false capability means hide the UI, not show an empty one.
    let available = body["available"].as_bool().unwrap_or(true);
    let mut items: Vec<serde_json::Value> = body["pending"]
        .as_array()
        .or_else(|| body["items"].as_array())
        .or_else(|| body.as_array())
        .cloned()
        .unwrap_or_default();
    // Turn `expires_in` (seconds left, approval-expiry.patch) into a deadline
    // NOW, at the moment of the read. The windows may render this list much
    // later (a window opening reads the cached queue), and "150 s left" read
    // then would be wrong by however long it sat here.
    let now_ms = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_millis() as u64)
        .unwrap_or(0);
    for item in items.iter_mut() {
        stamp_expiry(item, now_ms);
    }

    let state = app.state::<StreamState>();
    let seeded = state
        .seeded
        .swap(true, std::sync::atomic::Ordering::Relaxed);
    let (arrived, left): (Vec<serde_json::Value>, Vec<String>) = {
        let mut slot = state
            .pending
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        let known: std::collections::HashSet<String> =
            slot.iter().filter_map(approval_id).collect();
        let fresh = items
            .iter()
            .filter(|item| approval_id(item).is_some_and(|id| !known.contains(&id)))
            .cloned()
            .collect();
        let left = ids_that_left(&slot, &items);
        *slot = items.clone();
        (fresh, left)
    };
    // A card that is no longer waiting - decided anywhere (this PC, the
    // phone, a toast), timed out or cancelled - must not leave its toast
    // sitting in the Action Centre with a Deny button that can only fail.
    #[cfg(windows)]
    for id in &left {
        crate::winrt_toast::remove_approval(id);
    }
    #[cfg(not(windows))]
    let _ = left;
    publish_link(app, |link| queue_read_landed(link, items.len()));
    state
        .queue_read
        .store(true, std::sync::atomic::Ordering::Relaxed);

    // The ping. A gate that arrives while the owner is in another window
    // produced nothing they could perceive without looking: the tray icon went
    // amber, and that was the whole signal. A screen reader heard it only if
    // the spotlight happened to be the focused window, because the live region
    // is in the page.
    //
    // One toast per gate, and only for ids this process has not already seen —
    // `/api/pending` is re-read on connect, on resume and on every `approval`
    // event, and a re-read is not an arrival. `seeded` suppresses the first
    // read entirely: a queue that was already waiting when the app started is
    // not five things arriving at once.
    //
    // The toast says what wants a decision and never offers one. There is no
    // action on it, because an action on a notification is a decision made
    // without the risk line, the `raised` block or the source in front of you.
    // Read once for this batch: while App lock is on, a toast says the
    // card's title only (`toast_words`).
    // Also while the Brain's private lists are hidden (`toast_privacy_on`):
    // a card's own body can quote the owner's words.
    let app_lock = seeded && !arrived.is_empty() && crate::commands::toast_privacy_on(app);
    for item in arrived.iter().filter(|_| seeded) {
        // An approval card's toast is NEVER silenced - not by a switch (there
        // is none for it) and not by quiet hours (notifications.rs): a
        // decision nobody was told about is rule 4 failing quietly. The gate
        // is called here ON PURPOSE, so the rule lives at the site and not
        // only in a test: `Kind::Approval` can only ever answer yes, and
        // notifications.rs's own tests hold every minute of the day to that.
        if !crate::notifications::may_post(app, crate::notifications::Kind::Approval) {
            continue;
        }
        // `notice` is built server-side by jarvis_gate.notice_for, from the
        // action name and the risk table — it never reads `detail`, `prompt`
        // or the contents of `raised`, so it is safe to display anywhere. One
        // source of wording, so this and the phone cannot describe the same
        // waiting decision two different ways.
        let notice = &item["notice"];

        // Every card gets a toast; the weight decides only whether it makes
        // a sound (docs/ARCHITECTURE.md §3, rule 1: "heavy" interrupts,
        // "normal" arrives silently and waits to be found). A normal card -
        // most settings, which raise one when a button in Settings is
        // pressed - used to get NO toast at all, only the tray's colour, and
        // sat unseen until it expired (the creativity audit, 2026-09-25). The
        // phone already posts a normal card to its quiet channel; this is the
        // same rule. Missing `weight` (an older backend) is read as heavy.
        let silent = notice["weight"].as_str() == Some("normal");
        let (title, body) = toast_words(item, app_lock);

        // `action_type_id` is accepted by tauri-plugin-notification's builder
        // but the DESKTOP implementation (notify_rust, win7_notifications)
        // never reads it — actions are a mobile-only feature of that plugin.
        // Checked in tauri-plugin-notification-2.4.0/src/desktop.rs rather
        // than assumed. winrt_toast.rs goes around it with a real WinRT
        // toast on Windows; see that module's own doc for exactly what is
        // and is not verified about it. `deny_ok` is "always true" per
        // docs/ARCHITECTURE.md's own contract table, so no per-item check is
        // needed before offering the button.
        //
        // The tray's attention state is unconditional on any pending item,
        // heavy or not - that is the "waits to be found" half of the same
        // rule, a passive, glanceable signal rather than an interruption,
        // and it is correct for it to stay unconditional.
        #[cfg(windows)]
        {
            let id = approval_id(item).unwrap_or_default();
            crate::winrt_toast::notify_approval(app, &title, &body, &id, silent);
        }
        #[cfg(not(windows))]
        {
            let _ = silent;
            crate::commands::notify(app, &title, &body);
        }
    }

    let mut shown = items.clone();
    hide_private_cards(&mut shown, crate::lock::private_hidden(app));
    crate::emit_all(
        app,
        crate::events::APPROVALS_CHANGED,
        serde_json::json!({ "count": shown.len(), "items": shown, "available": available }),
    );
    true
}

/// The gate action of an overnight tag suggestion (JARVIS-API section 104.3).
const TAG_SUGGEST_ACTION: &str = "chat_tag_suggest";

/// While the private lists are hidden ("Windows Hello for private answers"),
/// a tag-suggestion card must not carry the chat's title: its `detail.text`,
/// `prompt` and `summary` become the PC's `detail.text_hidden` (the same card
/// with the `Chat:` line reading `A chat from 28 Sep, 14:05`), and
/// `text_hidden` itself is dropped. A card with no usable `text_hidden`
/// fails closed to no words at all (its title still says what it is). Every
/// other card is untouched. `hidden` false leaves the list as it is.
pub(crate) fn hide_private_cards(items: &mut [serde_json::Value], hidden: bool) {
    if !hidden {
        return;
    }
    for item in items.iter_mut() {
        if item["action"].as_str() != Some(TAG_SUGGEST_ACTION) {
            continue;
        }
        let detail = match &item["detail"] {
            serde_json::Value::String(raw) => serde_json::from_str::<serde_json::Value>(raw).ok(),
            other => Some(other.clone()),
        };
        let safe = detail
            .as_ref()
            .and_then(|d| d["text_hidden"].as_str())
            .map(str::trim)
            .filter(|t| !t.is_empty())
            .unwrap_or("")
            .to_string();
        if let Some(obj) = item.as_object_mut() {
            obj.insert("detail".into(), serde_json::json!({ "text": safe }));
            for key in ["prompt", "summary"] {
                if obj.contains_key(key) {
                    obj.insert(key.into(), serde_json::json!(safe));
                }
            }
        }
    }
}

/// Sends the queue to every window again with the private cards hidden. Called
/// the moment the private lists become hidden, so a suggestion card already on
/// screen loses its chat title then, not at the next queue read.
pub(crate) fn rebroadcast_pending(app: &AppHandle) {
    let mut items = app.state::<StreamState>().pending();
    hide_private_cards(&mut items, true);
    crate::emit_all(
        app,
        crate::events::APPROVALS_CHANGED,
        serde_json::json!({ "count": items.len(), "items": items, "available": true }),
    );
}

/// The ids that were in the previous queue and are not in the new one: the
/// cards that left, for any reason. Pure, so it is tested.
pub(crate) fn ids_that_left(
    previous: &[serde_json::Value],
    current: &[serde_json::Value],
) -> Vec<String> {
    let now: std::collections::HashSet<String> = current.iter().filter_map(approval_id).collect();
    previous
        .iter()
        .filter_map(approval_id)
        .filter(|id| !now.contains(id))
        .collect()
}

/// What a card's toast says: the notice's title and body, built by the PC
/// from its own tables (`jarvis_gate.notice_for`, never `detail` or
/// `prompt`). While App lock is on, the title only - as on the widget, whose
/// locked card shows the notice's title and nothing more. A row without a
/// notice (a backend older than approval-notice.patch) gets the same
/// fallback title every window builds from the action's name
/// (card-words.js `fallbackTitle`).
pub(crate) fn toast_words(item: &serde_json::Value, app_lock: bool) -> (String, String) {
    let notice = &item["notice"];
    let title = notice["title"]
        .as_str()
        .map(str::trim)
        .filter(|t| !t.is_empty())
        .map(str::to_string)
        .unwrap_or_else(|| fallback_title(item["action"].as_str().unwrap_or("")));
    if app_lock {
        return (title, String::new());
    }
    let body = notice["body"]
        .as_str()
        .map(str::trim)
        .filter(|b| !b.is_empty())
        .unwrap_or("Nothing runs until you decide.")
        .to_string();
    (title, body)
}

/// The PC's title for an action it has no phrase for, letter for letter
/// `jarvis_card_words.title_for`'s fallback and card-words.js's
/// `fallbackTitle` (tests/fixtures/card-words-cases.json, `fallback`).
pub(crate) fn fallback_title(action: &str) -> String {
    let cleaned: String = action
        .chars()
        .map(|c| if c.is_ascii_alphanumeric() { c } else { ' ' })
        .collect();
    let words = cleaned.split_whitespace().collect::<Vec<_>>().join(" ");
    let words: String = words.chars().take(60).collect();
    let words = words.trim();
    if words.is_empty() {
        "Atlas is asking for your approval".to_string()
    } else {
        format!("Atlas wants your OK for \"{words}\"")
    }
}

/// An approval row's id, as text. The gate's ids are strings today, but a
/// number is accepted too: reading only strings meant a numeric id was never
/// "seen", so it was never toasted and never counted as known - every
/// re-read looked like nothing had arrived. `jarvis-link.js` already turns a
/// number into a string (`String(row.id)`), so this is the same id the
/// windows answer with.
pub(crate) fn approval_id(item: &serde_json::Value) -> Option<String> {
    match &item["id"] {
        serde_json::Value::String(s) if !s.trim().is_empty() => Some(s.trim().to_string()),
        serde_json::Value::Number(n) => Some(n.to_string()),
        _ => None,
    }
}

/// The gate's own cut on a card's `detail`: `json.dumps(detail)[:4000]` in
/// `jarvis_gate`. A string exactly this long that no longer parses was cut
/// off before it reached the card, so what is on screen is not the whole of
/// what would run. Kept beside `jarvis-link.js`'s `GATE_DETAIL_LIMIT`, which
/// must be the same number.
pub(crate) const GATE_DETAIL_LIMIT: usize = 4000;

/// Whether a card's request was cut off at the gate, so approving it would
/// approve something nobody has seen in full.
///
/// `jarvis-link.js` computes this as `cutOff` for the pages, and the two
/// shipped pages disable their Approve button with it. That is a courtesy,
/// not a gate: `answer_approval` is the one command that sends a decision,
/// and any window holding the `approvals` capability reaches it. So the same
/// question is answered here, off the same row, and the command refuses on
/// it - the way rule 4's staleness check was moved into the command after the
/// same lesson (see the comment above it in `commands.rs`).
///
/// A row the PC itself marks `cut` is cut, whatever its detail looks like.
/// An absent `detail`, an object `detail`, and a short unparsed string are
/// all NOT cut off. A long unparsed string is. Those are the same three cases
/// `normaliseApproval` distinguishes, so the two sides cannot disagree about
/// a card.
pub(crate) fn detail_was_cut_off(item: &serde_json::Value) -> bool {
    if item["cut"] == true {
        return true;
    }
    match &item["detail"] {
        serde_json::Value::String(raw) => {
            raw.len() >= GATE_DETAIL_LIMIT
                && serde_json::from_str::<serde_json::Value>(raw).is_err()
        }
        _ => false,
    }
}

/// Longest `expires_in` read as a real countdown. The shipped gate waits 180
/// seconds; anything over a day is a wrong unit or a bug, and showing no
/// countdown beats showing a wrong one.
const MAX_EXPIRES_IN_SECS: f64 = 24.0 * 3600.0;

/// Adds `expires_at_ms` (this machine's clock) to a row that carries
/// `expires_in` and no deadline of its own. Leaves every other row alone.
fn stamp_expiry(item: &mut serde_json::Value, now_ms: u64) {
    if item.get("expires_at_ms").is_some_and(|v| v.is_number()) {
        return;
    }
    let Some(secs) = item.get("expires_in").and_then(|v| v.as_f64()) else {
        return;
    };
    if !secs.is_finite() || !(0.0..=MAX_EXPIRES_IN_SECS).contains(&secs) {
        return;
    }
    if let Some(obj) = item.as_object_mut() {
        obj.insert(
            "expires_at_ms".to_string(),
            serde_json::json!(now_ms + (secs * 1000.0) as u64),
        );
    }
}

/// A read of `/api/pending` failed: the queue on screen is the last one we
/// knew, not the current one. Every failure path goes through here so none of
/// them can set `stale` and forget `queue_read`, or the other way round.
fn mark_queue_unread(app: &AppHandle) {
    app.state::<StreamState>()
        .queue_read
        .store(false, std::sync::atomic::Ordering::Relaxed);
    publish_link(app, queue_read_failed);
}

/// Whether the PC's event list started again since the last `hello`: its
/// numbers are now behind ours, or its start number changed (which also
/// catches a restarted PC that has already counted past our resume point).
fn bus_restarted(last_boot: &str, boot: &str, latest: Option<u64>, last_id: u64) -> bool {
    let new_start = !last_boot.is_empty() && !boot.is_empty() && last_boot != boot;
    new_start || matches!(latest, Some(latest) if last_id > 0 && latest < last_id)
}

/// Whether a `hello` frame may clear `stale` on its own.
///
/// Only when the server says we are caught up (`hello_stale` false), the bus
/// has not been renumbered by a backend restart, AND the approval queue was
/// actually read on this connection. The last condition is the one that was
/// missing: `hello {stale: false}` says the EVENT ring is intact, not that we
/// hold the current queue.
fn hello_may_clear_stale(hello_stale: bool, renumbered: bool, queue_read: bool) -> bool {
    !(hello_stale || renumbered) && queue_read
}

/// Applies a link change and, if anything moved, tells every window and repaints
/// the tray. One function so a caller cannot update the state and forget one of
/// the two consumers.
pub(crate) fn publish_link<F: FnOnce(&mut LinkState)>(app: &AppHandle, edit: F) {
    let Some(next) = app.state::<StreamState>().update(edit) else {
        return;
    };
    crate::emit_all(app, crate::events::JARVIS_LINK, next.clone());
    crate::push_to_hud(app, "link", &next);
    // A first launch built the HUD before the backend wrote its token; the
    // link changing is when that token certainly exists. No-op if unchanged.
    crate::configure_hud(app);
    crate::tray::on_link_changed(app, &next);
}

// ---------------------------------------------------------------------------
// Resume point
// ---------------------------------------------------------------------------

fn load_resume(app: &AppHandle) -> u64 {
    use tauri_plugin_store::StoreExt;
    app.store(commands::SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get(RESUME_KEY))
        .and_then(|value| value.as_u64())
        .unwrap_or(0)
}

fn load_boot(app: &AppHandle) -> String {
    use tauri_plugin_store::StoreExt;
    app.store(commands::SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get(BOOT_KEY))
        .and_then(|value| value.as_str().map(str::to_string))
        .unwrap_or_default()
}

/// Writes the resume point, at most every [`RESUME_SAVE_INTERVAL`] unless
/// `force` (which the disconnect path passes, because the next thing that
/// happens may be the process going away).
/// Writes the resume point now: called when the app exits, so a restart
/// does not replay events this run already handled.
pub(crate) fn save_resume_now(app: &AppHandle) {
    save_resume(app, true);
}

fn save_resume(app: &AppHandle, force: bool) {
    use tauri_plugin_store::StoreExt;
    static LAST: Mutex<Option<Instant>> = Mutex::new(None);

    let id = app.state::<StreamState>().link().last_id;
    let boot = app.state::<StreamState>().link().boot;
    if id == 0 && boot.is_empty() {
        return;
    }
    {
        let mut last = LAST.lock().unwrap_or_else(|p| p.into_inner());
        let due = last.is_none_or(|at| at.elapsed() >= RESUME_SAVE_INTERVAL);
        if !force && !due {
            return;
        }
        *last = Some(Instant::now());
    }
    if let Ok(store) = app.store(commands::SETTINGS_STORE) {
        store.set(RESUME_KEY, serde_json::json!(id));
        store.set(BOOT_KEY, serde_json::json!(boot));
        if let Err(err) = store.save() {
            eprintln!("[jarvis] unable to persist the event resume point: {err}");
        }
    }
}

#[cfg(test)]
mod power_prime_tests {
    use super::{power_mode, power_set_by};
    use serde_json::json;

    /// The shape the rebuilt hello() sends now: jarvis_power.status().
    #[test]
    fn the_mode_is_read_from_the_power_status_dict() {
        let caps = json!({"mode": "quiet", "why": "startup", "quiet_hours": true});
        assert_eq!(power_mode(&caps).as_deref(), Some("quiet"));
        assert_eq!(power_set_by(&caps).as_deref(), Some("schedule"));
        let by_timetable = json!({"mode": "standby", "why": "the standby schedule"});
        assert_eq!(
            power_set_by(&by_timetable).as_deref(),
            Some("standby_schedule")
        );
    }

    /// The shape it used to send, and still does on an older server: a bare
    /// flag. No mode in it - so the caller falls back to /api/status.
    #[test]
    fn a_bare_flag_has_no_mode() {
        assert_eq!(power_mode(&json!(true)), None);
        assert_eq!(power_mode(&json!(false)), None);
        assert_eq!(power_set_by(&json!(true)), None);
    }

    /// /api/status's shape: the mode string itself.
    #[test]
    fn the_status_route_s_plain_string_is_read() {
        assert_eq!(power_mode(&json!("standby")).as_deref(), Some("standby"));
    }

    #[test]
    fn who_set_it_is_derived_from_why() {
        let by_hand = json!({"mode": "quiet", "why": "the owner, from this PC"});
        assert_eq!(power_set_by(&by_hand).as_deref(), Some("override"));
        let idle = json!({"mode": "quiet", "why": "idle for 30 minutes"});
        assert_eq!(power_set_by(&idle).as_deref(), Some("idle"));
        let explicit = json!({"mode": "quiet", "set_by": "override"});
        assert_eq!(power_set_by(&explicit).as_deref(), Some("override"));
        // CONTROL: an ordinary startup says nothing rather than guessing.
        let startup = json!({"mode": "active", "why": "startup", "quiet_hours": false});
        assert_eq!(power_set_by(&startup), None);
    }

    /// A focus session's Quiet is named, so the faces can show the focus
    /// buddy instead of a sleeping animal (owner, 2026-09-29). It is the
    /// backend's own sentence (`jarvis_focus.WHY`); the owner's own Quiet
    /// is a different sentence and stays "override".
    #[test]
    fn a_focus_sessions_quiet_is_named() {
        let focus = json!({"mode": "quiet", "why": "the focus session"});
        assert_eq!(power_set_by(&focus).as_deref(), Some("focus"));
        let by_hand = json!({"mode": "quiet", "why": "the owner, from this PC"});
        assert_eq!(power_set_by(&by_hand).as_deref(), Some("override"));
    }
}

#[cfg(test)]
mod tests {

    #[test]
    fn a_tag_suggestion_card_loses_the_chat_title_while_lists_are_hidden() {
        let card = || {
            serde_json::json!({
                "id": "p1", "action": "chat_tag_suggest",
                "prompt": "Chat: \"Roof budget\"",
                "detail": {"text": "Chat: \"Roof budget\"", "text_hidden": "Chat: A chat from 28 Sep, 14:05", "what": "x"},
            })
        };
        let other =
            serde_json::json!({"id": "p2", "action": "send_email", "detail": {"text": "keep"}});
        let mut same = vec![card(), other.clone()];
        hide_private_cards(&mut same, false);
        assert_eq!(same[0], card());
        let mut hidden = vec![card(), other.clone()];
        hide_private_cards(&mut hidden, true);
        assert_eq!(
            hidden[0]["detail"]["text"],
            "Chat: A chat from 28 Sep, 14:05"
        );
        assert!(hidden[0]["detail"].get("text_hidden").is_none());
        assert_eq!(hidden[0]["prompt"], "Chat: A chat from 28 Sep, 14:05");
        assert!(!hidden[0].to_string().contains("Roof"));
        assert_eq!(hidden[1], other);
        // A detail that arrived as an unparsed string still hides the title;
        // one with no hidden text fails closed to no words.
        let mut odd = vec![
            serde_json::json!({"action": "chat_tag_suggest", "detail": card()["detail"].to_string()}),
            serde_json::json!({"action": "chat_tag_suggest", "detail": "Chat: \"Roof\" (cut off"}),
        ];
        hide_private_cards(&mut odd, true);
        assert_eq!(odd[0]["detail"]["text"], "Chat: A chat from 28 Sep, 14:05");
        assert_eq!(odd[1]["detail"]["text"], "");
        assert!(!odd.iter().any(|i| i.to_string().contains("Roof")));
    }
    use super::*;

    /// A card whose `detail` the gate cut at 4000 characters must be refused
    /// by `answer_approval`, not merely by a disabled button - see the
    /// comment on `detail_was_cut_off`. These are the same three cases
    /// `normaliseApproval` in `jarvis-link.js` distinguishes, so the two sides
    /// cannot disagree about a card.
    #[test]
    fn a_cut_off_detail_is_recognised_and_a_whole_one_is_not() {
        // Unparsed AND exactly as long as the gate's cut: the request was cut.
        let cut = "x".repeat(GATE_DETAIL_LIMIT);
        assert!(detail_was_cut_off(&serde_json::json!({ "detail": cut })));
        // Longer is cut too (the gate's slice is the only producer, but a
        // future one that appends must not slip through).
        let longer = "x".repeat(GATE_DETAIL_LIMIT + 1);
        assert!(detail_was_cut_off(&serde_json::json!({ "detail": longer })));

        // The PC's own mark, on a card whose text looks whole.
        assert!(detail_was_cut_off(
            &serde_json::json!({ "cut": true, "detail": { "text": "hi" } })
        ));
        assert!(!detail_was_cut_off(
            &serde_json::json!({ "cut": false, "detail": { "text": "hi" } })
        ));

        // A SHORT string that does not parse is an older card's own shape, not
        // a truncation - approving it must stay available.
        assert!(!detail_was_cut_off(
            &serde_json::json!({ "detail": "Chat: \"Roof\" (cut off" })
        ));
        // A long string that still PARSES was never cut.
        let parses = format!("{{\"text\":\"{}\"}}", "y".repeat(GATE_DETAIL_LIMIT));
        assert!(parses.len() >= GATE_DETAIL_LIMIT);
        assert!(!detail_was_cut_off(
            &serde_json::json!({ "detail": parses })
        ));
        // The object shape, and no detail at all.
        assert!(!detail_was_cut_off(
            &serde_json::json!({ "detail": { "text": "hi" } })
        ));
        assert!(!detail_was_cut_off(&serde_json::json!({ "id": "p1" })));
    }

    /// The toast's title is the one every window shows: the notice's, else
    /// the PC's own fallback - held to the shared card-words file.
    #[test]
    fn a_toast_says_the_cards_title_the_same_as_every_window() {
        let cases: serde_json::Value =
            serde_json::from_str(include_str!("../../tests/fixtures/card-words-cases.json"))
                .expect("card-words-cases.json");
        for c in cases["fallback"].as_array().expect("fallback") {
            let action = c["action"].as_str().unwrap_or("");
            assert_eq!(
                fallback_title(action),
                c["title"].as_str().unwrap(),
                "{action}"
            );
            let row = serde_json::json!({ "id": "x", "action": action });
            assert_eq!(toast_words(&row, false).0, c["title"].as_str().unwrap());
        }
        for c in cases["titles"].as_array().expect("titles") {
            let row = serde_json::json!({ "id": "x", "action": c["action"],
                "notice": { "title": c["title"], "body": "Why. Nothing has happened yet." } });
            assert_eq!(toast_words(&row, false).0, c["title"].as_str().unwrap());
        }
    }

    /// App lock: the title only, never the body.
    #[test]
    fn under_app_lock_a_toast_is_the_title_only() {
        let row = serde_json::json!({ "id": "x", "action": "send_email",
            "notice": { "title": "Atlas wants to send an email", "body": "There is no unsend." } });
        assert_eq!(
            toast_words(&row, true),
            ("Atlas wants to send an email".to_string(), String::new())
        );
        assert_eq!(toast_words(&row, false).1, "There is no unsend.");
    }

    #[test]
    fn a_card_that_leaves_the_queue_has_its_toast_withdrawn() {
        let row = |id: &str| serde_json::json!({ "id": id });
        let before = vec![row("a"), row("b"), serde_json::json!({ "id": 7 })];
        // b was decided, 7 timed out: both leave; a stays.
        assert_eq!(
            ids_that_left(&before, &[row("a"), row("c")]),
            vec!["b".to_string(), "7".to_string()]
        );
        // Nothing left, or a queue that only grew: nothing to withdraw.
        assert!(ids_that_left(&before, &before).is_empty());
        assert!(ids_that_left(&[], &[row("a")]).is_empty());
        // The whole queue emptied: every toast goes.
        assert_eq!(ids_that_left(&[row("a"), row("b")], &[]).len(), 2);
        // A row with no id was never toasted, so it is never withdrawn.
        assert!(ids_that_left(&[serde_json::json!({})], &[]).is_empty());
    }

    /// The default must be stale: before the first hello nothing is known, and
    /// a UI that enables approve/deny on launch would be answering a queue it
    /// has not read.
    #[test]
    fn activity_state_reads_both_shapes() {
        let flat = serde_json::json!({"state": "thinking"});
        let noted = serde_json::json!({"key": "activity",
            "value": {"state": "working", "detail": "Using calculator..."}});
        assert_eq!(activity_state(&flat), Some("thinking"));
        assert_eq!(activity_state(&noted), Some("working"));
        assert_eq!(activity_state(&serde_json::json!({})), None);
    }

    /// The reconnect case from the audit: the queue read made just before the
    /// hello frame failed (backend restarting, 503), then `hello {stale:
    /// false}` arrived. Approve and Deny must stay disabled.
    #[test]
    fn a_new_start_number_or_lower_ids_mean_the_pc_restarted() {
        assert!(bus_restarted("aa", "bb", Some(900), 40));
        assert!(bus_restarted("aa", "aa", Some(3), 40));
        assert!(!bus_restarted("aa", "aa", Some(41), 40));
        assert!(!bus_restarted("", "bb", Some(41), 40));
        assert!(!bus_restarted("aa", "", None, 40));
    }

    #[test]
    fn a_clean_hello_after_a_failed_queue_read_stays_stale() {
        assert!(!hello_may_clear_stale(false, false, false));
    }

    #[test]
    fn a_clean_hello_after_a_good_queue_read_clears_stale() {
        assert!(hello_may_clear_stale(false, false, true));
    }

    #[test]
    fn a_stale_or_renumbered_hello_never_clears_stale_by_itself() {
        // Those two re-read everything first and clear `stale` only if the
        // re-read lands; the hello alone never does.
        assert!(!hello_may_clear_stale(true, false, true));
        assert!(!hello_may_clear_stale(false, true, true));
        assert!(!hello_may_clear_stale(true, true, false));
    }

    #[test]
    fn a_fresh_state_has_not_read_the_queue() {
        let state = StreamState::default();
        assert!(!state.queue_read.load(std::sync::atomic::Ordering::Relaxed));
    }

    #[test]
    fn an_approval_id_may_be_a_string_or_a_number() {
        assert_eq!(
            approval_id(&serde_json::json!({"id": "a1"})),
            Some("a1".to_string())
        );
        assert_eq!(
            approval_id(&serde_json::json!({"id": 12})),
            Some("12".to_string())
        );
        assert_eq!(approval_id(&serde_json::json!({"id": ""})), None);
        assert_eq!(approval_id(&serde_json::json!({"id": null})), None);
        assert_eq!(approval_id(&serde_json::json!({})), None);
    }

    #[test]
    fn expires_in_becomes_a_deadline_at_read_time() {
        let mut row = serde_json::json!({"id": "a1", "expires_in": 150});
        stamp_expiry(&mut row, 1_000_000);
        assert_eq!(row["expires_at_ms"], serde_json::json!(1_150_000u64));

        // A deadline the server already sent is kept.
        let mut kept = serde_json::json!({"expires_at_ms": 5, "expires_in": 150});
        stamp_expiry(&mut kept, 1_000_000);
        assert_eq!(kept["expires_at_ms"], serde_json::json!(5));

        // Absent, negative, or absurd: no countdown rather than a wrong one.
        for bad in [
            serde_json::json!({}),
            serde_json::json!({"expires_in": -1}),
            serde_json::json!({"expires_in": "150"}),
            serde_json::json!({"expires_in": 90_000_000}),
        ] {
            let mut row = bad.clone();
            stamp_expiry(&mut row, 1_000_000);
            assert!(row.get("expires_at_ms").is_none(), "{bad}");
        }
    }

    /// The `activity` events the real bus sends, captured by
    /// backend/test_chat_stream_contract.py from rebuilt jarvis_events.py's
    /// own `set_activity`.
    #[test]
    fn activity_detail_is_read_from_the_real_event() {
        let doc: serde_json::Value =
            serde_json::from_str(include_str!("../../tests/fixtures/chat-stream-cases.json"))
                .unwrap();
        let events = doc["activity_events"].as_array().expect("activity_events");
        assert!(!events.is_empty());
        for case in events {
            let data = &case["data"];
            assert_eq!(
                activity_state(data),
                case["expect"]["state"].as_str(),
                "{}",
                case["name"]
            );
            assert_eq!(
                activity_detail(data).as_deref(),
                case["expect"]["detail"].as_str(),
                "{}",
                case["name"]
            );
        }
    }

    #[test]
    fn starts_stale() {
        let link = LinkState::default();
        assert!(link.stale);
        assert!(!link.connected);
        assert_eq!(link.approvals, 0);
    }
}

/// The owner's ask of 2026-10-17: a waiting approval pulls the HUD up. A window
/// cannot exist in a test, so the test calls the SAME seam `dispatch` calls -
/// `raise_hud_for_event` - with a recorder in place of the show: it tests the
/// rule, and `dispatch`'s own arm is one line of plumbing around it.
#[cfg(test)]
mod hud_raise_tests {
    use super::{brings_a_new_card, raise_hud_for_event};
    use std::cell::Cell;

    /// A card that has just arrived must raise the HUD: the card "pulls up
    /// fully" instead of the bar appearing.
    #[test]
    fn a_new_card_raises_the_hud() {
        let raised = Cell::new(false);
        raise_hud_for_event("approval", true, || raised.set(true));
        assert!(raised.get(), "a new card must raise the HUD");
    }

    /// CONTROL. "Raise on everything" would pass the test above and put the
    /// window up all day - the opposite of the ask. A reconnect (`hello`) is not
    /// an arrival: it re-reads the queue, it does not say a new card is waiting,
    /// and the HUD is built hidden at login on purpose.
    #[test]
    fn an_ordinary_event_does_not_raise_the_hud() {
        for name in [
            "hello",
            "activity",
            "attention",
            "power",
            "word",
            "schedule",
        ] {
            let raised = Cell::new(false);
            raise_hud_for_event(name, true, || raised.set(true));
            assert!(!raised.get(), "{name} raised the HUD");
        }
    }

    /// CONTROL, and the one the backend's poller makes necessary: `approval`
    /// also rings when a card is ANSWERED elsewhere (it notes a change in the
    /// pending ids). A resolution must not pop the window up.
    #[test]
    fn an_answer_to_a_card_does_not_raise_the_hud() {
        let raised = Cell::new(false);
        raise_hud_for_event("approval", false, || raised.set(true));
        assert!(!raised.get(), "answering a card must not raise the HUD");
    }

    /// And the comparison itself: an id that was not there is an arrival; a list
    /// that only shrank is not.
    #[test]
    fn only_an_added_id_counts_as_an_arrival() {
        let one = vec!["a".to_string()];
        let two = vec!["a".to_string(), "b".to_string()];
        assert!(brings_a_new_card(&one, &two));
        assert!(
            !brings_a_new_card(&two, &one),
            "a removal is not an arrival"
        );
        assert!(!brings_a_new_card(&two, &two));
        assert!(brings_a_new_card(&one, &["b".to_string()]));
    }

    /// The queue's fallback beat: the whole matrix, so the rule cannot drift
    /// into a poll of a quiet backend or into silence over a live card.
    ///
    /// This is the desktop half of the owner's 2026-10-29 report - a card
    /// answered on the phone stayed on the bar and the widget because nothing
    /// re-reads `/api/pending` without an `approval` event to ask. The phone's
    /// `QueueBeat.due` is the same TWO conditions; a change to either that
    /// stops the two agreeing shows up as a difference between this test and
    /// `QueueBeatTest`.
    use super::{
        next_read_step, queue_beat_due, queue_read_failed, queue_read_landed, LinkState, ReadStep,
    };
    use std::time::Duration;

    #[test]
    fn the_queue_beat_runs_only_for_a_waiting_card_on_a_connected_link() {
        assert!(
            queue_beat_due(true, 1),
            "a card waiting on a connected link is exactly the case the beat is for"
        );
        assert!(queue_beat_due(true, 3), "a queue re-reads the same way");
        assert!(
            !queue_beat_due(true, 0),
            "with nothing waiting there is nothing a stale read could hold open, \
             so an idle PC must make no request at all"
        );
        assert!(
            !queue_beat_due(false, 2),
            "a stream that is down has its own recovery; a side-fetch would only fail"
        );
        // `stale` is deliberately not a parameter: a failed read sets it, and
        // the next beat's successful read is what clears it. The test below
        // drives exactly that; `QueueBeatTest` holds the phone to the same two
        // conditions.
    }

    /// The recovery half of the "failed beat blocks Approve" defect: one
    /// failed beat must not switch off the next beat, and that beat's success
    /// must clear `stale` again.
    ///
    /// Both halves are the real functions `mark_queue_unread` and
    /// `refresh_pending` apply to the link, so this needs no app handle and no
    /// backend.
    #[test]
    fn a_failed_queue_beat_is_recovered_by_the_next_read() {
        let mut link = LinkState {
            connected: true,
            stale: false,
            approvals: 1,
            ..LinkState::default()
        };
        queue_read_failed(&mut link);
        assert!(link.stale, "a failed read must mark the queue unread");
        assert!(
            queue_beat_due(link.connected, link.approvals),
            "the beat must still run on a stale link - its own read is the recovery"
        );

        queue_read_landed(&mut link, 0);
        assert!(
            !link.stale,
            "a successful read on a connected link is what clears `stale`"
        );
        assert_eq!(
            link.approvals, 0,
            "the successful read's queue must replace the old one"
        );
    }

    /// BEHAVIOURAL, not a source pin: silence is decided by an ABSOLUTE
    /// deadline, so a beat that keeps firing cannot move it.
    ///
    /// This is the regression the old shape had: `tokio::time::timeout` was
    /// rebuilt around a rebuilt `response.chunk()` on every pass, so each 30 s
    /// beat restarted the 70 s silence clock and `"Atlas went quiet"` could
    /// never fire. If silence never wins, the outer guard expires and this test
    /// FAILS instead of hanging.
    #[tokio::test]
    async fn silence_wins_at_the_absolute_deadline_while_the_beat_keeps_firing() {
        let silence = Duration::from_millis(300);
        let beat = Duration::from_millis(100);
        let started = tokio::time::Instant::now();
        let last_chunk_at = started;
        let mut beat_at = started + beat;
        let mut beats = 0usize;

        let outcome = tokio::time::timeout(silence * 2, async {
            loop {
                match next_read_step(
                    std::future::pending::<()>(),
                    beat_at,
                    last_chunk_at + silence,
                )
                .await
                {
                    ReadStep::Chunk(()) => unreachable!("the read future never resolves"),
                    ReadStep::Beat => {
                        beats += 1;
                        beat_at = tokio::time::Instant::now() + beat;
                    }
                    ReadStep::Silence => break "silence",
                }
            }
        })
        .await;

        let took = started.elapsed();
        match outcome {
            Ok("silence") => {}
            Ok(other) => panic!("the wait ended with {other:?}, not silence"),
            Err(_) => panic!(
                "silence never won within {:?}: the beat moved the deadline \
                 (beats={beats}, took={took:?})",
                silence * 2
            ),
        }
        assert!(
            took >= silence,
            "silence must not be declared before one full period: {took:?}"
        );
        assert!(
            took < silence * 2,
            "silence must be decided by its own deadline, not by the test guard: {took:?}"
        );
        assert!(
            beats >= 1,
            "the beat must really have fired at least once, or the deadline was \
             never tested against a moving timer"
        );
        assert_eq!(
            last_chunk_at, started,
            "no chunk arrived, so nothing may have moved the silence deadline"
        );
    }

    /// CONTROL: the pre-fix select shape, reduced to its timing, so the defect
    /// is named and cannot come back disguised.
    ///
    /// It is what the loop used to do: a fresh `timeout(silence, read)` on
    /// every pass, with the beat arm merely starting the next pass. The same
    /// guard as the test above must NOT get silence out of it - that is the
    /// regression, and this test passing is proof the old shape was broken.
    #[tokio::test]
    async fn control_a_timeout_rebuilt_around_each_read_never_reaches_silence() {
        let silence = Duration::from_millis(300);
        let beat = Duration::from_millis(100);
        let outcome = tokio::time::timeout(silence * 2, async {
            let mut beat_at = tokio::time::Instant::now() + beat;
            loop {
                let chunk: Option<()> = tokio::select! {
                    // The read future never resolves, so only the timeout can
                    // win this arm; that is the shape being measured.
                    _ = tokio::time::timeout(silence, std::future::pending::<()>()) => Some(()),
                    _ = tokio::time::sleep_until(beat_at) => None,
                };
                if chunk.is_none() {
                    beat_at = tokio::time::Instant::now() + beat;
                }
            }
        })
        .await;
        assert!(
            outcome.is_err(),
            "the old shape must never report silence inside the guard"
        );
    }

    /// CONTROL: the beat is really wired into the read loop and asks the
    /// two-condition rule before re-reading.
    ///
    /// The timing is proven behaviourally above; this pins only the plumbing a
    /// live stream would be needed to reach. Each needle is CONCATENATED from
    /// pieces on purpose, so this test's own text cannot satisfy it.
    #[test]
    fn the_beat_is_wired_into_the_read_loop_and_asks_the_two_condition_rule() {
        let source = include_str!("stream.rs");
        let ask = ["if queue_beat_due(link.connected, ", "link.approvals)"].concat();
        assert!(
            source.contains(&ask),
            "the beat must ask the two-condition rule before re-reading"
        );
        let read = ["refresh_pending(app, ", "base).await;"].concat();
        assert!(
            source.contains(&read),
            "and the re-read must be the one queue read every surface follows"
        );
        let absolute = ["last_chunk_at + ", "SILENCE_TIMEOUT"].concat();
        assert!(
            source.contains(&absolute),
            "the silence deadline must be absolute, or the beat restarts it"
        );
    }

    /// A finished job's toast says the label and the state, and never the
    /// result, the params or an error (2026-11-16). The words are pure, so the
    /// rule holds without a window; the phone's own JVM suite holds the same
    /// rule on the other side (`BackgroundJobsTest.kt`).
    #[test]
    fn a_finished_job_toast_says_its_label_and_state_and_nothing_else() {
        assert_eq!(
            super::job_done_words("read the repo", "done", false),
            (
                "read the repo".to_string(),
                "Finished. Open Tasks to see what it found.".to_string()
            )
        );
        assert_eq!(
            super::job_done_words("read the repo", "failed", false),
            (
                "read the repo".to_string(),
                "Stopped. Open Tasks to see what went wrong.".to_string()
            )
        );
        // No label on the row (an older PC, or a bare job): still says what ended.
        assert_eq!(
            super::job_done_words("", "done", false).0,
            "A background job"
        );
        // App lock or the private lists hidden: the KIND of thing only, never
        // the owner's own label - a toast is read over a shoulder.
        assert_eq!(
            super::job_done_words("read the private repo", "done", true),
            (
                "Atlas".to_string(),
                "A background job finished.".to_string()
            )
        );
        assert_eq!(
            super::job_done_words("read the private repo", "failed", true).1,
            "A background job stopped."
        );
        for (title, body) in [
            super::job_done_words("x", "done", false),
            super::job_done_words("x", "failed", false),
            super::job_done_words("x", "done", true),
        ] {
            let all = format!("{title} {body}");
            assert!(!all.contains("result"), "{all}");
            assert!(!all.contains("http"), "{all}");
        }
    }

    /// A finished Live errand's toast says the backend's own fixed words
    /// (2026-12-19; `jarvis_live_errands.NOTICE`, written into the shared
    /// table both apps read) - never the question and never the answer.
    #[test]
    fn a_finished_errand_toast_says_the_pcs_fixed_words() {
        let table: serde_json::Value =
            serde_json::from_str(include_str!("../../tests/fixtures/live-errand-cases.json"))
                .unwrap();
        let notice = &table["notice"];
        assert_eq!(
            super::errand_done_words("done", false),
            (
                notice["title"].as_str().unwrap().to_string(),
                notice["done"].as_str().unwrap().to_string()
            )
        );
        assert_eq!(
            super::errand_done_words("failed", false).1,
            notice["failed"].as_str().unwrap()
        );
        assert_eq!(
            super::errand_done_words("done", true).1,
            notice["locked_done"].as_str().unwrap()
        );
        assert_eq!(
            super::errand_done_words("failed", true).1,
            notice["locked_failed"].as_str().unwrap()
        );
    }

    /// And the event really reaches it: a `job` frame in a terminal state
    /// spawns the toast, and a progress tick does not. A source pin, because
    /// the arm needs a running `AppHandle` to execute - the same shape the
    /// queue's own wiring test uses, and the reason `jarvis_jobs.py`'s
    /// docstring says "a test of a function is not a test of its wiring".
    /// Each needle is concatenated so this test's own text cannot satisfy it.
    #[test]
    fn a_finished_job_event_spawns_the_toast_and_a_progress_tick_does_not() {
        let source = include_str!("stream.rs");
        let arm = concat!(
            "if matches!(event.data[\"state\"].as_str(), ",
            "Some(\"done\" | \"failed\"))"
        );
        assert!(
            source.contains(arm),
            "the job event does not spawn the toast"
        );
        // 2026-12-12: a job asked from the phone is told on the phone only,
        // and an unmarked one is still told here.
        let phone_only = concat!(
            "&& event.data[\"surface\"].as_str() ",
            "!= Some(\"phone\") =>"
        );
        assert!(
            source.contains(phone_only),
            "a job asked from the phone would toast on the PC too"
        );
        let spawn = ["toast_job_done(app.clone(), ", "event.data.clone())"].concat();
        assert!(
            source.contains(&spawn),
            "the toast is not spawned with the event"
        );
    }
}
