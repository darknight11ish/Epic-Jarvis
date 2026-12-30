//! Atlas's own PIN for opening Atlas on this PC (the owner, 2026-12-30: "All
//! three" - app lock, tidier screens, tool switches). The PC's half of the
//! phone's `AtlasLock.kt`: the rules only, with no Tauri and no Windows in
//! them, so their tests run anywhere. The record is kept by `lock.rs` in
//! Windows Credential Manager, never in the settings file and never in a page.
//!
//! What is kept is never the PIN: a random salt and a slow hash of what was
//! typed (PBKDF2-HMAC-SHA256, the phone's own number of rounds), plus how
//! many wrong tries there have been in a row. A short PIN is still a short
//! PIN - a program already running as the owner could try them all against the
//! record - so this is a lock against someone at the keyboard, not against
//! something running on the PC. The lock screen says nothing more than that.
//!
//! **It never locks the owner out of their own data.** There is no lockout and
//! nothing is erased: after five wrong tries each further one waits longer (up
//! to 15 minutes), and Windows Hello opens Atlas at any time, from which a new
//! PIN can be set in Settings.

use std::time::{Duration, Instant};

use base64::Engine as _;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};

pub const PIN_MIN: usize = 4;
pub const PIN_MAX: usize = 16;

/// PBKDF2 rounds, the phone's figure (`AtlasLock.ROUNDS`).
pub const ROUNDS: u32 = 210_000;

pub const SALT_BYTES: usize = 16;

/// This many wrong tries cost nothing extra (`AtlasLock.FREE_TRIES`).
pub const FREE_TRIES: u32 = 5;

/// Why `pin` cannot be used, or `None` when it can.
pub fn refuse(pin: &str) -> Option<String> {
    if !pin.bytes().all(|b| b.is_ascii_digit()) {
        Some("A PIN is digits only.".to_string())
    } else if pin.len() < PIN_MIN {
        Some(format!("Use at least {PIN_MIN} digits."))
    } else if pin.len() > PIN_MAX {
        Some(format!("Use at most {PIN_MAX} digits."))
    } else {
        None
    }
}

/// What is kept for the PIN.
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct PinRecord {
    pub salt: String,
    pub rounds: u32,
    pub hash: String,
    /// Wrong tries in a row. Survives a restart, so restarting the app does
    /// not give free tries.
    #[serde(default)]
    pub fails: u32,
}

/// The record for `pin`, under `salt` (random, from the caller).
pub fn record(pin: &str, salt: &[u8], rounds: u32) -> PinRecord {
    let engine = base64::engine::general_purpose::STANDARD;
    PinRecord {
        salt: engine.encode(salt),
        rounds,
        hash: engine.encode(derive(pin.as_bytes(), salt, rounds)),
        fails: 0,
    }
}

/// A stored record read back, or `None` for anything unreadable - which the
/// caller treats as "there is no PIN", so Windows Hello opens Atlas instead.
pub fn parse(stored: &str) -> Option<PinRecord> {
    let record: PinRecord = serde_json::from_str(stored).ok()?;
    let engine = base64::engine::general_purpose::STANDARD;
    let salt = engine.decode(&record.salt).ok()?;
    let hash = engine.decode(&record.hash).ok()?;
    (!salt.is_empty() && hash.len() == 32 && record.rounds > 0).then_some(record)
}

/// Whether `pin` is the recorded one. The hashes are compared in constant
/// time; anything unreadable is "no".
pub fn matches(record: &PinRecord, pin: &str) -> bool {
    let engine = base64::engine::general_purpose::STANDARD;
    let (Ok(salt), Ok(hash)) = (engine.decode(&record.salt), engine.decode(&record.hash)) else {
        return false;
    };
    if record.rounds == 0 || hash.len() != 32 {
        return false;
    }
    let got = derive(pin.as_bytes(), &salt, record.rounds);
    got.iter()
        .zip(hash.iter())
        .fold(0u8, |acc, (a, b)| acc | (a ^ b))
        == 0
}

/// PBKDF2-HMAC-SHA256, one 32-byte block (RFC 8018; test vectors below). Done
/// here over `sha2` rather than adding two more crates for twenty lines.
fn derive(password: &[u8], salt: &[u8], rounds: u32) -> [u8; 32] {
    let mut key = [0u8; 64];
    if password.len() > 64 {
        key[..32].copy_from_slice(&Sha256::digest(password));
    } else {
        key[..password.len()].copy_from_slice(password);
    }
    let pad = |byte: u8| {
        let mut block = [byte; 64];
        for (b, k) in block.iter_mut().zip(key.iter()) {
            *b ^= k;
        }
        let mut hasher = Sha256::new();
        hasher.update(block);
        hasher
    };
    let inner = pad(0x36);
    let outer = pad(0x5c);
    let mac = |parts: &[&[u8]]| -> [u8; 32] {
        let mut i = inner.clone();
        for p in parts {
            i.update(p);
        }
        let mut o = outer.clone();
        o.update(i.finalize());
        o.finalize().into()
    };

    let mut u = mac(&[salt, &1u32.to_be_bytes()]);
    let mut out = u;
    for _ in 1..rounds {
        u = mac(&[&u]);
        for (o, x) in out.iter_mut().zip(u.iter()) {
            *o ^= x;
        }
    }
    out
}

