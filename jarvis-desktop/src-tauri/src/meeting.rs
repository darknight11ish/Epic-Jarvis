//! Meetings recorded by Atlas on this PC (2026-12-20, the owner's pick:
//! "record meetings on the PC first"; backend/jarvis_call_notes.py,
//! docs/JARVIS-API.md "Call recording").
//!
//! WHAT IT RECORDS. What this PC plays - the other people on a Zoom, Teams or
//! Meet call, through Windows' own "loopback" of the default speakers - mixed
//! with the default microphone, turned into 16 kHz mono 16-bit PCM and sent in
//! 16-second pieces to the call recorder's OWN three routes with
//! `device: "pc"`. So the feature switch (`[call_recording] enabled`), the ONE
//! `record_call` approval card, the transcription on this PC, the speaker
//! labels and the new Obsidian note are exactly the phone call recorder's.
//!
//! WHAT STARTS IT. Only the owner: "record this meeting" said or typed to Atlas
//! on this PC (the PC publishes one `meeting_record` event, [`on_event`]), and
//! the same for stopping. The PC refuses a meeting start from any other device.
//! Nothing is recorded until the card is approved: the microphone and the
//! loopback are opened only once the PC's own receipt says `recording`.
//!
//! WHILE IT RUNS. The bar shows a red "Transcribing" sign with a Stop button for
//! as long as anything is captured (the `meeting-recording` event, below), and
//! that sign is what the `consent_notice: "on"` sent with `finish` vouches for.
//!
//! WHAT LEAVES THIS APP. Audio, to this PC's own backend on the loopback
//! address, and nothing else. Never a word to anywhere: the words are made on
//! this PC by the backend.
//!
//! THE CLOCK. Windows' loopback delivers nothing while the PC plays nothing, so
//! a source that falls behind the clock is filled with silence
//! ([`fill_to_clock`]); without that, quiet stretches were cut out of the file
//! and the note's times were wrong (field test of 2026-12-23).
//!
//! IT STOPS ON ITS OWN (the owner's ask, 2026-12-23): after [`QUIET_WARN_SECS`]
//! of near silence a Windows notification says the conversation may be done,
//! and after the same again the recording stops. Any sound starts the count
//! again. It judges loudness only, not words.
//!
//! NOT TESTED: no real meeting, no real loopback and no real microphone were
//! driven by this change; the pure parts below (the downmix, the resampler,
//! the mixer, the PCM bytes, the freshness rule and the start body) are.

use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, Mutex, OnceLock};
use std::time::{Duration, Instant};

use serde_json::{json, Value};
use tauri::AppHandle;

use crate::look;

pub(crate) const START_PATH: &str = "/api/call/recording/start";
pub(crate) const CHUNK_PATH: &str = "/api/call/recording/chunk";
pub(crate) const FINISH_PATH: &str = "/api/call/recording/finish";
pub(crate) const LIST_PATH: &str = "/api/call/recording";
/// The one shape the PC takes: 16 kHz, mono, 16-bit little-endian.
pub(crate) const RATE: u32 = 16_000;
/// 16 seconds a piece: 512,000 bytes, inside the PC's own 512 KiB cap.
pub(crate) const CHUNK_SAMPLES: usize = 16 * RATE as usize;
const _: () = assert!(CHUNK_SAMPLES * 2 <= 512 * 1024);
/// The event the bar draws its red sign from.
pub(crate) const EVENT: &str = "meeting-recording";
/// The verbs `meeting_record` takes.
pub(crate) const ACTIONS: &[&str] = &["start", "stop", "status"];
/// An event older than this is a replay (a reconnect) and starts nothing.
pub(crate) const FRESH_SECS: f64 = 30.0;
/// How long the recorder waits for the owner to answer the card.
const WAIT_FOR_CARD: Duration = Duration::from_secs(180);
const WRITE_TIMEOUT: Duration = Duration::from_secs(20);
const TICK: Duration = Duration::from_millis(250);
/// When one source falls this far behind the other (2 s), the gap is filled
/// with silence so the two stay in step.
const MAX_SKEW_SAMPLES: usize = 2 * RATE as usize;
/// How far a source may trail the clock before the gap is filled: audio
/// arrives in small bursts, and padding those would add silence inside speech.
const CLOCK_SLACK_SAMPLES: usize = RATE as usize;
/// The most silence one tick adds, so a PC woken from sleep does not build
/// hours of it at once.
const MAX_FILL_SAMPLES: usize = 60 * RATE as usize;
/// Near silence this long raises the "may be done" notice ...
pub(crate) const QUIET_WARN_SECS: usize = 3 * 60;
/// ... and this long stops the recording.
pub(crate) const QUIET_STOP_SECS: usize = 6 * 60;
/// A second is near silence when its loudness (RMS, 0 to 1) is under this:
/// about -40 dBFS.
const QUIET_RMS: f32 = 0.01;
const QUIET_TITLE: &str = "The conversation may be done";
const QUIET_BODY: &str = "It has been almost silent for 3 minutes. Atlas stops recording in 3 \
     more unless someone speaks.";
