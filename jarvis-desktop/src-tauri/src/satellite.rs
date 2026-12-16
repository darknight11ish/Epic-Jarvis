//! Satellite mode: this computer uses Atlas on your PC instead of running it.
//!
//! The owner's ask (2026-12-12): he is usually away from the desktop PC that
//! runs Atlas and uses a laptop far more, and wants the desktop app on the
//! laptop "connected to Atlas fully" without hosting Atlas there. He said yes
//! to starting it the same day (decisions.d/2026-12-12-satellite-desktop-app.md).
//!
//! This is the first slice. It adds one switch, kept in this app's own
//! settings file, and three commands:
//!
//! * [`satellite_status`] - is the switch on, which address is saved, and the
//!   one plain sentence for what is missing.
//! * [`set_satellite`] - turns the switch on or off. Turning it ON also turns
//!   OFF "Let Atlas Desktop start and stop Atlas", so this computer never
//!   starts a copy of Atlas of its own, and it is refused while this app is
//!   running an Atlas it started (a satellite must not quietly stop the PC's
//!   Atlas). Turning it on or off widens nothing: the address is still the one
//!   Settings, Connection saved, under the same own-networks rule, so it needs
//!   no Windows Hello.
//! * [`satellite_check`] - asks the PC who this computer is (`GET
//!   /api/devices`, the same read the Devices list makes) and says it in one
//!   sentence: connected as which device, or why not.
//!
//! **Pairing is unchanged and as strong as the phone's.** The satellite's key
//! is minted at the PC (`jarvis_devices.py --add-device "<name>" --kind
//! laptop`, docs/JARVIS-API.md section 90.5) and pasted into Settings,
//! Connection's Token box, which keeps it in Windows Credential Manager. This
//! module never sees, stores or logs the key; it only reads the PC's answer
//! about which device the key belongs to. The PC still checks every request
//! against its own registry, so Remove on the PC cuts the satellite off.
//!
//! **What is NOT in this slice** (each is a later step, see
//! /mnt/project-files/laptop-client/ and docs/ARCHITECTURE.md section 8): a
//! first-run "connect to my PC" screen, hiding the controls that only make
//! sense on the PC (models, graphics cards, backend updates, "Let my phone
//! reach this"), and voice. Risky approvals stay on the PC or the paired phone:
//! the PC refuses them from any device without its own signing key.

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, base_is_loopback, base_problem, configured_base,
    jarvis_base, jarvis_client, jarvis_headers, SETTINGS_STORE,
};

/// The switch, in this app's own settings file (`jarvis-desktop.json`).
pub(crate) const SATELLITE_KEY: &str = "satellite";

/// The route that says which device a key belongs to.
const DEVICES_PATH: &str = "/api/devices";

/// How long the check waits for the PC.
const CHECK_TIMEOUT: std::time::Duration = std::time::Duration::from_secs(10);

/// No address saved yet: a satellite would otherwise ask this computer.
pub(crate) const NEEDS_ADDRESS: &str = "Type your PC's address in Atlas's address above, then \
     Save connection. It is the address under Settings, Connection on your PC, like \
     http://100.101.2.3:4719.";

/// The saved address is this computer itself.
pub(crate) const ADDRESS_IS_HERE: &str = "That address is this computer, not your PC. Type \
     your PC's Tailscale or NordVPN Meshnet address instead.";

/// Turning the switch on while this app runs an Atlas of its own.
pub(crate) const STOP_FIRST: &str = "This computer is running Atlas right now. Stop it first \
     (Settings, More options), then turn this on. A satellite never runs Atlas itself.";

/// What `ensure_backend` says instead of starting anything.
pub(crate) const NOTHING_STARTED: &str = "This computer is a satellite: Atlas runs on your PC, \
     so nothing is started here.";

/// Turning supervision on while this computer is a satellite.
pub(crate) const TURN_OFF_FIRST: &str = "This computer is set up as a satellite of your PC. \
     Turn off \u{201c}Use Atlas on my PC from this computer\u{201d} first.";

/// The PC answered, but the key is the old shared one, not this computer's own.
pub(crate) const SHARED_KEY: &str = "Connected, but with the old shared key, not a key of \
     this computer's own. At your PC run py -3 jarvis_devices.py --add-device \"My laptop\" \
     --kind laptop, and paste the key it prints into Token.";

/// The PC answered as if this computer were the PC itself.
pub(crate) const PC_ITSELF: &str = "Your PC answered as if this computer were the PC itself. \
     Check that Atlas's address is your PC's private-network address.";

/// The PC has no device list at all: an Atlas from before device keys.
pub(crate) const TOO_OLD: &str = "Your PC's Atlas has no device keys yet. Update Atlas on \
     your PC, then make this computer a key of its own.";

