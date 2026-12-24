//! Finding the beat in what is playing (2026-12-24, the owner: "Continue to
//! build it but make it a toggle that is defaulted to on"). Pure: numbers in, a
//! speed and the time of a beat out. `music.rs` feeds it; the phone runs the
//! same steps (MusicBeat.kt), held to this file by shared cases.
//!
//! WHAT IT KEEPS. Eight seconds of ONE number per hundredth of a second (how
//! suddenly it just got louder). No sound can be made from that, it is never
//! written down, and it is dropped when the listening stops.
//!
//! HOW. (1) Each hop's loudness in three bands, squeezed, and only its rises
//! kept: drums and plucks stand up as spikes. (2) Twice a second the spikes are
//! compared with themselves a beat, two, three and four beats later, for every
//! speed from 60 to 180 a minute; the best is the speed. (3) A comb with that
//! spacing is slid along the last seconds; where it catches most is the beat.
//! Talk, a film or rain has no such spacing, and is not called music.

/// Seconds of spikes looked at.
const WINDOW_S: f32 = 8.0;
/// Nothing is said before this much has been heard.
const FIRST_S: f32 = 4.0;
const LOOK_EVERY_S: f32 = 0.5;
const BPM_LOW: f32 = 60.0;
const BPM_HIGH: f32 = 180.0;
/// The speed most music is felt at, and how strongly it is preferred.
const BPM_LIKELY: f32 = 104.0;
const SPREAD: f32 = 0.75;
/// How steady it must be to start moving, and to go on.
const SURE_ON: f32 = 0.25;
const SURE_OFF: f32 = 0.15;
const LOOKS_ON: u32 = 4;
const LOOKS_OFF: u32 = 7;
/// Quieter than this (RMS, 0 to 1) for [`HUSH_S`] is no music at all.
const HUSH: f32 = 0.0012;
const HUSH_S: f32 = 1.2;

/// What the faces are told. Never sound, never a name.
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Beat {
    pub bpm: f32,
    /// How long before the newest hop the last beat fell, in seconds.
    pub ago: f32,
    /// How lively it is, 0 to 1.
    pub energy: f32,
    pub sure: f32,
}

pub struct Finder {
    fps: f32,
    spikes: Vec<f32>,
    /// Written so far, ever; the newest is at `(n - 1) % spikes.len()`.
    n: usize,
    was: [f32; 3],
    mean: f32,
    quiet: f32,
    heard: f32,
    since: f32,
    bpm: f32,
    other: f32,
    other_looks: u32,
    good: u32,
    bad: u32,
    on: bool,
    energy: f32,
    pub(crate) sure: f32,
    ago: f32,
}

fn squeeze(x: f32) -> f32 {
    (1.0 + 300.0 * x.max(0.0)).ln()
}

impl Finder {
    /// `fps`: how many hops a second [`Finder::push`] will be given.
    pub fn new(fps: f32) -> Self {
        Self {
            fps,
            spikes: vec![0.0; (WINDOW_S * fps) as usize],
            n: 0,
            was: [0.0; 3],
            mean: 0.0,
            quiet: 0.0,
            heard: 0.0,
            since: 0.0,
            bpm: 0.0,
            other: 0.0,
            other_looks: 0,
            good: 0,
            bad: 0,
            on: false,
            energy: 0.5,
            sure: 0.0,
            ago: 0.0,
        }
    }

    /// Forgets everything heard.
    pub fn clear(&mut self) {
        *self = Self::new(self.fps);
    }