const QUIET_STOPPED: &str = "Recording stopped on its own after 6 minutes of near silence.";
const STARTED_TITLE: &str = "Atlas is recording this meeting";
const STARTED_BODY: &str = "Tell the others. To stop, say \"stop recording the meeting\" or \
     press Stop in the Atlas bar.";
const NO_MIC: &str = "No microphone was found on this PC, so only what the PC plays is recorded.";

const STALE_HELD: &str = "The connection to Atlas is catching up, so recording a meeting \
     is held until it does - try again in a moment.";
const ALREADY: &str = "A meeting is already being recorded - say \"stop recording the \
     meeting\" or press Stop beside the red Transcribing sign.";
const NOT_WINDOWS: &str = "Recording a meeting needs Windows: only Windows lets Atlas hear \
     what the PC plays.";

// --------------------------------------------------------------------------
//   The pure parts
// --------------------------------------------------------------------------

/// The body of the start request: the PC's one shape, from this PC.
pub(crate) fn start_body(started_at: &str, microphone: bool) -> Value {
    json!({
        "started_at": started_at,
        "sample_rate": RATE,
        "channels": 1,
        "format": "s16le",
        "device": "pc",
        "microphone": microphone,
    })
}

/// `secs` since 1970 as an ISO 8601 time in UTC ("2026-12-20T22:05:00+00:00").
/// The PC turns it into its own local time when it names the note.
pub(crate) fn utc_iso(secs: u64) -> String {
    let days = (secs / 86_400) as i64;
    let rem = secs % 86_400;
    // Howard Hinnant's days-to-civil, for the proleptic Gregorian calendar.
    let z = days + 719_468;
    let era = z.div_euclid(146_097);
    let doe = z.rem_euclid(146_097);
    let yoe = (doe - doe / 1_460 + doe / 36_524 - doe / 146_096) / 365;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let day = doy - (153 * mp + 2) / 5 + 1;
    let month = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = yoe + era * 400 + i64::from(month <= 2);
    format!(
        "{year:04}-{month:02}-{day:02}T{:02}:{:02}:{:02}+00:00",
        rem / 3_600,
        (rem / 60) % 60,
        rem % 60
    )
}

/// Is an event at `at` (seconds) still news at `now`? A replayed one is not.
pub(crate) fn fresh(at: f64, now: f64) -> bool {
    at.is_finite() && now - at <= FRESH_SECS && at - now <= FRESH_SECS
}

/// Interleaved frames to one channel: the plain average of the channels.
pub(crate) fn downmix(data: &[f32], channels: usize) -> Vec<f32> {
    if channels <= 1 {
        return data.to_vec();
    }
    data.chunks(channels)
        .map(|frame| frame.iter().sum::<f32>() / frame.len() as f32)
        .collect()
}

/// A linear resampler from the device's rate to [`RATE`], carried across the
/// pieces it is fed so no sample is lost at a boundary.
pub(crate) struct Resampler {
    step: f64,
    pos: f64,
    carry: Vec<f32>,
}

impl Resampler {
    pub(crate) fn new(from: u32) -> Self {
        Self {
            step: f64::from(from.max(1)) / f64::from(RATE),
            pos: 0.0,
            carry: Vec::new(),
        }
    }

    pub(crate) fn push(&mut self, input: &[f32], out: &mut Vec<f32>) {
        self.carry.extend_from_slice(input);
        while self.pos + 1.0 < self.carry.len() as f64 {
            let i = self.pos.floor() as usize;
            let frac = (self.pos - i as f64) as f32;
            out.push(self.carry[i] * (1.0 - frac) + self.carry[i + 1] * frac);
            self.pos += self.step;
        }
        let used = (self.pos.floor() as usize).min(self.carry.len());
        self.carry.drain(..used);
        self.pos -= used as f64;
    }
}