/// The PC answered with something this app cannot read.
pub(crate) const UNREADABLE: &str = "Your PC answered, but not in a way this app can read. \
     Update Atlas on your PC.";

/// Is the switch on? Off when the settings file cannot be read.
pub(crate) fn satellite_on(app: &AppHandle) -> bool {
    use tauri_plugin_store::StoreExt;
    app.store(SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get(SATELLITE_KEY))
        .and_then(|value| value.as_bool())
        .unwrap_or(false)
}

/// What is missing for a satellite to reach the PC, or `None` when nothing is.
///
/// `configured` is the address Settings saved (not yet checked); `refused` is
/// the own-networks rule's sentence when that address is refused. Pure, so
/// the cases are tested without a window.
pub(crate) fn address_problem(configured: Option<&str>, refused: Option<&str>) -> Option<String> {
    let Some(base) = configured.map(str::trim).filter(|b| !b.is_empty()) else {
        return Some(NEEDS_ADDRESS.to_string());
    };
    if let Some(why) = refused {
        return Some(why.to_string());
    }
    if base_is_loopback(base) {
        return Some(ADDRESS_IS_HERE.to_string());
    }
    None
}

/// The one sentence for the PC's answer to `GET /api/devices`.
///
/// `you` is `"pc"`, `"shared"` or a device id; the device's row gives the name
/// the owner sees (`shown`, else `name`, else the id) and its kind.
pub(crate) fn check_words(status: u16, body: &str) -> Result<String, String> {
    if let Some(words) = crate::devices::refused_key_words(body) {
        return Err(words.to_string());
    }
    if status == 404 {
        return Err(TOO_OLD.to_string());
    }
    if !(200..300).contains(&status) {
        return Err(backend_refusal(status, body));
    }
    let v: serde_json::Value = serde_json::from_str(body).map_err(|_| UNREADABLE.to_string())?;
    let you = v
        .get("you")
        .and_then(|y| y.as_str())
        .ok_or_else(|| UNREADABLE.to_string())?;
    match you {
        "pc" => return Err(PC_ITSELF.to_string()),
        "shared" => return Ok(SHARED_KEY.to_string()),
        _ => {}
    }
    let row = v
        .get("devices")
        .and_then(|d| d.as_array())
        .and_then(|rows| {
            rows.iter()
                .find(|r| r.get("id").and_then(|i| i.as_str()) == Some(you))
        })
        .ok_or_else(|| UNREADABLE.to_string())?;
    let text = |key: &str| {
        row.get(key)
            .and_then(|s| s.as_str())
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .map(str::to_string)
    };
    let shown = text("shown")
        .or_else(|| text("name"))
        .unwrap_or_else(|| you.to_string());
    Ok(match text("kind").as_deref() {
        Some("laptop") => {
            format!("Connected to Atlas on your PC as \u{201c}{shown}\u{201d}, a laptop.")
        }
        Some("tablet") => {
            format!("Connected to Atlas on your PC as \u{201c}{shown}\u{201d}, a tablet.")
        }
        Some("phone") => format!(
            "Connected to Atlas on your PC, but with \u{201c}{shown}\u{201d}'s phone key. Make \
             this computer a key of its own with --kind laptop."
        ),
        _ => format!("Connected to Atlas on your PC as \u{201c}{shown}\u{201d}."),
    })
}

/// Is the switch on, which address is saved, and what is missing.
#[tauri::command]
pub fn satellite_status(app: AppHandle) -> serde_json::Value {
    let configured = configured_base(&app);
    let refused = base_problem(&app);
    serde_json::json!({
        "on": satellite_on(&app),
        "base": configured,
        "problem": address_problem(configured.as_deref(), refused.as_deref()),
    })
}

/// Turns satellite mode on or off.
///
/// ON also switches off supervision, so this computer never starts Atlas, and
/// is refused while this app runs an Atlas it started. OFF only clears the
/// switch: it does not turn supervision back on (that keeps its own Windows
/// Hello step, in `sidecar::set_supervision`).
#[tauri::command]
pub fn set_satellite(app: AppHandle, on: bool) -> Result<serde_json::Value, String> {
    use tauri_plugin_store::StoreExt;
    if on && crate::sidecar::running_one(&app) {
        return Err(STOP_FIRST.to_string());
    }
    let store = app
        .store(SETTINGS_STORE)
        .map_err(|e| format!("settings unavailable: {e}"))?;
    store.set(SATELLITE_KEY, serde_json::json!(on));
    if on {
        store.set(crate::sidecar::SUPERVISE_KEY, serde_json::json!(false));
    }
    store
        .save()
        .map_err(|e| format!("unable to save settings: {e}"))?;
    // The stream should look again at once rather than sit out its backoff.
    crate::stream::kick(&app);
    Ok(satellite_status(app))
}

