//! "Move to your music" (2026-12-24, the owner: "Continue to build it but make
//! it a toggle that is defaulted to on"; `docs/CRITTERS.md`, "Moving to
//! music"): the beat of what this PC is playing, for the characters.
//!
//! WHAT IT HEARS. What this PC plays, through Windows' own "loopback" of the
//! default speakers - the reader the meeting recorder already has. NEVER a
//! microphone: this file opens no input device.
//!
//! WHAT IT KEEPS. Nothing. Each hundredth of a second becomes three loudness
//! numbers and then one (`beat.rs`), and the sound itself is gone. Nothing is
//! written down, sent to the backend or sent anywhere else, and no song's name
//! is asked for. What comes out is a speed and the time of a beat.
//!
//! WHEN IT RUNS. Only while a face that can dance is on show and its page keeps
//! asking ([`follow_music`], about every second). The page asks only while the
//! switch is on, the face is awake and nothing serious is happening
//! (`face-music.js`, `faces.html`). [`LEASE`] after the last ask it closes the
//! loopback and forgets everything. It is closed too while Windows' battery
//! saver is on. While the PC plays nothing, Windows delivers nothing and this
//! only sleeps.
//!
//! NOT TESTED: no real loopback was driven by this change. The finding is
//! (`beat.rs`), with made songs, the launch videos' scores and talk.

use std::sync::{Mutex, OnceLock};
use std::time::{Duration, Instant};

use serde_json::{json, Value};

use crate::beat::{Bands, Beat, Finder};
use crate::meeting::{open_pc_sound, Feed};

/// How long after the last ask it goes on listening.
const LEASE: Duration = Duration::from_secs(5);
const TICK: Duration = Duration::from_millis(40);
/// With no sound for this long, the speakers may have been swapped for
/// headphones: the loopback is opened again on today's default.
const REOPEN: Duration = Duration::from_secs(4);
/// After a loopback that would not open.
const RETRY: Duration = Duration::from_secs(20);

#[derive(Default)]
struct Now {
    asked: Option<Instant>,
    running: bool,
    /// The beat, and when it was worked out.
    beat: Option<(Beat, Instant)>,
}

fn now() -> &'static Mutex<Now> {
    static NOW: OnceLock<Mutex<Now>> = OnceLock::new();
    NOW.get_or_init(|| Mutex::new(Now::default()))
}

/// What a face is told: `{"bpm": 0}` while nothing steady plays, else the
/// speed, how long ago (in seconds) the last beat fell, and how lively it is.
pub(crate) fn told(beat: Option<(Beat, Duration)>) -> Value {
    match beat {
        Some((b, since)) => json!({
            "bpm": b.bpm,
            "ago": f64::from(b.ago) + since.as_secs_f64(),
            "energy": b.energy,
        }),
        None => json!({ "bpm": 0 }),
    }
}

/// May it go on listening?
pub(crate) fn leased(asked: Option<Instant>, at: Instant) -> bool {
    asked.is_some_and(|t| at.saturating_duration_since(t) < LEASE)
}

/// A face that can dance is on show: the beat now. Asking is what keeps the
/// listening open, so a window that closes ends it by itself.
#[tauri::command]
pub fn follow_music() -> Value {
    let mut n = now().lock().unwrap_or_else(|p| p.into_inner());
    n.asked = Some(Instant::now());
    if !n.running && cfg!(windows) {
        n.running = std::thread::Builder::new()
            .name("atlas-beat".into())
            .spawn(listen)
            .is_ok();
    }
    told(n.beat.map(|(b, at)| (b, at.elapsed())))
}

/// Runs until nobody asks any more.
fn listen() {
    let feed = Feed::default();
    let mut source = None;
    let mut bands = Bands::new(48_000);
    let mut finder = Finder::new(Bands::FPS);
    let mut heard = Instant::now();
    let mut try_at = Instant::now();
    let mut owed = 0.0f32;
    let mut last = Instant::now();
    loop {
        std::thread::sleep(TICK);
        let at = Instant::now();
        {
            let mut n = now().lock().unwrap_or_else(|p| p.into_inner());
            if !leased(n.asked, at) {
                *n = Now::default();
                return;
            }
        }
        let saver = battery_saver();
        if source.is_some() && (saver || at.duration_since(heard) > REOPEN) {
            source = None;
            try_at = at;
        }
        if saver {
            finder.clear();
            put(&finder, at);
            continue;
        }
        if source.is_none() {
            if at < try_at {
                continue;
            }
            match open_pc_sound(&feed) {
                Ok(s) => {
                    feed.take();
                    bands = Bands::new(s.rate);
                    source = Some(s);
                    heard = at;
                }
                Err(why) => {
                    crate::logfile::log(&format!("[music] the PC's sound: {why}"));
                    try_at = at + RETRY;
                    finder.clear();
                    put(&finder, at);
                    continue;
                }
            }
        }
        let sound = feed.take();
        let mut news = false;
        if sound.is_empty() {
            // Nothing is playing: silence, counted by the clock.
            owed += at.duration_since(last).as_secs_f32() * Bands::FPS;
            if at.duration_since(heard) > Duration::from_millis(120) {
                while owed >= 1.0 {
                    owed -= 1.0;
                    news |= finder.push([0.0; 3]);
                }
            }
        } else {
            heard = at;
            owed = 0.0;
            bands.push(&sound, |hop| news |= finder.push(hop));
        }
        last = at;
        if news {
            put(&finder, at);
        }
    }
}

fn put(finder: &Finder, at: Instant) {
    now().lock().unwrap_or_else(|p| p.into_inner()).beat = finder.beat().map(|b| (b, at));
}

/// Windows' battery saver: the characters rest with the rest of the PC.
#[cfg(windows)]
fn battery_saver() -> bool {
    use windows_sys::Win32::System::Power::{GetSystemPowerStatus, SYSTEM_POWER_STATUS};
    let mut s: SYSTEM_POWER_STATUS = unsafe { std::mem::zeroed() };
    // SAFETY: `s` is a valid, writable SYSTEM_POWER_STATUS for the call.
    unsafe { GetSystemPowerStatus(&mut s) != 0 && s.SystemStatusFlag == 1 }
}

#[cfg(not(windows))]
fn battery_saver() -> bool {
    false
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_face_is_told_a_speed_and_a_time_and_nothing_else() {
        let b = Beat {
            bpm: 120.0,
            ago: 0.25,
            energy: 0.5,
            sure: 0.8,
        };
        let v = told(Some((b, Duration::from_millis(100))));
        let mut keys: Vec<_> = v.as_object().unwrap().keys().cloned().collect();
        keys.sort();
        assert_eq!(keys, ["ago", "bpm", "energy"]);
        assert!((v["ago"].as_f64().unwrap() - 0.35).abs() < 1e-6);
        assert_eq!(told(None), json!({ "bpm": 0 }));
    }

    #[test]
    fn it_stops_by_itself_when_nobody_asks() {
        let t = Instant::now();
        assert!(leased(Some(t), t + Duration::from_secs(4)));
        assert!(!leased(Some(t), t + LEASE));
        assert!(!leased(None, t));
    }

    #[test]
    fn it_never_opens_a_microphone_or_keeps_a_sound() {
        let me = include_str!("music.rs");
        let code = me.split("mod tests").next().unwrap();
        for no in ["input_device", "File::", "fs::", "look::post", "reqwest"] {
            assert!(!code.contains(no), "{no}");
        }
    }
}