    /// One hop: the loudness (RMS) of its low, middle and high parts.
    /// Returns true when there is something new to say ([`Finder::beat`]).
    pub fn push(&mut self, bands: [f32; 3]) -> bool {
        let dt = 1.0 / self.fps;
        let loud = bands.iter().fold(0.0f32, |a, b| a.max(*b));
        if loud < HUSH {
            self.quiet += dt;
            if self.quiet >= HUSH_S && self.n > 0 {
                let was_on = self.on;
                self.clear();
                self.quiet = HUSH_S;
                return was_on;
            }
        } else {
            self.quiet = 0.0;
        }
        if self.n == 0 && loud < HUSH {
            return false;
        }
        let mut spike = 0.0;
        for (i, weight) in [1.3f32, 1.0, 0.7].iter().enumerate() {
            let y = squeeze(bands[i]);
            spike += weight * (y - self.was[i]).max(0.0);
            // Falls slowly, so a wobble inside one note is not a second note.
            let k = if y > self.was[i] {
                1.0
            } else {
                1.0 - (-dt / 0.05).exp()
            };
            self.was[i] += (y - self.was[i]) * k;
        }
        if self.n == 0 {
            spike = 0.0;
        }
        let len = self.spikes.len();
        self.spikes[self.n % len] = spike;
        self.n += 1;
        self.mean += (spike - self.mean) * dt.max(1.0 / self.n as f32).min(1.0);
        self.heard += dt;
        self.ago += dt;
        self.since += dt;
        if self.since < LOOK_EVERY_S || self.heard < FIRST_S {
            return false;
        }
        self.since = 0.0;
        self.look()
    }

    /// The beat now, or `None` while nothing steady is playing.
    pub fn beat(&self) -> Option<Beat> {
        self.on.then_some(Beat {
            bpm: self.bpm,
            ago: self.ago % (60.0 / self.bpm),
            energy: self.energy,
            sure: self.sure,
        })
    }

    fn look(&mut self) -> bool {
        let x = self.line();
        let zero: f32 = x.iter().map(|v| v * v).sum::<f32>() / x.len() as f32;
        if zero <= 1e-9 {
            return self.judge(0.0);
        }
        // How alike the line is to itself `lag` hops later, for every lag needed.
        let longest = ((60.0 / BPM_LOW * self.fps) as usize * 4 + 2).min(x.len() * 3 / 4);
        let alike: Vec<f32> = (0..longest)
            .map(|lag| {
                let n = x.len() - lag;
                x[lag..]
                    .iter()
                    .zip(&x[..n])
                    .map(|(a, b)| a * b)
                    .sum::<f32>()
                    / n as f32
                    / zero
            })
            .collect();
        let at = |lag: f32| -> Option<f32> {
            let i = lag.floor() as usize;
            (i + 1 < alike.len()).then(|| alike[i] + (alike[i + 1] - alike[i]) * (lag - i as f32))
        };
        let comb = |bpm: f32| -> f32 {
            let (mut sum, mut n) = (0.0, 0.0);
            for k in 1..=4 {
                if let Some(v) = at(k as f32 * 60.0 / bpm * self.fps) {
                    sum += v;
                    n += 1.0;
                }
            }
            if n > 1.0 {
                sum / n
            } else {
                0.0
            }
        };
        let liked = |bpm: f32| (-0.5 * ((bpm / BPM_LIKELY).log2() / SPREAD).powi(2)).exp();
        let (mut best, mut score) = (0.0, f32::MIN);
        let mut bpm = BPM_LOW;
        while bpm <= BPM_HIGH {
            let held = if self.bpm > 0.0 && (bpm / self.bpm - 1.0).abs() < 0.03 {
                1.12
            } else {
                1.0
            };
            let s = comb(bpm) * liked(bpm) * held;
            if s > score {
                (best, score) = (bpm, s);
            }
            bpm *= 1.006;
        }
        // A slow song's in-between notes are not beats: when every second one
        // stands out clearly, the slower speed is the one people nod to.
        let one = at(60.0 / best * self.fps).unwrap_or(0.0);
        let two = at(120.0 / best * self.fps).unwrap_or(0.0);
        if best > 128.0 && one < 0.86 * two {
            best *= 0.5;
        }
        let sure = comb(best);
        if self.bpm == 0.0 || !self.on || (best / self.bpm - 1.0).abs() < 0.04 {
            let k = if self.bpm > 0.0 && (best / self.bpm - 1.0).abs() < 0.04 {
                0.5
            } else {
                1.0
            };
            self.bpm = if self.bpm > 0.0 {
                self.bpm + (best - self.bpm) * k
            } else {
                best
            };
            self.other_looks = 0;
        } else {
            // Another speed has to be the best three looks running.
            self.other_looks = if (best / self.other - 1.0).abs() < 0.04 {
                self.other_looks + 1
            } else {
                1
            };
            self.other = best;
            if self.other_looks >= 3 {
                self.bpm = best;
                self.other_looks = 0;
            }
        }
        self.phase(&x);
        // Lively: quick, and with a good deal of low end moving in it.
        let quick = ((self.bpm - 66.0) / 74.0).clamp(0.0, 1.0);
        let punch = (self.mean * self.fps / 9.0).clamp(0.0, 1.0);
        let e = (0.10 + 0.60 * quick + 0.30 * punch).clamp(0.0, 1.0);
        self.energy += (e - self.energy) * 0.3;
        self.judge(sure)
    }