/// The two sources, summed and kept inside the 16-bit range.
pub(crate) fn mix(pc: &[f32], mic: &[f32]) -> Vec<f32> {
    let n = pc.len().max(mic.len());
    (0..n)
        .map(|i| {
            let a = pc.get(i).copied().unwrap_or(0.0);
            let b = mic.get(i).copied().unwrap_or(0.0);
            (a + b).clamp(-1.0, 1.0)
        })
        .collect()
}

/// Takes the samples both sources have ready, in step. A source that is not
/// running counts as silence; one that falls [`MAX_SKEW_SAMPLES`] behind is
/// padded with silence, so a stalled device never stops the other one.
pub(crate) fn take_aligned(
    pc: &mut Vec<f32>,
    mic: &mut Vec<f32>,
    pc_on: bool,
    mic_on: bool,
) -> Vec<f32> {
    let n = match (pc_on, mic_on) {
        (true, true) => {
            let (short, long) = (pc.len().min(mic.len()), pc.len().max(mic.len()));
            if long - short > MAX_SKEW_SAMPLES {
                long
            } else {
                short
            }
        }
        (true, false) => pc.len(),
        (false, true) => mic.len(),
        (false, false) => 0,
    };
    let a: Vec<f32> = pc.drain(..n.min(pc.len())).collect();
    let b: Vec<f32> = mic.drain(..n.min(mic.len())).collect();
    mix(&a, &b)
}

/// Fills `pending` with silence when this source has fallen behind the clock.
/// `taken` is what has already gone into the recording, `clock` what there
/// should be by now.
pub(crate) fn fill_to_clock(pending: &mut Vec<f32>, taken: usize, clock: usize) {
    let have = taken + pending.len();
    let want = clock.saturating_sub(CLOCK_SLACK_SAMPLES);
    if want > have {
        pending.resize(pending.len() + (want - have).min(MAX_FILL_SAMPLES), 0.0);
    }
}

/// What the run of near silence asks for.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum Hush {
    Carry,
    Warn,
    Stop,
}

/// Counts how long the recording has been near silent, second by second.
#[derive(Default)]
pub(crate) struct Quiet {
    sum: f32,
    n: usize,
    secs: usize,
}

impl Quiet {
    pub(crate) fn push(&mut self, samples: &[f32]) -> Hush {
        let mut out = Hush::Carry;
        for s in samples {
            self.sum += s * s;
            self.n += 1;
            if self.n < RATE as usize {
                continue;
            }
            if (self.sum / self.n as f32).sqrt() < QUIET_RMS {
                self.secs += 1;
                if self.secs == QUIET_STOP_SECS {
                    out = Hush::Stop;
                } else if self.secs == QUIET_WARN_SECS && out == Hush::Carry {
                    out = Hush::Warn;
                }
            } else {
                self.secs = 0;
                out = Hush::Carry;
            }
            self.sum = 0.0;
            self.n = 0;
        }
        out
    }
}

/// 16-bit little-endian PCM bytes.
pub(crate) fn to_s16le(samples: &[f32]) -> Vec<u8> {
    let mut out = Vec::with_capacity(samples.len() * 2);
    for s in samples {
        let v = (s.clamp(-1.0, 1.0) * 32767.0).round() as i16;
        out.extend_from_slice(&v.to_le_bytes());
    }
    out
}

/// The receipt's state for `session` in the PC's list answer, if it is there.
pub(crate) fn state_in_list(list: &Value, session: &str) -> Option<String> {
    let one = list.get("recording").filter(|r| r["session"] == session);
    let row = one.or_else(|| {
        list.get("recordings")
            .and_then(|v| v.as_array())
            .and_then(|rows| rows.iter().find(|r| r["session"] == session))
    })?;
    row.get("status")
        .or_else(|| row.get("state"))
        .and_then(|v| v.as_str())
        .map(str::to_string)
}

// --------------------------------------------------------------------------
//   The one recorder
// --------------------------------------------------------------------------

struct Run {
    stop: AtomicBool,
    started: Instant,
    seconds: AtomicU64,
    state: Mutex<String>,
}

