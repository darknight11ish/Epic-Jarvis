//! Default apps on this PC (`backend/jarvis_default_apps.py`, JARVIS-API
//! "Default apps and directions").
//!
//! Two narrow commands, Settings window only, each with ONE route:
//!
//! * [`get_default_apps`] - `GET /api/default-apps`: the setting (ask Windows
//!   each time, or keep a list), the list and the owner's exceptions. A read.
//! * [`change_default_apps`] - `POST /api/default-apps`: one of five fixed
//!   changes. Keeping a list raises the PC's one approval card before anything
//!   is looked up; the rest are instant. Held on a stale link (rule 4).

use std::time::Duration;

use tauri::{AppHandle, Manager};

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const DEFAULT_APPS_PATH: &str = "/api/default-apps";

const READ_TIMEOUT: Duration = Duration::from_secs(15);
/// "keep" waits on the PC's approval card.
const CARD_TIMEOUT: Duration = Duration::from_secs(15 * 60);

const MISSING: &str = "This PC's Atlas does not have the default apps list yet. Update the \
     backend by running apply-patches.ps1, then try again.";
const STALE: &str = "The connection to Atlas is catching up, so nothing can be changed \
                     until it does.";

/// The body of one change. Only the five things the PC takes, and for
/// forgetting an exception, one of the six kinds of app.
pub(crate) fn change_body(what: &str, category: &str) -> Result<serde_json::Value, String> {
    let bad = || "That is not a change this app can send.".to_string();
    match what {
        "keep" | "refresh" | "ask" | "delete" => Ok(serde_json::json!({ "do": what })),
        "forget_exception" => {
            if !matches!(
                category,
                "maps" | "browser" | "email" | "music" | "texting" | "calendar"
            ) {
                return Err(bad());
            }
            Ok(serde_json::json!({ "do": what, "category": category }))
        }
        _ => Err(bad()),
    }
}

/// A 2xx or 409 object is passed on (a 409 carries the PC's own sentence and
/// the current view); anything else is a plain refusal.
pub(crate) fn answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) || status == 409 {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.is_object())
            .ok_or_else(|| "Atlas answered, but not in a way this app can read.".to_string());
    }
    if status == 404 {
        return Err(MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

/// `GET /api/default-apps`.
#[tauri::command]
pub async fn get_default_apps(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{DEFAULT_APPS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    answer(status, &text)
}

/// `POST /api/default-apps` - one change.
#[tauri::command]
pub async fn change_default_apps(
    app: AppHandle,
    what: String,
    category: String,
) -> Result<serde_json::Value, String> {
    let body = change_body(&what, &category)?;
    if app.state::<crate::stream::StreamState>().link().stale {
        return Err(STALE.to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(CARD_TIMEOUT))?
        .post(format!("{base}{DEFAULT_APPS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    answer(status, &text)
}

#[cfg(test)]
mod tests {
    use super::{answer, change_body, DEFAULT_APPS_PATH};

    #[test]
    fn the_route_is_the_agreed_one() {
        assert_eq!(DEFAULT_APPS_PATH, "/api/default-apps");
    }

    #[test]
    fn only_the_five_changes_are_sent() {
        assert_eq!(
            change_body("keep", "").unwrap(),
            serde_json::json!({ "do": "keep" })
        );
        assert_eq!(
            change_body("forget_exception", "maps").unwrap(),
            serde_json::json!({ "do": "forget_exception", "category": "maps" })
        );
        assert!(change_body("forget_exception", "cloud").is_err());
        assert!(change_body("scan", "").is_err());
    }

    #[test]
    fn a_refused_card_still_paints_the_view() {
        let got = answer(409, r#"{"ok": false, "error": "That was not approved."}"#).unwrap();
        assert_eq!(got["ok"], false);
        assert!(answer(200, "[]").is_err());
    }
}
