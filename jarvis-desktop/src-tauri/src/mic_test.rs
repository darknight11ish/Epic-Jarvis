//! Settings -> Voice, "Test my microphone" (2026-12-30): about five seconds of
//! quiet, about twelve of talking, then one plain verdict.
//!
//! LOUDNESS ONLY. Each tenth of a second of sound becomes one number (its RMS)
//! and is dropped at once. No sound is kept, written to disk, logged or sent,
//! and nothing here turns speech into text.
//!
//! THE MICROPHONE IS SHARED. The test refuses while Atlas Live, "hey Atlas",
//! the talk button, talk-to-type or a Settings recording has it, and takes it
//! from nobody. While it runs, `SampleState::recording` is true, so all of
//! those refuse in turn.
//!
//! The rule is the phone's too (`voice/MicTest.kt`); tests/mic-test.mjs holds
//! the numbers and the words of the two equal.
//!
//! Settings window only (permissions/surfaces.toml, `settings-surface`).

use std::sync::atomic::Ordering;
use std::sync::{mpsc, Arc, Mutex, MutexGuard};
use std::time::{Duration, Instant};

use serde::Serialize;
use tauri::{AppHandle, Manager, State};

use crate::voice::{bar_in_noise, rms, spawn_capture_thread, wait_for_ready};
use crate::voice_training::SampleState;

const QUIET_SECONDS: f32 = 5.0;
const TALK_SECONDS: f32 = 12.0;
/// How much sound one loudness number covers: a tenth of a second.
const STEPS_PER_SECOND: u32 = 10;
/// Extra time before a microphone that stopped sending sound is given up on.
const SPARE: Duration = Duration::from_secs(5);
const POLL: Duration = Duration::from_millis(50);

const RUNNING: &str = "The microphone test is already running.";
const WAKE_HAS_MIC: &str =
    "Atlas is listening for \"hey Atlas\". Stop listening in the Atlas bar first, then test.";
const TALK_HAS_MIC: &str =
    "The Atlas bar's talk button is using the microphone. Let go of it first.";
const STOPPED: &str = "it stopped before the test finished";

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize)]
#[serde(rename_all = "camelCase")]
pub(crate) enum Verdict {
    TooQuiet,
    OnlyJust,
    Good,
    /// Every sample was exactly zero: muted, or blocked by Windows.
    Silent,
}

/// The value `part` of the way up the sorted `levels` (0.5 is the median).
fn percentile(levels: &[f32], part: f32) -> f32 {
    let mut sorted = levels.to_vec();
    sorted.sort_by(f32::total_cmp);
    let last = sorted.len().saturating_sub(1);
    sorted
        .get((last as f32 * part).round() as usize)
        .copied()
        .unwrap_or(0.0)
}

/// Would Atlas tell this voice from this room? The bar is the listener's own.
fn judge(quiet: &[f32], talking: &[f32]) -> Verdict {
    if quiet.iter().chain(talking).all(|l| *l == 0.0) {
        return Verdict::Silent;
    }
    let bar = bar_in_noise(percentile(quiet, 0.5));
    let voice = percentile(talking, 0.75);
    if voice < bar {
        Verdict::TooQuiet
    } else if voice < 2.0 * bar {
        Verdict::OnlyJust
    } else {
        Verdict::Good
    }
}

/// The loudness numbers so far. The phase follows from how many there are.
#[derive(Default)]
struct Meter {
    levels: Vec<f32>,
}

impl Meter {
    const QUIET: usize = (QUIET_SECONDS * STEPS_PER_SECOND as f32) as usize;
    const ALL: usize = Self::QUIET + (TALK_SECONDS * STEPS_PER_SECOND as f32) as usize;

    fn push(&mut self, level: f32) {
        if !self.done() {
            self.levels.push(level);
        }
    }

    fn done(&self) -> bool {
        self.levels.len() >= Self::ALL
    }

    /// Whole seconds left of the part now running, rounded up.
    fn seconds_left(&self) -> u32 {
        let end = if self.levels.len() < Self::QUIET {
            Self::QUIET
        } else {
            Self::ALL
        };
        (end.saturating_sub(self.levels.len()) as u32).div_ceil(STEPS_PER_SECOND)
    }

    fn verdict(&self) -> Option<Verdict> {
        self.done()
            .then(|| judge(&self.levels[..Self::QUIET], &self.levels[Self::QUIET..]))
    }
}

/// Takes every whole step of new sound out of `buf` as loudness numbers.
fn drain_levels(buf: &mut Vec<i16>, step: usize) -> Vec<f32> {
    let step = step.max(1);
    let whole = buf.len() / step * step;
    let levels = buf[..whole].chunks_exact(step).map(rms).collect();
    buf.drain(..whole);
    levels
}

