//! Quote notifications (2026-12-12; backend `jarvis_quotes.py`, docs/JARVIS-API.md
//! "Quote notifications"): the Settings card. The owner keeps a long list of quotes
//! and wants one at a time on his phone, at the times HE chooses.
//!
//! * [`get_quotes`] - `GET /api/quotes`: on or off, how often, how many quotes,
//!   today's times. A read.
//! * [`get_quote_favorites`] - `GET /api/quotes/favorites`. A read.
//! * [`quotes_change`] - ONE write, to one of five fixed routes named by `action`
//!   (`plan`, `import`, `next`, `favorite`, `clear`). The window cannot name any
//!   other path: [`write_path`] is the whole allow-list.
//!
//! None of these raise an approval card, and none is needed: a quote changes
//! nothing Atlas can do. The PC refuses to turn quotes on before a frequency is
//! chosen (`needs_plan`), so this window never picks one for the owner.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const QUOTES_PATH: &str = "/api/quotes";

/// What a backend without `jarvis_quotes.py`'s routes is told.
pub(crate) const QUOTES_MISSING: &str =
    "Your PC's Atlas does not have quote notifications yet - update the backend on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

const READ_TIMEOUT: Duration = Duration::from_secs(15);
/// An import of a long list can take a moment on the PC.
const WRITE_TIMEOUT: Duration = Duration::from_secs(60);

/// The one route each write action may reach. Anything else is refused here.
pub(crate) fn write_path(action: &str) -> Option<&'static str> {
    match action {
        "plan" => Some("/api/quotes/plan"),
        "import" => Some("/api/quotes/import"),
        "next" => Some("/api/quotes/next"),
        "favorite" => Some("/api/quotes/favorite"),
        "clear" => Some("/api/quotes/clear"),
        _ => None,
    }
}

fn parsed(body: &str) -> Option<serde_json::Value> {
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object())
}

/// A read's answer: the PC's body when it carries `key`, a plain "not yet" for a
/// PC without the route, otherwise the PC's refusal.
pub(crate) fn read_answer(status: u16, body: &str, key: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return parsed(body)
            .filter(|v| v.get(key).is_some())
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": QUOTES_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// A write's answer. A 400 the PC explains (`{"ok": false, "error", "needs_plan"?}`)
/// is passed back as an answer, so the page can open the "how often?" choice.
pub(crate) fn write_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if let Some(v) = parsed(body) {
        let success = (200..300).contains(&status);
        let explained = v.get("ok").and_then(|o| o.as_bool()) == Some(false)
            && v.get("error").is_some_and(|e| e.is_string());
        if success || explained {
            return Ok(v);
        }
    }
    if (200..300).contains(&status) {
        return Err(UNREADABLE.to_string());
    }
    if status == 404 {
        return Err(QUOTES_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

async fn read(app: &AppHandle, path: &str, key: &str) -> Result<serde_json::Value, String> {
    let base = jarvis_base(app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{path}"))
        .headers(jarvis_headers(app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    read_answer(status, &body, key)
}

/// Where quotes stand: `GET /api/quotes`. A read.
#[tauri::command]
pub async fn get_quotes(app: AppHandle) -> Result<serde_json::Value, String> {
    read(&app, QUOTES_PATH, "enabled").await
}

/// The favourites: `GET /api/quotes/favorites`. A read.
#[tauri::command]
pub async fn get_quote_favorites(app: AppHandle) -> Result<serde_json::Value, String> {
    read(&app, "/api/quotes/favorites", "favorites").await
}

/// ONE write to one of the five fixed routes. `body` is the JSON the route takes.
#[tauri::command]
pub async fn quotes_change(
    app: AppHandle,
    action: String,
    body: serde_json::Value,
) -> Result<serde_json::Value, String> {
    let path =
        write_path(&action).ok_or_else(|| "Not changed: unknown quote action.".to_string())?;
    if !body.is_object() {
        return Err("Not changed: the request was not readable.".to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(WRITE_TIMEOUT))?
        .post(format!("{base}{path}"))
        .headers(jarvis_headers(&app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    write_answer(status, &text)
}

#[cfg(test)]
mod tests {
    use super::{read_answer, write_answer, write_path, QUOTES_MISSING, QUOTES_PATH};

    #[test]
    fn only_the_five_routes_can_be_written() {
        assert_eq!(write_path("plan"), Some("/api/quotes/plan"));
        assert_eq!(write_path("clear"), Some("/api/quotes/clear"));
        assert_eq!(write_path("../config"), None);
        assert_eq!(write_path(""), None);
        assert_eq!(QUOTES_PATH, "/api/quotes");
    }

    #[test]
    fn a_missing_module_is_said_in_words() {
        let got = read_answer(404, "{}", "enabled").unwrap();
        assert_eq!(got["available"], false);
        assert_eq!(got["why"], QUOTES_MISSING);
        assert_eq!(write_answer(404, "").unwrap_err(), QUOTES_MISSING);
    }

    #[test]
    fn a_refusal_that_asks_for_a_plan_comes_back_as_an_answer() {
        let body = r#"{"ok": false, "needs_plan": true, "error": "Choose how often first."}"#;
        let got = write_answer(400, body).unwrap();
        assert_eq!(got["needs_plan"], true);
        assert!(read_answer(200, r#"{"ok": true}"#, "enabled").is_err());
        assert!(write_answer(200, "not json").is_err());
    }
}
