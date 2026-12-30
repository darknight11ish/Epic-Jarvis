//! "How Atlas is doing" - how fast and how often Atlas answered, over time
//! (the owner's ask of 2026-12-30; JARVIS-API.md, `GET /api/speed/trends`).
//!
//! Totals only, from the PC's own speed records: numbers, model names and
//! tool names, never a word of a conversation. Which tools were used is
//! hidden the way the tool history is (brain.rs), here in Rust, so a page
//! script cannot read round it. Nothing is kept by the app.

use tauri::AppHandle;

use super::{guardian, READ_TIMEOUT};
use crate::commands;

/// What the page says for a PC whose backend has no such route yet.
pub(crate) const TRENDS_MISSING: &str =
    "Your PC's Atlas cannot show these numbers yet - run apply-patches.ps1 on the PC to update it.";

/// What the by-tool table says while the private lists are hidden.
pub(crate) const TOOLS_HIDDEN: &str =
    "Turn off Hide memory lists and chat history to see the tools.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. \
     Update the backend by running apply-patches.ps1.";

/// The query: a range of 1 to 366 days, and the two filters only when set.
pub(crate) fn trends_query(
    days: u32,
    model: Option<&str>,
    tools: Option<&str>,
) -> Vec<(&'static str, String)> {
    let mut query = vec![("days", days.clamp(1, 366).to_string())];
    if let Some(model) = model.map(str::trim).filter(|m| !m.is_empty()) {
        query.push(("model", model.to_string()));
    }
    if let Some(tools @ ("with" | "without")) = tools {
        query.push(("tools", tools.to_string()));
    }
    query
}

/// [`brain_speed_trends`]'s reading of the answer: the totals, or
/// `{"available": false, "why": TRENDS_MISSING}` for an older PC, or the
/// backend's own sentence.
pub(crate) fn trends_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|v| v.get("days").is_some_and(|d| d.is_array()))
            .ok_or_else(|| UNREADABLE.to_string());
    }
    if status == 404 || status == 501 {
        return Ok(serde_json::json!({ "available": false, "why": TRENDS_MISSING }));
    }
    Err(commands::backend_refusal(status, body))
}

/// The answer with the by-tool table taken out.
pub(crate) fn hide_tools(mut answer: serde_json::Value) -> serde_json::Value {
    if let Some(obj) = answer.as_object_mut() {
        if obj.contains_key("tools") {
            obj.insert("tools".into(), serde_json::json!([]));
            obj.insert("tools_hidden".into(), serde_json::json!(TOOLS_HIDDEN));
        }
    }
    answer
}

/// The totals for one range and filter. A read.
#[tauri::command]
pub async fn brain_speed_trends(
    app: AppHandle,
    days: u32,
    model: Option<String>,
    tools: Option<String>,
) -> Result<serde_json::Value, String> {
    let query = trends_query(days, model.as_deref(), tools.as_deref());
    let base = commands::jarvis_base(&app);
    let response = commands::jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}/api/speed/trends"))
        .query(&query)
        .headers(commands::jarvis_headers(&app)?)
        .send()
        .await
        .map_err(|e| commands::backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let body = response.text().await.unwrap_or_default();
    let answer = trends_answer(status, &body)?;
    Ok(if guardian::words_hidden(&app) {
        hide_tools(answer)
    } else {
        answer
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn only_known_filters_are_sent() {
        assert_eq!(
            trends_query(9000, Some("  "), Some("nonsense")),
            vec![("days", "366".to_string())]
        );
        assert_eq!(
            trends_query(30, Some("qwen3:8b"), Some("with")),
            vec![
                ("days", "30".to_string()),
                ("model", "qwen3:8b".to_string()),
                ("tools", "with".to_string())
            ]
        );
    }

    #[test]
    fn the_totals_or_why_not() {
        assert!(trends_answer(200, r#"{"days": []}"#).is_ok());
        assert!(trends_answer(200, r#"{"ok": true}"#).is_err());
        for status in [404, 501] {
            let old = trends_answer(status, r#"{"error": "no such route"}"#).unwrap();
            assert_eq!(old["why"], TRENDS_MISSING);
        }
    }

    #[test]
    fn hidden_takes_the_tool_names_out() {
        let answer = serde_json::json!({"days": [], "tools": [{"tool": "web_search"}]});
        let hidden = hide_tools(answer);
        assert!(!hidden.to_string().contains("web_search"));
        assert_eq!(hidden["tools_hidden"], TOOLS_HIDDEN);
    }
}