#[derive(Default)]
struct Now {
    running: bool,
    opened: bool,
    cancelled: bool,
    stop_tx: Option<mpsc::Sender<()>>,
    meter: Meter,
    /// Why there is no verdict, once a test ended without one.
    problem: Option<String>,
}

/// The test running now, or how the last one ended. Lives in [`SampleState`].
#[derive(Default)]
pub(crate) struct MicTest(Arc<Mutex<Now>>);

impl MicTest {
    /// The test holds the microphone (or is opening or closing it).
    pub(crate) fn running(&self) -> bool {
        lock(&self.0).running
    }
}

fn lock(now: &Mutex<Now>) -> MutexGuard<'_, Now> {
    now.lock().unwrap_or_else(|p| p.into_inner())
}

/// What the page draws. `phase` is idle, opening, quiet, talk or done.
#[derive(Debug, Clone, PartialEq, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct MicTestNow {
    phase: &'static str,
    seconds_left: u32,
    level: f32,
    verdict: Option<Verdict>,
    problem: Option<String>,
}

fn describe(now: &Now) -> MicTestNow {
    let verdict = if now.running {
        None
    } else {
        now.meter.verdict()
    };
    let phase = if now.running && !now.opened {
        "opening"
    } else if now.running && now.meter.levels.len() < Meter::QUIET {
        "quiet"
    } else if now.running {
        "talk"
    } else if verdict.is_some() || now.problem.is_some() {
        "done"
    } else {
        "idle"
    };
    MicTestNow {
        phase,
        seconds_left: if now.running {
            now.meter.seconds_left()
        } else {
            0
        },
        level: now
            .meter
            .levels
            .last()
            .filter(|_| now.running)
            .map_or(0.0, |l| (l * 4.0).min(1.0)),
        verdict,
        problem: now.problem.clone(),
    }
}

/// Who else has the microphone, in words. Asked before the test claims it and
/// again after: the others ask `SampleState::recording` before opening it.
fn mic_taken(app: &AppHandle) -> Option<String> {
    if crate::voice::LIVE_MODE.load(Ordering::SeqCst) {
        return Some(format!("{}.", crate::live::BUSY_MIC));
    }
    if app.state::<crate::voice::AutoListenState>().busy() {
        return Some(WAKE_HAS_MIC.to_string());
    }
    if app.state::<crate::voice::VoiceCaptureState>().busy() {
        return Some(TALK_HAS_MIC.to_string());
    }
    if app.state::<crate::talk_type::TalkTypeState>().mic_busy() {
        return Some(crate::voice::TALK_TYPE_HAS_MIC.to_string());
    }
    if app.state::<SampleState>().sampling() {
        return Some(crate::voice_training::MIC_IN_SETTINGS.to_string());
    }
    None
}

/// Starts the test and returns at once; the page then asks [`mic_test_now`].
#[tauri::command]
pub async fn start_mic_test(app: AppHandle, state: State<'_, SampleState>) -> Result<(), String> {
    if let Some(why) = mic_taken(&app) {
        return Err(why);
    }
    let shared = Arc::clone(&state.mic_test.0);
    let (stop_tx, stop_rx) = mpsc::channel();
    {
        let mut now = lock(&shared);
        if now.running {
            return Err(RUNNING.to_string());
        }
        *now = Now {
            running: true,
            stop_tx: Some(stop_tx.clone()),
            ..Now::default()
        };
    }
    if let Some(why) = mic_taken(&app) {
        *lock(&shared) = Now::default();
        return Err(why);
    }
    // Opening the microphone can take seconds, so its own thread waits for it.
    std::thread::spawn(move || run(&shared, stop_tx, stop_rx));
    Ok(())
}

fn run(shared: &Arc<Mutex<Now>>, stop_tx: mpsc::Sender<()>, stop_rx: mpsc::Receiver<()>) {
    let (ready_tx, ready_rx) = mpsc::channel();
    let theirs = Arc::clone(shared);
    let join = spawn_capture_thread(
        Arc::new(Mutex::new(Vec::new())),
        None,
        ready_tx,
        stop_rx,
        move |samples, spec, stop_rx| {
            let step = (spec.sample_rate / STEPS_PER_SECOND) as usize * usize::from(spec.channels);
            // What arrived while the microphone was opening is not the test's.
            samples.lock().unwrap_or_else(|p| p.into_inner()).clear();
            lock(&theirs).opened = true;
            let give_up =
                Instant::now() + Duration::from_secs_f32(QUIET_SECONDS + TALK_SECONDS) + SPARE;
            while matches!(
                stop_rx.recv_timeout(POLL),
                Err(mpsc::RecvTimeoutError::Timeout)
            ) && Instant::now() < give_up
            {
                let levels = {
                    let mut buf = samples.lock().unwrap_or_else(|p| p.into_inner());
                    drain_levels(&mut buf, step)
                };
                let mut now = lock(&theirs);
                for level in levels {
                    now.meter.push(level);
                }
                if now.meter.done() {
                    return;
                }
            }
        },
    );
    let opened = wait_for_ready(ready_rx, stop_tx);
    let _ = join.join();
    let mut now = lock(shared);
    if now.cancelled {
        *now = Now::default();
        return;
    }
    now.running = false;
    now.stop_tx = None;
    if !now.meter.done() {
        now.problem = Some(opened.err().unwrap_or_else(|| STOPPED.to_string()));
    }
}

