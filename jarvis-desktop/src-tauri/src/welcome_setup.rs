//! The welcome setup, for Settings (JARVIS-API section 275; the PC's module is
//! `backend/jarvis_welcome.py`, whose routes ride on `jarvis_setup.install()`:
//! `GET /api/welcome` and `POST /api/welcome/<verb>`).
//!
//! ONE command, `welcome_setup`, with a fixed list of verbs and no other:
//!
//! * `"read"` - `GET /api/welcome`: where the flow is, the next questions in
//!   the PC's own words, the scan, the plan, the job presets, downloads, tests
//!   and the last check. A read; no stale-link hold.
//! * `"scan"` - `{"allow": true|false}`: the owner's answer to "May Atlas look
//!   at this PC's hardware?". The PC reads nothing without `allow: true`.
//! * `"answers"` - the choices made after the scan. The PC builds a plan and
//!   saves no preset.
//! * `"accept"`, `"download"`, `"test"`, `"lookup"`, `"fix"` - each carries
//!   `confirm: true`, which this command adds only when the page passes the
//!   boolean `true`. `download`, `test` and `lookup` each raise the PC's
//!   EXISTING approval card (download_model, model_test_run, search_the_web)
//!   for every model; nothing here approves one.
//! * `"check"`, `"diagnose"` - reads of what was measured.
//! * `"apply_job"` - the owner's own click on a job preset (the same uncarded,
//!   reversible switch a preset click uses).
//! * `"settings"`, `"restart"`, `"dismiss"` - the welcome choices later, start
//!   again, or "Not now".
//!
//! Every change is held while the event stream is stale (rule 4). Each verb's
//! body is built here from an allow-list of keys, so a page cannot send a field
//! the PC does not expect. Settings only, through `permissions/surfaces.toml`'s
//! `welcome-setup` set; the page holds no token and names no route.

use std::time::Duration;

use tauri::{AppHandle, Manager};

use crate::commands::{
    backend_refusal, backend_unreachable, jarvis_base, jarvis_client, jarvis_headers,
};

/// The PC's route.
#[cfg(test)]
pub(crate) const PATH: &str = "/api/welcome";

/// The verbs this command takes, and the route each one calls. `read` is the
/// only GET. Written out whole so the parity check sees every route.
pub(crate) const ACTIONS: &[(&str, &str)] = &[
    ("read", "/api/welcome"),
    ("scan", "/api/welcome/scan"),
    ("answers", "/api/welcome/answers"),
    ("accept", "/api/welcome/accept"),
    ("download", "/api/welcome/download"),
    ("test", "/api/welcome/test"),
    ("check", "/api/welcome/check"),
    ("lookup", "/api/welcome/lookup"),
    ("diagnose", "/api/welcome/diagnose"),
    ("fix", "/api/welcome/fix"),
    ("apply_job", "/api/welcome/apply-job"),
    ("settings", "/api/welcome/settings"),
    ("restart", "/api/welcome/restart"),
    ("dismiss", "/api/welcome/dismiss"),
];

/// The verbs that carry `confirm: true`.
pub(crate) const CONFIRMED: &[&str] = &["accept", "download", "test", "lookup", "fix"];

/// The verbs that only read and are never held on a stale link.
pub(crate) const READS: &[&str] = &["read", "check", "diagnose"];

/// The keys each verb may send, beside `confirm`.
pub(crate) fn allowed_keys(verb: &str) -> &'static [&'static str] {
    match verb {
        "scan" => &["allow"],
        "answers" => &[
            "uses",
            "priority",
            "keep_loaded",
            "download",
            "limit_gb",
            "testing",
        ],
        "accept" => &["jobs"],
        "download" => &["models"],
        "test" => &["testing", "jobs"],
        "lookup" => &["model"],
        "fix" => &["job", "fix"],
        "apply_job" => &["job"],
        "settings" => &["download", "limit_gb", "testing", "lookup", "keep_loaded"],
        _ => &[],
    }
}

/// The longest id or model name this app will send.
const MAX_TEXT: usize = 200;

const UPDATE_WORDS: &str = "This PC's Atlas does not have the welcome setup yet. \
     In PowerShell on the PC, in the Atlas folder, run: .\\scripts\\apply-patches.ps1 . \
     Then restart Atlas and open this again.";

const READ_TIMEOUT: Duration = Duration::from_secs(20);
/// A scan reads the registry and nvidia-smi; one registry read alone can take
/// ten seconds on a busy PC.
const SCAN_TIMEOUT: Duration = Duration::from_secs(60);
/// A lookup waits for the search card and the search itself.
const LOOKUP_TIMEOUT: Duration = Duration::from_secs(1_200);
const WRITE_TIMEOUT: Duration = Duration::from_secs(30);

fn missing(code: u16, body: &str) -> bool {
    if code == 404 || code == 501 {
        return true;
    }
    code == 503
        && serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .and_then(|v| v.get("available").and_then(|a| a.as_bool()))
            == Some(false)
}

/// The PC's answer, passed on unchanged when it is a 2xx object.
pub(crate) fn answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        return serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .filter(|value| value.is_object())
            .ok_or_else(|| "Atlas answered, but not in a way this app can read.".to_string());
    }
    if missing(status, body) {
        return Err(UPDATE_WORDS.to_string());
    }
    // A 409 from this route is a plain sentence the page shows as it is, such
    // as "scan this PC first" or a model that needs downloading first.
    if status == 409 {
        if let Ok(value) = serde_json::from_str::<serde_json::Value>(body) {
            if value.is_object() {
                return Ok(value);
            }
        }
    }
    Err(backend_refusal(status, body))
}