/// How long to wait after the `fails`th wrong try in a row - the phone's
/// ladder (`AtlasLock.waitAfter`). No lockout: it stops at 15 minutes.
pub fn wait_after(fails: u32) -> Duration {
    let secs = match fails {
        n if n < FREE_TRIES => 0,
        5 => 30,
        6 => 60,
        7 => 2 * 60,
        8 => 5 * 60,
        _ => 15 * 60,
    };
    Duration::from_secs(secs)
}

/// How long is still to wait, `since` being the last wrong try (or, after a
/// restart, when this run first looked - so the whole wait starts again).
pub fn wait_left(fails: u32, since: Instant, now: Instant) -> Duration {
    wait_after(fails).saturating_sub(now.saturating_duration_since(since))
}

/// Whole seconds still to wait, rounded up.
pub fn wait_secs(left: Duration) -> u64 {
    left.as_secs() + u64::from(left.subsec_nanos() > 0)
}

/// "30 seconds", "2 minutes": rounded up (`AtlasLock.waitWords`).
pub fn wait_words(left: Duration) -> String {
    let seconds = wait_secs(left);
    if seconds < 60 {
        return if seconds == 1 {
            "1 second".to_string()
        } else {
            format!("{seconds} seconds")
        };
    }
    let minutes = seconds.div_ceil(60);
    if minutes == 1 {
        "1 minute".to_string()
    } else {
        format!("{minutes} minutes")
    }
}

/// What the lock screen says after a wrong PIN.
pub fn wrong_words(fails: u32, left: Duration) -> String {
    if !left.is_zero() {
        return format!("Wrong PIN. Try again in {}.", wait_words(left));
    }
    match FREE_TRIES.saturating_sub(fails) {
        1 => "Wrong PIN. 1 try left before a wait.".to_string(),
        n => format!("Wrong PIN. {n} tries left before a wait."),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn hex(bytes: &[u8]) -> String {
        bytes.iter().map(|b| format!("{b:02x}")).collect()
    }

    #[test]
    fn pbkdf2_matches_the_published_vectors() {
        // PBKDF2-HMAC-SHA256, password "password", salt "salt", 32 bytes.
        assert_eq!(
            hex(&derive(b"password", b"salt", 1)),
            "120fb6cffcf8b32c43e7225256c4f837a86548c92ccc35480805987cb70be17b"
        );
        assert_eq!(
            hex(&derive(b"password", b"salt", 2)),
            "ae4d0c95af6b46d32d0adff928f06dd02a303f8ef3c251dfd6e2d85a95474c43"
        );
        assert_eq!(
            hex(&derive(b"password", b"salt", 4096)),
            "c5e478d59288c841aa530db6845c4c8d962893a001ce4e11a4963873aa98134a"
        );
    }

    #[test]
    fn a_pin_is_four_to_sixteen_digits() {
        assert!(refuse("1234").is_none());
        assert!(refuse("1234567890123456").is_none());
        assert!(refuse("123").is_some());
        assert!(refuse("12345678901234567").is_some());
        assert!(refuse("12a4").is_some());
        assert!(refuse("١٢٣٤").is_some(), "other digits are not 0-9");
    }

    #[test]
    fn only_the_recorded_pin_matches() {
        let r = record("2468", b"0123456789abcdef", 10);
        assert!(matches(&r, "2468"));
        assert!(!matches(&r, "2469"));
        assert!(!matches(&r, ""));
        let stored = serde_json::to_string(&r).unwrap();
        assert!(!stored.contains("2468"), "the PIN itself is never stored");
        assert_eq!(parse(&stored), Some(r));
    }

    #[test]
    fn a_damaged_record_is_no_record() {
        assert_eq!(parse("not json"), None);
        assert_eq!(parse(r#"{"salt":"","rounds":1,"hash":""}"#), None);
        let mut r = record("1111", b"0123456789abcdef", 10);
        r.hash = "AAAA".to_string();
        assert!(!matches(&r, "1111"));
        assert_eq!(parse(&serde_json::to_string(&r).unwrap()), None);
    }

    #[test]
    fn waits_grow_and_never_lock_out() {
        for n in 0..FREE_TRIES {
            assert_eq!(wait_after(n), Duration::ZERO);
        }
        assert_eq!(wait_after(5), Duration::from_secs(30));
        assert_eq!(wait_after(8), Duration::from_secs(300));
        assert_eq!(wait_after(9), Duration::from_secs(900));
        assert_eq!(wait_after(1000), Duration::from_secs(900));
    }

    #[test]
    fn the_wait_runs_down_and_is_worded() {
        let t = Instant::now();
        assert_eq!(wait_left(5, t, t), Duration::from_secs(30));
        assert_eq!(
            wait_left(5, t, t + Duration::from_secs(40)),
            Duration::ZERO
        );
        assert_eq!(wait_words(Duration::from_millis(29_500)), "30 seconds");
        assert_eq!(wait_words(Duration::from_secs(61)), "2 minutes");
        assert_eq!(
            wrong_words(4, Duration::ZERO),
            "Wrong PIN. 1 try left before a wait."
        );
        assert_eq!(
            wrong_words(5, Duration::from_secs(30)),
            "Wrong PIN. Try again in 30 seconds."
        );
    }
}