/// How the test is going: the part, the seconds left, a level, the verdict.
#[tauri::command]
pub fn mic_test_now(state: State<SampleState>) -> MicTestNow {
    describe(&lock(&state.mic_test.0))
}

/// Stops the test and closes the microphone. No verdict.
#[tauri::command]
pub fn cancel_mic_test(state: State<SampleState>) {
    let mut now = lock(&state.mic_test.0);
    if !now.running {
        return;
    }
    now.cancelled = true;
    if let Some(stop) = now.stop_tx.take() {
        let _ = stop.send(());
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The same rooms and voices as the phone's `MicTestTest`.
    #[test]
    fn the_verdict_follows_the_listeners_own_bar() {
        for (noise, voice, want) in [
            // A quiet room: the bar is 0.006.
            (0.001, 0.005, Verdict::TooQuiet),
            (0.001, 0.008, Verdict::OnlyJust),
            (0.001, 0.05, Verdict::Good),
            // Some noise: three times it.
            (0.01, 0.029, Verdict::TooQuiet),
            (0.01, 0.05, Verdict::OnlyJust),
            (0.01, 0.07, Verdict::Good),
            // A loud fan: 1.8 times it.
            (0.05, 0.08, Verdict::TooQuiet),
            (0.05, 0.12, Verdict::OnlyJust),
            (0.05, 0.2, Verdict::Good),
            // Very loud: the bar stops at 0.25.
            (0.2, 0.24, Verdict::TooQuiet),
            (0.2, 0.3, Verdict::OnlyJust),
            (0.0, 0.0, Verdict::Silent),
            // A headset that mutes itself between words is not a dead one.
            (0.0, 0.05, Verdict::Good),
        ] {
            assert_eq!(judge(&[noise; 5], &[voice; 5]), want, "{noise} {voice}");
        }
    }

    #[test]
    fn a_click_or_a_pause_does_not_change_the_answer() {
        // One bang in the quiet part; a third of the talking part is pauses.
        let quiet = [0.001, 0.6, 0.001, 0.001, 0.001];
        let talking = [0.001, 0.05, 0.05, 0.001, 0.05, 0.05];
        assert_eq!(judge(&quiet, &talking), Verdict::Good);
        assert_eq!(percentile(&[4.0, 1.0, 3.0, 2.0, 5.0], 0.5), 3.0);
        assert_eq!(percentile(&[4.0, 1.0, 3.0, 2.0, 5.0], 0.75), 4.0);
        assert_eq!(percentile(&[], 0.5), 0.0);
    }

    #[test]
    fn quiet_then_talk_then_a_verdict() {
        let mut now = Now {
            running: true,
            ..Now::default()
        };
        assert_eq!(describe(&now).phase, "opening");
        now.opened = true;
        assert_eq!(
            (describe(&now).phase, describe(&now).seconds_left),
            ("quiet", 5)
        );
        for _ in 0..50 {
            now.meter.push(0.001);
        }
        assert_eq!(
            (describe(&now).phase, describe(&now).seconds_left),
            ("talk", 12)
        );
        for _ in 0..200 {
            now.meter.push(0.05);
        }
        assert_eq!(now.meter.levels.len(), Meter::ALL);
        assert_eq!(describe(&now).verdict, None, "the microphone is still open");
        now.running = false;
        assert_eq!(describe(&now).phase, "done");
        assert_eq!(describe(&now).verdict, Some(Verdict::Good));
    }

    #[test]
    fn a_test_cut_short_has_no_verdict() {
        let now = Now {
            problem: Some("no microphone was found".to_string()),
            ..Now::default()
        };
        assert_eq!(describe(&now).phase, "done");
        assert_eq!(describe(&now).verdict, None);
        assert_eq!(describe(&Now::default()).phase, "idle");
    }

    #[test]
    fn sound_is_dropped_as_it_is_measured() {
        let mut buf = vec![i16::MAX; 25];
        assert_eq!(drain_levels(&mut buf, 10), vec![1.0, 1.0]);
        assert_eq!(buf.len(), 5);
        assert!(drain_levels(&mut buf, 10).is_empty());
    }
}