fn current() -> &'static Mutex<Option<Arc<Run>>> {
    static RUN: OnceLock<Mutex<Option<Arc<Run>>>> = OnceLock::new();
    RUN.get_or_init(|| Mutex::new(None))
}

fn announce(app: &AppHandle, state: &str, message: &str) {
    crate::emit_quickbar(app, EVENT, json!({ "state": state, "message": message }));
}

fn status() -> Value {
    let guard = current().lock().unwrap_or_else(|p| p.into_inner());
    match guard.as_ref() {
        Some(run) => json!({
            "running": true,
            "state": run.state.lock().unwrap_or_else(|p| p.into_inner()).clone(),
            "seconds": run.seconds.load(Ordering::Relaxed),
            "for_seconds": run.started.elapsed().as_secs(),
        }),
        None => json!({ "running": false }),
    }
}

/// Starts the recorder, or says why not. The card is raised by the PC.
fn start(app: &AppHandle) -> Result<Value, String> {
    if !cfg!(windows) {
        return Err(NOT_WINDOWS.to_string());
    }
    if look::stale(app) {
        return Err(STALE_HELD.to_string());
    }
    let mut guard = current().lock().unwrap_or_else(|p| p.into_inner());
    if guard.is_some() {
        return Err(ALREADY.to_string());
    }
    let run = Arc::new(Run {
        stop: AtomicBool::new(false),
        started: Instant::now(),
        seconds: AtomicU64::new(0),
        state: Mutex::new("waiting".to_string()),
    });
    *guard = Some(run.clone());
    drop(guard);
    let app = app.clone();
    std::thread::Builder::new()
        .name("atlas-meeting".into())
        .spawn(move || {
            record(&app, &run);
            *current().lock().unwrap_or_else(|p| p.into_inner()) = None;
        })
        .map_err(|e| format!("The meeting recorder could not start ({e})."))?;
    Ok(json!({ "ok": true, "state": "waiting" }))
}

/// Stopping is never held: it only narrows what is happening.
fn stop() -> Value {
    let guard = current().lock().unwrap_or_else(|p| p.into_inner());
    match guard.as_ref() {
        Some(run) => {
            run.stop.store(true, Ordering::SeqCst);
            json!({ "ok": true, "state": "stopping" })
        }
        None => json!({ "ok": true, "state": "idle" }),
    }
}

/// "record this meeting" / "stop recording the meeting", from the PC's event.
pub fn on_event(app: &AppHandle, data: &Value) {
    let now = std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or(0.0);
    let at = data["at"].as_f64().unwrap_or(f64::NAN);
    if !fresh(at, now) {
        return;
    }
    match data["action"].as_str() {
        Some("start") => {
            if let Err(why) = start(app) {
                announce(app, "refused", &why);
            }
        }
        Some("stop") => {
            stop();
        }
        _ => {}
    }
}

/// The bar's Stop button, and Settings' read of whether one is running.
#[tauri::command]
pub async fn meeting_record(app: AppHandle, action: String) -> Result<Value, String> {
    if !ACTIONS.contains(&action.as_str()) {
        return Err(format!("The meeting recorder cannot {action:?}"));
    }
    match action.as_str() {
        "start" => start(&app),
        "stop" => Ok(stop()),
        _ => Ok(status()),
    }
}

fn post(app: &AppHandle, path: &str, body: Value) -> Result<Value, String> {
    tauri::async_runtime::block_on(look::post(app, path, body, WRITE_TIMEOUT))
}

fn set_state(run: &Run, state: &str) {
    *run.state.lock().unwrap_or_else(|p| p.into_inner()) = state.to_string();
}

/// Waits for the owner's answer on the card. `Ok(())` once recording.
fn wait_for_card(app: &AppHandle, run: &Run, session: &str) -> Result<(), String> {
    let until = Instant::now() + WAIT_FOR_CARD;
    while Instant::now() < until {
        if run.stop.load(Ordering::SeqCst) {
            return Err("Stopped before the card was answered, so nothing was recorded.".into());
        }
        std::thread::sleep(Duration::from_secs(1));
        let path = format!("{LIST_PATH}?session={session}");
        if let Ok(list) = tauri::async_runtime::block_on(look::get(app, &path)) {
            match state_in_list(&list, session).as_deref() {
                Some("recording") => return Ok(()),
                Some("refused") => {
                    return Err("The card was not approved, so nothing is being recorded.".into())
                }
                _ => {}
            }
        }
    }
    Err("Nobody answered the approval card in time, so nothing is being recorded.".into())
}

