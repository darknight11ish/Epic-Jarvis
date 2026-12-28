//! Atlas Lab's test notes (lab.html, the owner's ask of 2026-12-27): what has
//! been field tested, how it went and what is missing, per feature.
//!
//! ONE FILE, `atlas-lab.json` in the folder the backend keeps its own data in,
//! so Atlas can read it too (`jarvis_quick.py`, "what has not been tested").
//! It holds the owner's own words about testing and nothing else: no approval,
//! no setting, nothing that makes Atlas do anything.

use std::path::{Path, PathBuf};

use serde_json::{json, Map, Value};
use tauri::AppHandle;

const FILE: &str = "atlas-lab.json";
/// The page's own choices, in the order it offers them. "" clears a row.
const STATUSES: [&str; 4] = ["passed", "partly", "failed", "blocked"];
const MAX_ID: usize = 80;
const MAX_NOTE: usize = 500;

fn path(app: &AppHandle) -> Result<PathBuf, String> {
    crate::backend_update::config_dir(app)
        .map(|dir| dir.join(FILE))
        .ok_or_else(|| "Atlas could not find its own folder on this PC.".to_string())
}

/// The saved rows. No file is an empty list; a damaged one is an error, so a
/// save can never quietly replace what was there.
fn read_rows(file: &Path) -> Result<Map<String, Value>, String> {
    let text = match std::fs::read_to_string(file) {
        Ok(text) => text,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => return Ok(Map::new()),
        Err(e) => return Err(format!("the test notes could not be read: {e}")),
    };
    serde_json::from_str::<Value>(&text)
        .ok()
        .and_then(|doc| doc.get("rows").and_then(Value::as_object).cloned())
        .ok_or_else(|| "the test notes file is damaged, so nothing was changed.".to_string())
}

/// One row changed: an empty status and note takes the row away.
fn apply(
    rows: &mut Map<String, Value>,
    id: &str,
    status: &str,
    note: &str,
    today: &str,
) -> Result<(), String> {
    let id = id.trim();
    let plain = |c: char| c.is_ascii_alphanumeric() || c == '-' || c == '_';
    if id.is_empty() || id.len() > MAX_ID || !id.chars().all(plain) {
        return Err("that is not a feature on the list".to_string());
    }
    if !status.is_empty() && !STATUSES.contains(&status) {
        return Err("that is not one of the test results".to_string());
    }
    let note: String = note
        .split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .chars()
        .filter(|c| !c.is_control())
        .take(MAX_NOTE)
        .collect();
    if status.is_empty() && note.is_empty() {
        rows.remove(id);
    } else {
        rows.insert(
            id.to_string(),
            json!({ "status": status, "note": note, "when": today }),
        );
    }
    Ok(())
}

fn save(file: &Path, rows: &Map<String, Value>) -> Result<(), String> {
    let text = serde_json::to_string_pretty(&json!({ "rows": rows }))
        .map_err(|e| format!("the test notes could not be written: {e}"))?;
    let temp = file.with_extension("json.tmp");
    if let Some(dir) = file.parent() {
        std::fs::create_dir_all(dir)
            .map_err(|e| format!("the test notes could not be written: {e}"))?;
    }
    std::fs::write(&temp, text)
        .and_then(|()| std::fs::rename(&temp, file))
        .map_err(|e| format!("the test notes could not be written: {e}"))
}

#[tauri::command]
pub fn lab_results(app: AppHandle) -> Result<Value, String> {
    read_rows(&path(&app)?).map(Value::Object)
}

/// `date` is the page's own day, `YYYY-MM-DD`; anything else is left blank.
#[tauri::command]
pub fn lab_set_result(
    app: AppHandle,
    id: String,
    status: String,
    note: String,
    date: String,
) -> Result<(), String> {
    let file = path(&app)?;
    let mut rows = read_rows(&file)?;
    let day_like = date.len() == 10 && date.chars().all(|c| c.is_ascii_digit() || c == '-');
    apply(
        &mut rows,
        &id,
        &status,
        &note,
        if day_like { &date } else { "" },
    )?;
    save(&file, &rows)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_row_is_kept_changed_and_cleared() {
        let mut rows = Map::new();
        apply(
            &mut rows,
            "typing",
            "passed",
            " works \n fine ",
            "2026-12-27",
        )
        .unwrap();
        assert_eq!(rows["typing"]["note"], "works fine");
        apply(&mut rows, "typing", "", "", "2026-12-27").unwrap();
        assert!(rows.is_empty());
    }

    #[test]
    fn a_strange_id_or_result_is_refused() {
        let mut rows = Map::new();
        assert!(apply(&mut rows, "../x", "passed", "", "").is_err());
        assert!(apply(&mut rows, "typing", "great", "", "").is_err());
        assert!(rows.is_empty());
    }

    #[test]
    fn a_damaged_file_is_never_read_as_empty() {
        let dir = std::env::temp_dir().join(format!("atlas-lab-test-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let file = dir.join(FILE);
        assert!(read_rows(&file).unwrap().is_empty());
        std::fs::write(&file, "{not json").unwrap();
        assert!(read_rows(&file).is_err());
        let _ = std::fs::remove_dir_all(&dir);
    }
}
