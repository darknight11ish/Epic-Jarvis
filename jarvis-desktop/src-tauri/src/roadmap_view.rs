//! The Roadmap (2026-12-16, the owner's ask: ideas and work in progress kept in
//! the repository, readable inside Atlas with pictures, links and documents).
//! Two READS and nothing else: `GET /api/roadmap` and `GET /api/roadmap/file`
//! (`jarvis_roadmap.py`). Changes are made by chat, each behind its own card.

use std::time::Duration;

use tauri::AppHandle;

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

pub(crate) const ROADMAP_PATH: &str = "/api/roadmap";
pub(crate) const ROADMAP_FILE_PATH: &str = "/api/roadmap/file";
pub(crate) const STATUS_PATH: &str = "/api/roadmap/status";

/// What a backend without `jarvis_roadmap.py` is told.
pub(crate) const ROADMAP_MISSING: &str =
    "Your PC's Atlas has no roadmap yet - update Atlas on the PC.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update Atlas.";

const READ_TIMEOUT: Duration = Duration::from_secs(20);

/// The list: the PC's own body once it carries `ideas`.
pub(crate) fn view_roadmap(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("ideas").is_some_and(|s| s.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "ok": false, "ideas": [], "error": ROADMAP_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// The testing record: the PC's own body once it carries `rows`.
pub(crate) fn view_status(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("rows").is_some_and(|s| s.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 {
        return Ok(serde_json::json!({ "ok": false, "rows": [], "error": ROADMAP_MISSING }));
    }
    Err(backend_refusal(status, body))
}

/// One attachment's names, refused here before any call when they are not the
/// plain names the PC serves.
pub(crate) fn file_query(slug: &str, name: &str) -> Result<[(&'static str, String); 2], String> {
    let slug_ok = !slug.is_empty()
        && slug.len() <= 80
        && slug
            .chars()
            .all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == '-');
    let name_ok = !name.is_empty()
        && name.len() <= 120
        && !name.contains("..")
        && name
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || "._ -".contains(c));
    if !slug_ok || !name_ok {
        return Err("There is no such file.".to_string());
    }
    Ok([("slug", slug.to_string()), ("name", name.to_string())])
}

/// Every idea, by status. A read.
#[tauri::command]
pub async fn get_roadmap(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{ROADMAP_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_roadmap(status, &body)
}

/// What is built and tested: every feature and tool. A read.
#[tauri::command]
pub async fn get_testing_status(app: AppHandle) -> Result<serde_json::Value, String> {
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{STATUS_PATH}"))
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    view_status(status, &body)
}

/// One picture or document of one idea. A read.
#[tauri::command]
pub async fn get_roadmap_file(
    app: AppHandle,
    slug: String,
    name: String,
) -> Result<serde_json::Value, String> {
    let query = file_query(&slug, &name)?;
    let base = jarvis_base(&app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{ROADMAP_FILE_PATH}"))
        .query(&query)
        .headers(jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    if !(200..300).contains(&status) {
        return Err(backend_refusal(status, &body));
    }
    serde_json::from_str(&body).map_err(|_| UNREADABLE.to_string())
}

#[cfg(test)]
mod tests {
    use super::{file_query, view_roadmap, view_status, ROADMAP_MISSING};

    #[test]
    fn the_list_is_passed_on_and_a_missing_module_is_said_in_words() {
        let got = view_roadmap(200, r#"{"ok": true, "ideas": []}"#).unwrap();
        assert_eq!(got["ok"], true);
        assert_eq!(view_roadmap(404, "{}").unwrap()["error"], ROADMAP_MISSING);
        assert!(view_roadmap(200, r#"{"ok": true}"#).is_err());
    }

    #[test]
    fn the_testing_record_needs_rows() {
        assert!(view_status(200, r#"{"ok": true, "rows": []}"#).is_ok());
        assert!(view_status(200, r#"{"ok": true}"#).is_err());
        assert_eq!(view_status(404, "{}").unwrap()["error"], ROADMAP_MISSING);
    }

    #[test]
    fn only_plain_names_reach_the_pc() {
        assert!(file_query("price-tracking", "shot 1.png").is_ok());
        assert!(file_query("../x", "a.png").is_err());
        assert!(file_query("x", "../a.png").is_err());
        assert!(file_query("x", "a/b.png").is_err());
    }
}