fn record(app: &AppHandle, run: &Run) {
    let has_mic = has_microphone();
    announce(
        app,
        "waiting",
        &if has_mic {
            "Waiting for the approval card on this PC.".to_string()
        } else {
            format!("Waiting for the approval card on this PC. {NO_MIC}")
        },
    );
    if !has_mic {
        crate::commands::notify(app, "No microphone found", NO_MIC);
    }
    let started_at = utc_iso(
        std::time::SystemTime::now()
            .duration_since(std::time::UNIX_EPOCH)
            .map(|d| d.as_secs())
            .unwrap_or(0),
    );
    let begun = match post(app, START_PATH, start_body(&started_at, has_mic)) {
        Ok(out) => out,
        Err(why) => {
            announce(app, "refused", &why);
            return;
        }
    };
    let Some(session) = begun["session"].as_str().map(str::to_string) else {
        announce(app, "refused", "The PC did not start a recording.");
        return;
    };
    if begun["state"].as_str() != Some("recording") {
        if let Err(why) = wait_for_card(app, run, &session) {
            announce(app, "refused", &why);
            return;
        }
    }
    set_state(run, "recording");
    announce(
        app,
        "recording",
        "Transcribing this meeting on this PC. Tell the others it is being recorded.",
    );
    let (message, mic_used) = capture_and_send(app, run, &session);
    set_state(run, "finishing");
    announce(
        app,
        "finishing",
        "Turning the meeting into words on this PC.",
    );
    let seconds = run.seconds.load(Ordering::Relaxed);
    let done = post(
        app,
        FINISH_PATH,
        json!({
            "session": session,
            "consent_notice": "on",
            "duration_sec": seconds,
            "microphone": mic_used,
        }),
    );
    match done {
        Ok(out) => {
            let receipt = out["receipt"]
                .as_str()
                .unwrap_or("The note is being written.");
            let words = match message {
                Some(m) => format!("{m} {receipt}"),
                None => receipt.to_string(),
            };
            announce(app, "done", &words);
        }
        Err(why) => announce(app, "failed", &why),
    }
}

/// Sends whatever is left in `pending` at or above `min` samples, a piece at
/// a time. `Err` with the PC's words when a piece could not be kept.
fn send_ready(
    app: &AppHandle,
    session: &str,
    seq: &mut u64,
    pending: &mut Vec<f32>,
    min: usize,
) -> Result<(), String> {
    while !pending.is_empty() && pending.len() >= min {
        let take = pending.len().min(CHUNK_SAMPLES);
        let piece: Vec<f32> = pending.drain(..take).collect();
        let data = base64_encode(&to_s16le(&piece));
        *seq += 1;
        let body = json!({ "session": session, "seq": *seq, "data_b64": data });
        let mut last = String::new();
        let mut sent = false;
        for _ in 0..3 {
            match post(app, CHUNK_PATH, body.clone()) {
                Ok(_) => {
                    sent = true;
                    break;
                }
                Err(why) => {
                    last = why;
                    std::thread::sleep(Duration::from_secs(2));
                }
            }
        }
        if !sent {
            return Err(last);
        }
    }
    Ok(())
}

fn base64_encode(bytes: &[u8]) -> String {
    use base64::Engine as _;
    base64::engine::general_purpose::STANDARD.encode(bytes)
}

/// One source's samples as they arrive, at the device's own rate, one channel.
#[derive(Clone, Default)]
pub(crate) struct Feed(Arc<Mutex<Vec<f32>>>);

impl Feed {
    fn push(&self, data: &[f32], channels: usize) {
        let mono = downmix(data, channels);
        self.0
            .lock()
            .unwrap_or_else(|p| p.into_inner())
            .extend_from_slice(&mono);
    }

    pub(crate) fn take(&self) -> Vec<f32> {
        std::mem::take(&mut *self.0.lock().unwrap_or_else(|p| p.into_inner()))
    }
}