    /// The spikes oldest first, less what is usual around them, softened a little.
    fn line(&self) -> Vec<f32> {
        let len = self.spikes.len();
        let have = self.n.min(len);
        let raw: Vec<f32> = (0..have)
            .map(|i| self.spikes[(self.n - have + i) % len].min(8.0 * self.mean))
            .collect();
        let half = (0.4 * self.fps) as usize;
        let mut sum: f32 = raw[..half.min(have)].iter().sum();
        let mut out = Vec::with_capacity(have);
        for i in 0..have {
            if i + half < have {
                sum += raw[i + half];
            }
            if i > half {
                sum -= raw[i - half - 1];
            }
            let n = (i + half).min(have - 1) + 1 - i.saturating_sub(half);
            out.push((raw[i] - sum / n as f32).max(0.0));
        }
        let mean = out.iter().sum::<f32>() / have as f32;
        (0..have)
            .map(|i| {
                0.25 * out[i.saturating_sub(1)] + 0.5 * out[i] + 0.25 * out[(i + 1).min(have - 1)]
                    - mean
            })
            .collect()
    }

    /// Slides a comb of beats along the newest seconds, and nudges the speed to
    /// what fits best there.
    fn phase(&mut self, x: &[f32]) {
        let last = x.len() - 1;
        let (mut best, mut ago, mut bpm) = (f32::MIN, 0.0, self.bpm);
        for i in -4i32..=4 {
            let b = self.bpm * (1.0 + 0.004 * i as f32);
            let step = 60.0 / b * self.fps;
            let mut back = 0.0;
            while back < step {
                let (mut sum, mut weight, mut w, mut p) = (0.0, 0.0, 1.0, back);
                while p <= last as f32 - 1.0 {
                    let q = last as f32 - p;
                    let j = q.floor() as usize;
                    let v = x[j] + (x[(j + 1).min(last)] - x[j]) * (q - j as f32);
                    sum += w * v;
                    weight += w;
                    w *= 0.90;
                    p += step;
                }
                let s = sum / weight * (1.0 - 0.01 * i.abs() as f32);
                if s > best {
                    (best, ago, bpm) = (s, back, b);
                }
                back += 0.5;
            }
        }
        // (Half a hop: a rise is seen in the hop after it began.)
        self.ago = (ago + 0.5) / self.fps;
        self.bpm += (bpm - self.bpm) * 0.5;
    }

    fn judge(&mut self, sure: f32) -> bool {
        self.sure = sure;
        let was = self.on;
        if sure >= SURE_ON {
            // (A very steady one counts double: it starts a second sooner.)
            self.good += if sure > 0.45 { 2 } else { 1 };
        } else {
            self.good = 0;
        }
        if sure < SURE_OFF {
            self.bad += 1;
        } else {
            self.bad = 0;
        }
        if !self.on && self.good >= LOOKS_ON {
            self.on = true;
        }
        if self.on && self.bad >= LOOKS_OFF {
            self.on = false;
        }
        self.on || was
    }
}

/// Sound to hops: three bands' loudness, [`Bands::FPS`] times a second. Keeps
/// no sound, only the filters' last values and the hop being added up.
pub struct Bands {
    per: f32,
    left: f32,
    low: f32,
    mid: f32,
    k_low: f32,
    k_mid: f32,
    sum: [f32; 3],
    count: f32,
}

impl Bands {
    pub const FPS: f32 = 100.0;

