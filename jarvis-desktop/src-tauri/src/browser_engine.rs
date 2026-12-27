//! The headless browser (Obscura) setting, for Settings (the owner's decision
//! of 2026-09-29; backend/jarvis_browser_engine.py and jarvis_obscura.py;
//! JARVIS-API section 97).
//!
//! ONE command, `browser_engine`, Settings only:
//!  * "read"  - the setting: on or off, which browser Jarvis uses by default,
//!    the install status, and the one PowerShell line that downloads one named
//!    release of Obscura and prints its checksums (it does not run it). A read.
//!  * "on"    - asks for the headless browser to be turned on. That raises ONE
//!    approval card on this PC and changes nothing until a person says yes;
//!    held on a stale link (rule 4).
//!  * "off"   - at once, and never held. It also stops the program.
//!  * "mode"  - which browser Jarvis picks by default: "auto", "visible" or
//!    "headless". At once, no card (it only chooses between two browsers
//!    that each still ask on every plan).
//!
//! The same command also carries the ad blocker's switch for Atlas's visible
//! browser (backend/jarvis_adblock.py, 2026-12-27), which shares this route:
//!  * "adblock_on" / "adblock_off" - block ads and trackers, or stop. At once,
//!    no card: it changes only what the browser loads, never what Atlas may do.
//!  * "site"    - one website's own switch (`block` true or false, or left out
//!    to forget the website). Turning blocking OFF is held on a stale link.
//!
//! THIS APP NEVER RUNS A BROWSER FOR IT. Obscura runs on the PC's backend, and
//! every page it opens, click and box it fills is still its own plan card in
//! the Jarvis bar, exactly as for the visible browser. Nothing from a web page
//! passes through here: only a switch position, a mode and fixed words.

use std::time::Duration;

use tauri::AppHandle;

use crate::look;

/// The verbs `browser_engine` takes.
pub(crate) const ACTIONS: &[&str] = &[
    "read",
    "on",
    "off",
    "mode",
    "adblock_on",
    "adblock_off",
    "site",
];
/// The modes Jarvis's default can be. Must match `MODES` in
/// backend/jarvis_browser_engine.py.
pub(crate) const MODES: &[&str] = &["auto", "visible", "headless"];

pub(crate) const MISSING: &str = "This PC's Jarvis is missing this feature. In PowerShell on the \
     PC, in the Jarvis folder, run: .\\scripts\\apply-patches.ps1 . Then restart Jarvis.";
const STALE_HELD: &str = "The connection to Jarvis is catching up, so this change is held until \
     it does - try again in a moment.";
const WRITE_TIMEOUT: Duration = Duration::from_secs(10);
const PATH: &str = "/api/browser/engine";

/// A website the owner typed: no spaces, a dot, and not absurdly long. The PC
/// works out which site it is and refuses what is not one.
fn website(site: Option<&str>) -> Result<&str, String> {
    let site = site.unwrap_or("").trim();
    if site.len() > 200 || !site.contains('.') || site.chars().any(char::is_whitespace) {
        return Err("Type one website, like example.com.".to_string());
    }
    Ok(site)
}

/// The body of one verb, or why it is not one. Only a switch position, one
/// of the three mode names or one website goes in - nothing else.
pub(crate) fn body(
    action: &str,
    mode: Option<&str>,
    site: Option<&str>,
    block: Option<bool>,
) -> Result<serde_json::Value, String> {
    if !ACTIONS.contains(&action) {
        return Err(format!("The windowless browser setting cannot {action:?}"));
    }
    Ok(match action {
        "on" => serde_json::json!({ "obscura": true }),
        "off" => serde_json::json!({ "obscura": false }),
        "mode" => {
            let mode = mode.unwrap_or("");
            if !MODES.contains(&mode) {
                return Err(
                    "Choose Automatic, Always the visible browser or The windowless browser."
                        .to_string(),
                );
            }
            serde_json::json!({ "mode": mode })
        }
        "adblock_on" => serde_json::json!({ "adblock": { "on": true } }),
        "adblock_off" => serde_json::json!({ "adblock": { "on": false } }),
        "site" => serde_json::json!({ "adblock": { "site": website(site)?, "block": block } }),
        _ => serde_json::json!({}),
    })
}

/// The headless browser's switch and default, for Settings. "read" gets the
/// setting; "on" raises ONE approval card on this PC and "mode" changes the
/// default at once (both held on a stale link); "off" is at once and never held.
#[tauri::command]
pub async fn browser_engine(
    app: AppHandle,
    action: String,
    mode: Option<String>,
    site: Option<String>,
    block: Option<bool>,
) -> Result<serde_json::Value, String> {
    let body = body(&action, mode.as_deref(), site.as_deref(), block)?;
    let loosens =
        action == "on" || action == "mode" || action == "adblock_off" || block == Some(false);
    if loosens && look::stale(&app) {
        return Err(STALE_HELD.to_string());
    }
    let out = if action == "read" {
        look::get(&app, PATH).await
    } else {
        look::post(&app, PATH, body, WRITE_TIMEOUT).await
    };
    // A PC without this route answers 404: say which feature is missing.
    out.map_err(|why| {
        if why == look::MISSING {
            MISSING.to_string()
        } else {
            why
        }
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn the_verbs_carry_only_a_switch_position_or_a_mode() {
        assert_eq!(body("read", None, None, None).unwrap(), json!({}));
        assert_eq!(
            body("on", None, None, None).unwrap(),
            json!({ "obscura": true })
        );
        assert_eq!(
            body("off", None, None, None).unwrap(),
            json!({ "obscura": false })
        );
        assert_eq!(
            body("mode", Some("headless"), None, None).unwrap(),
            json!({ "mode": "headless" })
        );
        for bad in [
            "", "toggle", "enable", "on ", "ON", "install", "download", "proxy",
        ] {
            assert!(body(bad, None, None, None).is_err(), "{bad:?}");
        }
        for verb in ACTIONS {
            if *verb != "mode" && *verb != "site" {
                assert!(body(verb, None, None, None).is_ok(), "{verb}");
            }
        }
    }

    #[test]
    fn the_ad_blocker_takes_a_switch_or_one_website() {
        assert_eq!(
            body("adblock_off", None, None, None).unwrap(),
            json!({ "adblock": { "on": false } })
        );
        assert_eq!(
            body("site", None, Some(" example.com "), Some(false)).unwrap(),
            json!({ "adblock": { "site": "example.com", "block": false } })
        );
        assert_eq!(
            body("site", None, Some("example.com"), None).unwrap(),
            json!({ "adblock": { "site": "example.com", "block": null } })
        );
        for bad in [None, Some(""), Some("nodot"), Some("two words.com")] {
            assert!(body("site", None, bad, Some(true)).is_err(), "{bad:?}");
        }
    }

    #[test]
    fn only_the_three_modes_are_taken() {
        for good in MODES {
            assert!(body("mode", Some(good), None, None).is_ok(), "{good}");
        }
        for bad in ["", "Auto", "stealth", "headless ", "proxy", "auto,visible"] {
            assert!(body("mode", Some(bad), None, None).is_err(), "{bad:?}");
        }
        assert!(body("mode", None, None, None).is_err());
    }
}