/// Records until Stop, or until it has been near silent too long. Returns what
/// to tell the owner, if anything, and whether the microphone was recorded.
fn capture_and_send(app: &AppHandle, run: &Run, session: &str) -> (Option<String>, bool) {
    let pc_feed = Feed::default();
    let mic_feed = Feed::default();
    let (pc, mic) = open_sources(&pc_feed, &mic_feed);
    let note = match (&pc, &mic) {
        (Ok(_), Ok(_)) => None,
        (Ok(_), Err(why)) => Some(format!("Only what the PC played was recorded ({why}).")),
        (Err(why), Ok(_)) => Some(format!("Only the microphone was recorded ({why}).")),
        (Err(a), Err(b)) => {
            announce(
                app,
                "failed",
                &format!("Nothing could be recorded: {a}; {b}."),
            );
            return (Some("Nothing could be recorded.".to_string()), false);
        }
    };
    let (pc_on, mic_on) = (pc.is_ok(), mic.is_ok());
    let mut pc_rate = Resampler::new(pc.as_ref().map(|s| s.rate).unwrap_or(RATE));
    let mut mic_rate = Resampler::new(mic.as_ref().map(|s| s.rate).unwrap_or(RATE));
    let (mut pc_16k, mut mic_16k, mut pending) = (Vec::new(), Vec::new(), Vec::new());
    let mut seq = 0u64;
    let mut total = 0usize;
    let mut failed = None;
    let mut quiet = Quiet::default();
    let mut went_quiet = false;
    let began = Instant::now();
    crate::commands::notify(app, STARTED_TITLE, STARTED_BODY);
    loop {
        let stopping = run.stop.load(Ordering::SeqCst);
        std::thread::sleep(TICK);
        pc_rate.push(&pc_feed.take(), &mut pc_16k);
        mic_rate.push(&mic_feed.take(), &mut mic_16k);
        let clock = (began.elapsed().as_secs_f64() * f64::from(RATE)) as usize;
        if pc_on {
            fill_to_clock(&mut pc_16k, total, clock);
        }
        if mic_on {
            fill_to_clock(&mut mic_16k, total, clock);
        }
        let mixed = take_aligned(&mut pc_16k, &mut mic_16k, pc_on, mic_on);
        total += mixed.len();
        match quiet.push(&mixed) {
            Hush::Warn => crate::commands::notify(app, QUIET_TITLE, QUIET_BODY),
            Hush::Stop if !stopping => {
                went_quiet = true;
                run.stop.store(true, Ordering::SeqCst);
                crate::commands::notify(app, "Recording stopped", QUIET_STOPPED);
            }
            _ => {}
        }
        pending.extend(mixed);
        run.seconds
            .store((total / RATE as usize) as u64, Ordering::Relaxed);
        let min = if stopping { 1 } else { CHUNK_SAMPLES };
        if let Err(why) = send_ready(app, session, &mut seq, &mut pending, min) {
            failed = Some(format!("The recording stopped: {why}"));
            break;
        }
        if stopping {
            break;
        }
    }
    drop(pc);
    drop(mic);
    let message = match (failed, note) {
        (Some(f), _) => Some(f),
        (None, n) if went_quiet => Some(match n {
            Some(n) => format!("{QUIET_STOPPED} {n}"),
            None => QUIET_STOPPED.to_string(),
        }),
        (None, n) => n,
    };
    (message, mic_on)
}

/// An open source: the stream (kept alive by being held) and its rate.
pub(crate) struct Source {
    #[cfg(windows)]
    _stream: cpal::Stream,
    pub(crate) rate: u32,
}

/// What this PC plays, and nothing else: the default speakers' loopback. The
/// beat finder (music.rs) opens this one alone, never the microphone.
#[cfg(windows)]
pub(crate) fn open_pc_sound(pc: &Feed) -> Result<Source, String> {
    use cpal::traits::{DeviceTrait, HostTrait};
    let device = cpal::default_host()
        .default_output_device()
        .ok_or_else(|| "no speakers were found".to_string())?;
    let config = device
        .default_output_config()
        .map_err(|e| format!("could not read the speakers' format: {e}"))?;
    // WASAPI hears what a device PLAYS when an input stream is built on an
    // output device: this is Windows' own loopback.
    open_on(&device, config, pc.clone(), "the PC's sound")
}

#[cfg(not(windows))]
pub(crate) fn open_pc_sound(_pc: &Feed) -> Result<Source, String> {
    Err(NOT_WINDOWS.to_string())
}