    pub fn new(rate: u32) -> Self {
        let rate = rate.max(8_000) as f32;
        let k = |hz: f32| 1.0 - (-2.0 * std::f32::consts::PI * hz / rate).exp();
        Self {
            per: rate / Self::FPS,
            left: rate / Self::FPS,
            low: 0.0,
            mid: 0.0,
            k_low: k(150.0),
            k_mid: k(2_000.0),
            sum: [0.0; 3],
            count: 0.0,
        }
    }

    pub fn push(&mut self, samples: &[f32], mut hop: impl FnMut([f32; 3])) {
        for &s in samples {
            let s = if s.is_finite() { s } else { 0.0 };
            self.low += (s - self.low) * self.k_low;
            self.mid += (s - self.mid) * self.k_mid;
            let b = [self.low, self.mid - self.low, s - self.mid];
            for (sum, b) in self.sum.iter_mut().zip(b) {
                *sum += b * b;
            }
            self.count += 1.0;
            self.left -= 1.0;
            if self.left <= 0.0 {
                self.left += self.per;
                hop([
                    (self.sum[0] / self.count).sqrt(),
                    (self.sum[1] / self.count).sqrt(),
                    (self.sum[2] / self.count).sqrt(),
                ]);
                self.sum = [0.0; 3];
                self.count = 0.0;
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Shared with the phone's MusicBeatTest: made loudness, and what this file
    /// found in it. `ATLAS_BEAT_CASES=write cargo test beat::` records it again.
    const CASES: &str = "../tests/fixtures/music-beat-cases.json";
    const COPY: &str = "../../jarvis-client/app/src/test/resources/music-beat-cases.json";

    struct Made {
        fps: f64,
        bpm: f64,
        at: f64,
        second: f64,
        seed: u32,
        left: u32,
        level: f64,
    }

    impl Made {
        fn next(&mut self) -> f64 {
            self.seed = self.seed.wrapping_mul(1_103_515_245).wrapping_add(12_345);
            f64::from(self.seed >> 16 & 0x7fff) / 32_768.0
        }

        /// Drums (`second`: how loud every second beat is), or with no speed talk.
        fn hop(&mut self, n: u32) -> [f32; 3] {
            let r = self.next();
            let v = if self.bpm > 0.0 {
                let b = (f64::from(n) / self.fps - self.at) * self.bpm / 60.0;
                let near = |x: f64, k: f64| (-(x - x.floor()) * k).exp();
                let amp = if b.floor().rem_euclid(2.0) == 1.0 {
                    self.second
                } else {
                    1.0
                };
                [
                    0.004 + 0.22 * amp * near(b, 8.0) + 0.004 * r,
                    0.02 + 0.08 * near(2.0 * b, 9.0),
                    0.01 + 0.03 * near(2.0 * b, 14.0),
                ]
            } else {
                if self.left == 0 {
                    self.left = 4 + (self.next() * 17.0) as u32;
                    self.level = self.next() * 0.15;
                }
                self.left -= 1;
                [
                    0.3 * self.level,
                    self.level * (0.7 + 0.3 * r) + 0.003,
                    0.2 * self.level,
                ]
            };
            v.map(|x| x as f32)
        }
    }

    fn run(c: &serde_json::Value) -> (Option<Beat>, f32) {
        let f = |k: &str| c[k].as_f64().unwrap();
        let mut made = Made {
            fps: f("fps"),
            bpm: f("bpm"),
            at: f("at"),
            second: f("second"),
            seed: f("seed") as u32,
            left: 0,
            level: 0.0,
        };
        let mut finder = Finder::new(f("fps") as f32);
        let mut first = 0.0;
        for n in 0..(f("secs") * f("fps")) as u32 {
            finder.push(made.hop(n));
            if first == 0.0 && finder.beat().is_some() {
                first = n as f32 / f("fps") as f32;
            }
        }
        (finder.beat(), first)
    }

    #[test]
    fn the_shared_cases() {
        let mut doc: serde_json::Value =
            serde_json::from_str(&std::fs::read_to_string(CASES).unwrap()).unwrap();
        let write = std::env::var("ATLAS_BEAT_CASES").as_deref() == Ok("write");
        for c in doc["cases"].as_array_mut().unwrap() {
            let (got, first) = run(c);
            let name = c["name"].as_str().unwrap().to_owned();
            let bpm = c["bpm"].as_f64().unwrap();
            assert_eq!(got.is_some(), bpm > 0.0, "{name}");
            let Some(b) = got else { continue };
            // The truth, whatever was recorded: the right speed, and the beat where it fell.
            let felt = c["felt"].as_f64().unwrap();
            assert!(
                (f64::from(b.bpm) / felt - 1.0).abs() < 0.01,
                "{name}: {}",
                b.bpm
            );
            let end = ((c["secs"].as_f64().unwrap() * c["fps"].as_f64().unwrap()).floor() - 1.0)
                / c["fps"].as_f64().unwrap();
            let beats = (end - f64::from(b.ago) - c["at"].as_f64().unwrap()) * felt / 60.0;
            assert!(
                (beats - beats.round()).abs() * 60.0 / felt < 0.03,
                "{name}: {beats} beats in"
            );
            assert!(first < 7.0, "{name} took {first} s");
            if write {
                c["got"] = serde_json::json!({ "bpm": (f64::from(b.bpm) * 100.0).round() / 100.0, "ago": (f64::from(b.ago) * 1e4).round() / 1e4, "energy": (f64::from(b.energy) * 1e3).round() / 1e3, "first": (f64::from(first) * 100.0).round() / 100.0 });
            }
            let was = |k: &str| c["got"][k].as_f64().unwrap() as f32;
            assert!(
                (was("bpm") - b.bpm).abs() < 0.3
                    && (was("ago") - b.ago).abs() < 0.006
                    && (was("energy") - b.energy).abs() < 0.02,
                "{name}: {b:?}, recorded {}",
                c["got"]
            );
        }
        if write {
            let text = serde_json::to_string_pretty(&doc).unwrap() + "\n";
            std::fs::write(CASES, &text).unwrap();
            std::fs::write(COPY, &text).unwrap();
        }
        let copy = |p: &str| std::fs::read_to_string(p).unwrap().replace('\r', "");
        assert_eq!(copy(CASES), copy(COPY), "the phone's copy is behind");
    }

    #[test]
    fn it_stops_when_the_music_does_and_forgets_it() {
        let mut made = Made {
            fps: 100.0,
            bpm: 120.0,
            at: 0.0,
            second: 1.0,
            seed: 7,
            left: 0,
            level: 0.0,
        };
        let mut f = Finder::new(100.0);
        for n in 0..900 {
            f.push(made.hop(n));
        }
        assert!(f.beat().is_some());
        let mut told = 0;
        for _ in 0..200 {
            told += u32::from(f.push([0.0; 3]) && f.beat().is_none());
        }
        assert_eq!(told, 1, "the end is said once");
        assert!(f.beat().is_none());
        assert!(
            f.n == 0 && f.spikes.iter().all(|x| *x == 0.0),
            "something was kept"
        );
    }

    #[test]
    fn sound_becomes_a_hundred_hops_a_second_in_three_bands() {
        for rate in [44_100u32, 48_000, 96_000] {
            let tone = |hz: f32| {
                (0..rate)
                    .map(|i| 0.5 * (i as f32 / rate as f32 * hz * std::f32::consts::TAU).sin())
                    .collect::<Vec<_>>()
            };
            for (hz, band) in [(50.0, 0), (700.0, 1), (9_000.0, 2)] {
                let (mut hops, mut last) = (0, [0.0f32; 3]);
                Bands::new(rate).push(&tone(hz), |h| {
                    hops += 1;
                    last = h;
                });
                assert!((99..=101).contains(&hops), "{rate}: {hops}");
                assert!(
                    (0..3).all(|i| i == band || last[band] > last[i]),
                    "{hz} Hz at {rate}: {last:?}"
                );
            }
        }
        let mut n = 0;
        Bands::new(48_000).push(&[f32::NAN; 4_800], |h| {
            n += 1;
            assert_eq!(h, [0.0; 3]);
        });
        assert_eq!(n, 10);
    }
}