fn small_value(value: &serde_json::Value) -> bool {
    match value {
        serde_json::Value::String(s) => s.chars().count() <= MAX_TEXT,
        serde_json::Value::Bool(_) | serde_json::Value::Number(_) | serde_json::Value::Null => true,
        serde_json::Value::Array(items) => {
            items.len() <= 20
                && items
                    .iter()
                    .all(|i| i.as_str().is_some_and(|s| s.chars().count() <= MAX_TEXT))
        }
        serde_json::Value::Object(_) => false,
    }
}

/// The body one verb sends: only its allowed keys, only small values, and
/// `confirm: true` only on a confirmed verb when the page passed `true`.
pub(crate) fn body_for(
    verb: &str,
    body: Option<&serde_json::Value>,
    confirm: Option<bool>,
) -> Result<serde_json::Value, String> {
    let given = match body {
        None => serde_json::Map::new(),
        Some(value) => value
            .as_object()
            .cloned()
            .ok_or_else(|| "The welcome setup takes one JSON object.".to_string())?,
    };
    let allowed = allowed_keys(verb);
    let mut out = serde_json::Map::new();
    for (key, value) in given {
        if key == "confirm" {
            continue;
        }
        if !allowed.contains(&key.as_str()) {
            return Err(format!("The welcome setup cannot send {key:?} here."));
        }
        if !small_value(&value) {
            return Err(format!("{key:?} is too long or not a plain value."));
        }
        out.insert(key, value);
    }
    if CONFIRMED.contains(&verb) {
        if confirm != Some(true) {
            return Err("Nothing was changed. This step needs your confirm first.".to_string());
        }
        out.insert("confirm".into(), serde_json::json!(true));
    }
    Ok(serde_json::Value::Object(out))
}

fn route_word(verb: &str) -> Option<&'static str> {
    ACTIONS.iter().find(|(v, _)| *v == verb).map(|(_, w)| *w)
}

fn timeout_for(verb: &str) -> Duration {
    match verb {
        "scan" => SCAN_TIMEOUT,
        "lookup" => LOOKUP_TIMEOUT,
        "read" | "check" | "diagnose" => READ_TIMEOUT,
        _ => WRITE_TIMEOUT,
    }
}

/// The welcome setup's verbs, for Settings. See this module's docstring.
#[tauri::command]
pub async fn welcome_setup(
    app: AppHandle,
    action: String,
    body: Option<serde_json::Value>,
    confirm: Option<bool>,
) -> Result<serde_json::Value, String> {
    let verb = action.as_str();
    let Some(word) = route_word(verb) else {
        return Err(format!(
            "The welcome setup cannot {verb:?}. It can read, scan, answer, accept, \
             download, test, check, look up, diagnose, fix, use a job, change its \
             settings, start again or say not now."
        ));
    };
    let base = jarvis_base(&app);
    if verb == "read" {
        let response = jarvis_client(Some(READ_TIMEOUT))?
            .get(format!("{base}{word}"))
            .headers(jarvis_headers(&app)?)
            .send()
            .await
            .map_err(|e| backend_unreachable(&e, &base))?;
        let status = response.status().as_u16();
        let text = response.text().await.unwrap_or_default();
        return answer(status, &text);
    }
    let payload = body_for(verb, body.as_ref(), confirm)?;
    if !READS.contains(&verb) && app.state::<crate::stream::StreamState>().link().stale {
        return Err(
            "The connection to Atlas is catching up. This waits until it is back.".to_string(),
        );
    }
    let response = jarvis_client(Some(timeout_for(verb)))?
        .post(format!("{base}{word}"))
        .headers(jarvis_headers(&app)?)
        .json(&payload)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    let text = response.text().await.unwrap_or_default();
    answer(status, &text)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn the_verbs_match_the_pc_routes_and_no_others() {
        for (verb, path) in ACTIONS {
            assert!(path.starts_with(PATH), "{verb} calls {path}");
        }
        assert_eq!(route_word("read"), Some(PATH));
        assert_eq!(route_word("apply_job"), Some("/api/welcome/apply-job"));
        assert!(route_word("approve").is_none());
        assert!(route_word("approve_all").is_none());
    }

    #[test]
    fn a_confirmed_step_needs_the_boolean_true() {
        assert!(body_for("download", Some(&json!({})), None).is_err());
        assert!(body_for("download", Some(&json!({})), Some(false)).is_err());
        let body = body_for(
            "download",
            Some(&json!({"models": ["qwen3.5:9b"]})),
            Some(true),
        )
        .expect("body");
        assert_eq!(body, json!({"models": ["qwen3.5:9b"], "confirm": true}));
    }

    #[test]
    fn a_page_cannot_smuggle_confirm_or_an_unknown_key() {
        let body = body_for(
            "answers",
            Some(&json!({"uses": ["coding"], "confirm": true})),
            None,
        )
        .expect("body");
        assert_eq!(body, json!({"uses": ["coding"]}));
        assert!(body_for("answers", Some(&json!({"token": "x"})), None).is_err());
        assert!(body_for("scan", Some(&json!({"allow": {"nested": 1}})), None).is_err());
    }

    #[test]
    fn a_read_sends_nothing_and_reads_are_never_held() {
        assert_eq!(body_for("check", None, None).expect("body"), json!({}));
        for verb in READS {
            assert!(!CONFIRMED.contains(verb));
        }
    }

    #[test]
    fn a_409_sentence_is_shown_not_turned_into_an_error() {
        let got = answer(409, r#"{"ok": false, "needs_download": true}"#).expect("ok");
        assert_eq!(got["needs_download"], json!(true));
        assert!(answer(404, "").unwrap_err().contains("apply-patches.ps1"));
    }
}