#[cfg(windows)]
fn open_sources(pc: &Feed, mic: &Feed) -> (Result<Source, String>, Result<Source, String>) {
    use cpal::traits::{DeviceTrait, HostTrait};
    let host = cpal::default_host();
    let loopback = open_pc_sound(pc);
    let microphone = host
        .default_input_device()
        .ok_or_else(|| "no microphone was found".to_string())
        .and_then(|device| {
            let config = device
                .default_input_config()
                .map_err(|e| format!("could not read the microphone's format: {e}"))?;
            open_on(&device, config, mic.clone(), "the microphone")
        });
    (loopback, microphone)
}

#[cfg(windows)]
fn open_on(
    device: &cpal::Device,
    config: cpal::SupportedStreamConfig,
    feed: Feed,
    what: &str,
) -> Result<Source, String> {
    use cpal::traits::{DeviceTrait, StreamTrait};
    let channels = usize::from(config.channels());
    let rate = config.sample_rate().0;
    let stream_config: cpal::StreamConfig = config.config();
    let err_fn = |err: cpal::StreamError| {
        crate::logfile::log(&format!("[meeting] stream error: {err}"));
    };
    let stream = match config.sample_format() {
        cpal::SampleFormat::F32 => device.build_input_stream(
            &stream_config,
            move |data: &[f32], _: &cpal::InputCallbackInfo| feed.push(data, channels),
            err_fn,
            None,
        ),
        cpal::SampleFormat::I16 => device.build_input_stream(
            &stream_config,
            move |data: &[i16], _: &cpal::InputCallbackInfo| {
                let f: Vec<f32> = data.iter().map(|s| f32::from(*s) / 32768.0).collect();
                feed.push(&f, channels)
            },
            err_fn,
            None,
        ),
        other => {
            return Err(format!(
                "{what} uses a sample format ({other:?}) this app does not read"
            ))
        }
    }
    .map_err(|e| format!("{what} could not be opened: {e}"))?;
    stream
        .play()
        .map_err(|e| format!("{what} could not be started: {e}"))?;
    Ok(Source {
        _stream: stream,
        rate,
    })
}

#[cfg(windows)]
fn has_microphone() -> bool {
    use cpal::traits::HostTrait;
    cpal::default_host().default_input_device().is_some()
}

#[cfg(not(windows))]
fn has_microphone() -> bool {
    false
}

