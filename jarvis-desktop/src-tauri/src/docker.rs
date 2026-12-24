//! Settings -> Docker: the containers Jarvis itself uses on this PC
//! (backend/jarvis_docker.py; docs/DOCKER-INTEGRATION-DESIGN.md).
//!
//! ONE command, `docker_containers`, Settings only:
//!  * "read"     - the list, each state and the PC's own words. Never held.
//!  * "set"      - start or stop one service. Held on a stale link, both ways
//!    (rule 4: no exception because it is only a container). A start raises
//!    ONE approval card on the PC.
//!  * "auto_on"  - "Start web search by itself": ONE card, held on a stale link.
//!  * "auto_off" - at once, never held: it only makes Jarvis do less.
//!
//! Nothing here runs `docker`. Every refusal (not Jarvis's container, a missing
//! image, a port beyond this PC, a privileged one) is the backend's.
use std::time::Duration;

use tauri::AppHandle;

use crate::look;

/// The two things a service can be told.
pub(crate) const RUNS: &[&str] = &["start", "stop"];

const STALE_HELD: &str = "The connection to Jarvis is catching up, so this is held until it \
     does - try again in a moment.";
const WRITE_TIMEOUT: Duration = Duration::from_secs(30);
const LIST_PATH: &str = "/api/docker/containers";
const SERVICE_PATH: &str = "/api/docker/service";

/// The POST body of one verb, `None` for the read, or why it is not a verb.
pub(crate) fn body(
    action: &str,
    service: Option<&str>,
    run: Option<&str>,
) -> Result<Option<serde_json::Value>, String> {
    match action {
        "read" => Ok(None),
        "auto_on" | "auto_off" => Ok(Some(serde_json::json!({ "action": action }))),
        "set" => {
            let service = service.unwrap_or("");
            let run = run.unwrap_or("");
            let plain = !service.is_empty()
                && service
                    .chars()
                    .all(|c| c.is_ascii_alphanumeric() || c == '_');
            if !plain || !RUNS.contains(&run) {
                return Err("Choose a service and Start or Stop.".to_string());
            }
            Ok(Some(
                serde_json::json!({ "service": service, "action": run }),
            ))
        }
        _ => Err(format!("Docker settings cannot {action:?}")),
    }
}

/// Whether this verb waits for a fresh link.
pub(crate) fn held_when_stale(action: &str) -> bool {
    matches!(action, "set" | "auto_on")
}

#[tauri::command]
pub async fn docker_containers(
    app: AppHandle,
    action: String,
    service: Option<String>,
    run: Option<String>,
) -> Result<serde_json::Value, String> {
    let body = body(&action, service.as_deref(), run.as_deref())?;
    if held_when_stale(&action) && look::stale(&app) {
        return Err(STALE_HELD.to_string());
    }
    let out = match body {
        None => look::get(&app, LIST_PATH).await,
        Some(body) => look::post(&app, SERVICE_PATH, body, WRITE_TIMEOUT).await,
    };
    // A PC without this route answers 404: say which feature is missing.
    out.map_err(|why| {
        if why == look::MISSING {
            crate::handoff::MISSING.to_string()
        } else {
            why
        }
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_read_has_no_body_and_is_never_held() {
        assert_eq!(body("read", None, None), Ok(None));
        assert!(!held_when_stale("read"));
    }

    #[test]
    fn start_and_stop_are_held_and_turning_auto_start_off_is_not() {
        assert!(held_when_stale("set"));
        assert!(held_when_stale("auto_on"));
        assert!(!held_when_stale("auto_off"));
    }

    #[test]
    fn only_a_plain_service_name_and_start_or_stop_go_in() {
        assert_eq!(
            body("set", Some("searxng"), Some("stop")),
            Ok(Some(
                serde_json::json!({ "service": "searxng", "action": "stop" })
            ))
        );
        for (service, run) in [
            ("--privileged", "start"),
            ("searxng", "rm"),
            ("", "start"),
            ("a b", "stop"),
        ] {
            assert!(
                body("set", Some(service), Some(run)).is_err(),
                "{service} {run}"
            );
        }
        assert!(body("pull", None, None).is_err());
    }
}