/// Asks the PC which device this computer is, in one sentence.
#[tauri::command]
pub async fn satellite_check(app: AppHandle) -> Result<String, String> {
    let configured = configured_base(&app);
    let refused = base_problem(&app);
    if let Some(problem) = address_problem(configured.as_deref(), refused.as_deref()) {
        return Err(problem);
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(CHECK_TIMEOUT))?
        .get(format!("{base}{DEVICES_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    check_words(status, &body)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_satellite_needs_an_address_and_it_cannot_be_this_computer() {
        assert_eq!(address_problem(None, None).as_deref(), Some(NEEDS_ADDRESS));
        assert_eq!(
            address_problem(Some("  "), None).as_deref(),
            Some(NEEDS_ADDRESS)
        );
        for here in [
            "http://127.0.0.1:4719",
            "http://localhost:4719",
            "http://[::1]:4719",
        ] {
            assert_eq!(
                address_problem(Some(here), None).as_deref(),
                Some(ADDRESS_IS_HERE),
                "{here}"
            );
        }
        assert_eq!(address_problem(Some("http://100.101.2.3:4719"), None), None);
        assert_eq!(
            address_problem(Some("http://my-pc.tail1234.ts.net:4719"), None),
            None
        );
        assert_eq!(address_problem(Some("http://my-pc.nord:4719"), None), None);
    }

    #[test]
    fn a_refused_address_says_the_own_networks_sentence() {
        let why = "not on your own networks";
        assert_eq!(
            address_problem(Some("http://example.com:4719"), Some(why)).as_deref(),
            Some(why)
        );
    }

    fn list(you: &str, kind: &str) -> String {
        serde_json::json!({
            "you": you,
            "devices": [
                {"id": "pc", "name": "This PC", "kind": "pc"},
                {"id": "d1", "name": "Pixel 9", "shown": "Pixel 9", "kind": "phone"},
                {"id": "d2", "name": "My laptop", "shown": "Work laptop", "kind": kind},
            ]
        })
        .to_string()
    }

    #[test]
    fn the_check_names_the_device_by_the_name_the_owner_sees() {
        let words = check_words(200, &list("d2", "laptop")).unwrap();
        assert_eq!(
            words,
            "Connected to Atlas on your PC as \u{201c}Work laptop\u{201d}, a laptop."
        );
        let tablet = check_words(200, &list("d2", "tablet")).unwrap();
        assert!(tablet.ends_with("a tablet."), "{tablet}");
    }

    #[test]
    fn a_borrowed_phone_key_or_the_shared_key_says_to_make_one_of_its_own() {
        let phone = check_words(200, &list("d1", "laptop")).unwrap();
        assert!(
            phone.contains("phone key") && phone.contains("--kind laptop"),
            "{phone}"
        );
        assert_eq!(
            check_words(200, &list("shared", "laptop")).unwrap(),
            SHARED_KEY
        );
        assert!(SHARED_KEY.contains("--add-device") && SHARED_KEY.contains("--kind laptop"));
    }

    #[test]
    fn the_pc_answering_as_itself_or_garbage_is_an_error() {
        assert_eq!(
            check_words(200, &list("pc", "laptop")).unwrap_err(),
            PC_ITSELF
        );
        assert_eq!(check_words(200, "not json").unwrap_err(), UNREADABLE);
        assert_eq!(check_words(404, "").unwrap_err(), TOO_OLD);
        assert_eq!(
            check_words(200, r#"{"devices": []}"#).unwrap_err(),
            UNREADABLE
        );
        assert_eq!(
            check_words(200, r#"{"you": "d9", "devices": []}"#).unwrap_err(),
            UNREADABLE
        );
    }

    #[test]
    fn a_removed_key_says_the_devices_own_words() {
        let body = r#"{"error": "bad or missing X-Jarvis-Token", "key": "device_removed"}"#;
        assert_eq!(
            check_words(401, body).unwrap_err(),
            crate::devices::KEY_REMOVED
        );
    }

    #[test]
    fn no_sentence_names_the_old_assistant_name() {
        for words in [
            NEEDS_ADDRESS,
            ADDRESS_IS_HERE,
            STOP_FIRST,
            NOTHING_STARTED,
            TURN_OFF_FIRST,
            SHARED_KEY,
            PC_ITSELF,
            UNREADABLE,
        ] {
            assert!(!words.contains("Jarvis"), "{words}");
        }
    }
}