#[cfg(not(windows))]
fn open_sources(_pc: &Feed, _mic: &Feed) -> (Result<Source, String>, Result<Source, String>) {
    (Err(NOT_WINDOWS.to_string()), Err(NOT_WINDOWS.to_string()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_start_body_is_the_pcs_one_shape_from_this_pc() {
        let body = start_body("2026-12-20T14:05:00-08:00", false);
        assert_eq!(body["device"], "pc");
        assert_eq!(body["sample_rate"], 16_000);
        assert_eq!(body["channels"], 1);
        assert_eq!(body["format"], "s16le");
        assert_eq!(body["microphone"], false);
        assert_eq!(body.as_object().unwrap().len(), 6);
    }

    #[test]
    fn the_start_time_is_plain_utc() {
        assert_eq!(utc_iso(0), "1970-01-01T00:00:00+00:00");
        assert_eq!(utc_iso(1_798_000_000), "2026-12-23T04:26:40+00:00");
        assert_eq!(utc_iso(951_782_400), "2000-02-29T00:00:00+00:00");
    }

    #[test]
    fn a_replayed_event_starts_nothing() {
        assert!(fresh(1000.0, 1010.0));
        assert!(!fresh(1000.0, 1000.0 + FRESH_SECS + 1.0));
        assert!(!fresh(f64::NAN, 1000.0));
        assert!(
            !fresh(5000.0, 1000.0),
            "an event from the future is not news either"
        );
    }

    #[test]
    fn stereo_is_averaged_to_one_channel() {
        assert_eq!(downmix(&[1.0, 0.0, -1.0, -1.0], 2), vec![0.5, -1.0]);
        assert_eq!(downmix(&[0.25, 0.5], 1), vec![0.25, 0.5]);
    }

    #[test]
    fn the_resampler_keeps_the_rate_across_pieces() {
        let mut r = Resampler::new(48_000);
        let mut out = Vec::new();
        let second: Vec<f32> = (0..48_000).map(|i| (i % 100) as f32 / 100.0).collect();
        for piece in second.chunks(4_801) {
            r.push(piece, &mut out);
        }
        // One second at 48 kHz is one second at 16 kHz, give or take the one
        // sample the resampler holds back for the next piece.
        assert!((15_998..=16_000).contains(&out.len()), "{}", out.len());
        let mut same = Resampler::new(16_000);
        let mut copy = Vec::new();
        same.push(&[0.1, 0.2, 0.3], &mut copy);
        assert_eq!(copy, vec![0.1, 0.2]);
    }

    #[test]
    fn the_mix_sums_and_stays_in_range() {
        assert_eq!(mix(&[0.5, 0.9], &[0.25, 0.9, 0.1]), vec![0.75, 1.0, 0.1]);
    }

    #[test]
    fn a_missing_or_stalled_source_never_stops_the_other() {
        let (mut pc, mut mic) = (vec![0.1; 10], vec![0.2; 4]);
        assert_eq!(take_aligned(&mut pc, &mut mic, true, true).len(), 4);
        assert_eq!((pc.len(), mic.len()), (6, 0));
        let (mut pc, mut mic) = (vec![0.1; 10], Vec::new());
        assert_eq!(take_aligned(&mut pc, &mut mic, true, false).len(), 10);
        let (mut pc, mut mic) = (vec![0.1; MAX_SKEW_SAMPLES + 5], Vec::new());
        assert_eq!(
            take_aligned(&mut pc, &mut mic, true, true).len(),
            MAX_SKEW_SAMPLES + 5,
            "a microphone that stalls is padded with silence"
        );
    }

    #[test]
    fn a_silent_loopback_still_takes_up_its_time() {
        let second = RATE as usize;
        // 80 seconds on the clock, 25 delivered: the rest is silence.
        let mut pc = Vec::new();
        fill_to_clock(&mut pc, 25 * second, 80 * second);
        assert_eq!(25 * second + pc.len(), 80 * second - CLOCK_SLACK_SAMPLES);
        // Ordinary lateness adds nothing.
        let mut pc = vec![0.5; second / 2];
        fill_to_clock(&mut pc, 10 * second, 11 * second);
        assert_eq!(pc.len(), second / 2);
        // A PC woken from sleep fills a minute at a time.
        let mut pc = Vec::new();
        fill_to_clock(&mut pc, 0, 3600 * second);
        assert_eq!(pc.len(), MAX_FILL_SAMPLES);
    }

    #[test]
    fn near_silence_warns_at_three_minutes_and_stops_at_six() {
        let silent = vec![0.001_f32; RATE as usize];
        let talk = vec![0.2_f32; RATE as usize];
        let mut q = Quiet::default();
        let run =
            |q: &mut Quiet, secs: usize| (0..secs).map(|_| q.push(&silent)).collect::<Vec<_>>();
        let first = run(&mut q, QUIET_WARN_SECS);
        assert_eq!(first.iter().filter(|h| **h != Hush::Carry).count(), 1);
        assert_eq!(first.last(), Some(&Hush::Warn));
        let rest = run(&mut q, QUIET_STOP_SECS - QUIET_WARN_SECS);
        assert_eq!(rest.last(), Some(&Hush::Stop));
        // Anyone speaking starts the count again.
        let mut q = Quiet::default();
        run(&mut q, QUIET_STOP_SECS - 1);
        assert_eq!(q.push(&talk), Hush::Carry);
        assert!(run(&mut q, QUIET_WARN_SECS - 1)
            .iter()
            .all(|h| *h == Hush::Carry));
        assert_eq!(q.push(&silent), Hush::Warn);
    }

    #[test]
    fn pcm_bytes_are_16_bit_little_endian() {
        assert_eq!(
            to_s16le(&[0.0, 1.0, -1.0]),
            vec![0, 0, 0xff, 0x7f, 0x01, 0x80]
        );
    }

    #[test]
    fn the_receipt_state_is_read_from_the_pcs_list() {
        let one = json!({ "recording": { "session": "call_a", "status": "recording" } });
        assert_eq!(state_in_list(&one, "call_a").as_deref(), Some("recording"));
        let many = json!({ "recordings": [ { "session": "call_b", "status": "refused" } ] });
        assert_eq!(state_in_list(&many, "call_b").as_deref(), Some("refused"));
        assert_eq!(state_in_list(&many, "call_c"), None);
    }

    #[test]
    fn the_verbs_are_only_start_stop_and_status() {
        assert_eq!(ACTIONS, &["start", "stop", "status"]);
    }
}
