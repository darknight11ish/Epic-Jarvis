//! Settings -> "Free up space" (the owner approved the mock-up on 2026-12-29;
//! backend/jarvis_storage_health.py, JARVIS-API.md section 184.8).
//!
//! Two commands, settings window only (permissions/surfaces.toml,
//! `settings-surface`):
//!
//! * [`get_storage_plan`] - `GET /api/storage/cleanup/plan?categories=<all>`,
//!   a dry run that writes nothing, cut down here to a count and a size per
//!   category. The page never sees a file path. A read, never held.
//! * [`clear_storage`] - `POST /api/storage/cleanup {"categories"}` with only
//!   the categories the owner ticked. The PC raises ONE approval card naming
//!   every file; nothing is deleted or moved without a yes there. Held on a
//!   stale link.

use std::time::Duration;

use tauri::{AppHandle, Manager};

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

const PLAN_PATH: &str = "/api/storage/cleanup/plan";
const APPLY_PATH: &str = "/api/storage/cleanup";

/// The PC's seven categories, in the order the panel lists them. Anything else
/// is refused here before it is sent.
pub(crate) const CATEGORIES: [&str; 7] = [
    "temp_files",
    "pycache",
    "logs",
    "old_deploy_snapshots",
    "set_aside",
    "old_update_backups",
    "duplicate_call_audio",
];

pub(crate) const STORAGE_MISSING: &str =
    "Your PC's Atlas cannot clear space yet - run apply-patches.ps1 on this PC.";

const STALE: &str = "The connection to Atlas is catching up, so nothing can be sent until it does.";
const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

/// Looking at every file can take a while on a slow disk.
const PLAN_TIMEOUT: Duration = Duration::from_secs(90);
const APPLY_TIMEOUT: Duration = Duration::from_secs(90);

/// The categories to send: the ticked ones, known names only, no repeats.
pub(crate) fn chosen(categories: &[String]) -> Result<Vec<String>, String> {
    let mut out: Vec<String> = Vec::new();
    for name in categories {
        if !CATEGORIES.contains(&name.as_str()) {
            return Err("That is not something Atlas can clear.".to_string());
        }
        if !out.contains(name) {
            out.push(name.clone());
        }
    }
    if out.is_empty() {
        return Err("Tick at least one thing to clear.".to_string());
    }
    Ok(out)
}

fn missing(status: u16, body: &str) -> bool {
    status == 404
        || (status == 503
            && serde_json::from_str::<serde_json::Value>(body)
                .ok()
                .and_then(|v| v.get("available").and_then(|a| a.as_bool()))
                == Some(false))
}

/// The dry run cut down to `{ok, rows: {category: {count, bytes}}}`. No paths.
pub(crate) fn summarise(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if missing(status, body) {
        return Ok(serde_json::json!({ "available": false, "why": STORAGE_MISSING }));
    }
    if !(200..300).contains(&status) {
        return Err(backend_refusal(status, body));
    }
    let value: serde_json::Value =
        serde_json::from_str(body).map_err(|_| UNREADABLE.to_string())?;
    let items = value
        .get("items")
        .and_then(|v| v.as_array())
        .ok_or_else(|| UNREADABLE.to_string())?;
    let mut rows = serde_json::Map::new();
    for name in CATEGORIES {
        let mine = items
            .iter()
            .filter(|i| i.get("category").and_then(|c| c.as_str()) == Some(name));
        let (mut count, mut bytes) = (0u64, 0u64);
        for item in mine {
            count += 1;
            bytes = bytes.saturating_add(item.get("bytes").and_then(|b| b.as_u64()).unwrap_or(0));
        }
        rows.insert(
            name.to_string(),
            serde_json::json!({ "count": count, "bytes": bytes }),
        );
    }
    Ok(serde_json::json!({ "available": true, "rows": rows }))
}

/// The POST's answer: the PC's own body on 2xx (202 a card is up, 200 nothing
/// to clear), [`STORAGE_MISSING`] without the route, else the PC's sentence.
pub(crate) fn apply_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.is_object())
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if missing(status, body) {
        return Err(STORAGE_MISSING.to_string());
    }
    Err(backend_refusal(status, body))
}

fn stale(app: &AppHandle) -> bool {
    app.state::<crate::stream::StreamState>().link().stale
}

#[tauri::command]
pub async fn get_storage_plan(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(PLAN_TIMEOUT))?
        .get(format!(
            "{base}{PLAN_PATH}?categories={}",
            CATEGORIES.join(",")
        ))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    summarise(status, &body)
}

#[tauri::command]
pub async fn clear_storage(
    app: AppHandle,
    categories: Vec<String>,
) -> Result<serde_json::Value, String> {
    let categories = chosen(&categories)?;
    if stale(&app) {
        return Err(STALE.to_string());
    }
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(APPLY_TIMEOUT))?
        .post(format!("{base}{APPLY_PATH}"))
        .headers(jarvis_headers(&app)?)
        .json(&serde_json::json!({ "categories": categories }))
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    apply_answer(status, &body)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_known_ticked_categories_are_sent() {
        let got = chosen(&["pycache".into(), "temp_files".into(), "pycache".into()]).unwrap();
        assert_eq!(got, vec!["pycache".to_string(), "temp_files".to_string()]);
        assert!(chosen(&[]).is_err());
        assert!(chosen(&["downloads".into()]).is_err());
    }

    #[test]
    fn the_summary_has_sizes_and_never_a_path() {
        let body = r#"{"items":[
            {"category":"pycache","bytes":10,"path":"C:\\secret"},
            {"category":"pycache","bytes":5,"path":"C:\\b"},
            {"category":"logs","bytes":7,"path":"C:\\c"}]}"#;
        let out = summarise(200, body).unwrap();
        assert_eq!(out["rows"]["pycache"]["bytes"], 15);
        assert_eq!(out["rows"]["pycache"]["count"], 2);
        assert_eq!(out["rows"]["logs"]["count"], 1);
        assert_eq!(out["rows"]["temp_files"]["count"], 0);
        assert!(!out.to_string().contains("secret"));
    }

    #[test]
    fn an_old_pc_is_said_plainly() {
        let out = summarise(404, "{}").unwrap();
        assert_eq!(out["available"], false);
        assert_eq!(apply_answer(404, "{}").unwrap_err(), STORAGE_MISSING);
    }
}
