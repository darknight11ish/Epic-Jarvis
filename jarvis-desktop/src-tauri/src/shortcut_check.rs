//! "Check for clashes": what else on this PC may be using Atlas's shortcuts.
//!
//! Windows keeps no list of who holds which global shortcut: `RegisterHotKey`
//! only refuses a taken one. So this does the three things it can do honestly:
//!
//! 1. asks Windows for each combination and lets it go at once;
//! 2. reads the shortcut keys set on Start menu and Desktop shortcut files;
//! 3. matches running programs against a short list of their usual keys.
//!
//! It reads only. Nothing is changed, in Atlas or anywhere else, and nothing
//! leaves this PC.

use std::collections::BTreeSet;
use std::io::Read;
use std::path::{Path, PathBuf};

use serde::Serialize;
use tauri::{AppHandle, Manager};
use tauri_plugin_global_shortcut::GlobalShortcutExt;

use crate::hotkeys;

/// Programs that take a global shortcut as they ship: (process, name, keys).
/// A hint only: the owner of that program may have changed or turned it off.
const COMMON: &[(&str, &str, &str)] = &[
    ("powertoys.powerlauncher.exe", "PowerToys Run", "Alt+Space"),
    (
        "microsoft.cmdpal.ui.exe",
        "PowerToys Command Palette",
        "Super+Alt+Space",
    ),
    ("copilot.exe", "Microsoft Copilot", "Alt+Space"),
    ("gemini.exe", "Google Gemini", "Alt+Space"),
    ("chatgpt.exe", "ChatGPT", "Alt+Space"),
    ("flow.launcher.exe", "Flow Launcher", "Alt+Space"),
    ("raycast.exe", "Raycast", "Alt+Space"),
    ("1password.exe", "1Password", "Control+Shift+Space"),
];

/// Said under every result.
const LIMIT: &str = "Windows does not say which program holds a shortcut, and some programs \
                     watch the keyboard in a way nothing can see. So a name here is a likely \
                     one, not a certain one.";

/// The most shortcut files read in one check.
const MOST_FILES: usize = 3_000;

#[derive(Debug, Clone, Serialize)]
pub struct Row {
    pub id: String,
    pub label: String,
    pub accelerator: String,
    /// `working`, `off`, `free` (Atlas could claim it now) or `taken`.
    pub state: String,
    /// What else on this PC may use the same combination.
    pub users: Vec<String>,
    /// Combinations Windows would give Atlas right now.
    pub try_instead: Vec<String>,
}

#[derive(Debug, Clone, Serialize)]
pub struct Report {
    pub rows: Vec<Row>,
    pub limit: String,
}

/// The shortcut key inside a `.lnk` file's fixed header, as an accelerator.
pub fn lnk_hotkey(header: &[u8]) -> Option<String> {
    // [MS-SHLLINK]: the header starts with its own size (0x4C), and HotKey is
    // the two bytes at offset 64: the virtual key, then the modifiers.
    if header.len() < 66 || header[..4] != [0x4C, 0, 0, 0] {
        return None;
    }
    let (vk, mods) = (header[64], header[65]);
    let key = match vk {
        0x30..=0x39 | 0x41..=0x5A => char::from(vk).to_string(),
        0x70..=0x87 => format!("F{}", vk - 0x6F),
        _ => return None,
    };
    let mut parts: Vec<String> = [(0x02, "Control"), (0x04, "Alt"), (0x01, "Shift")]
        .iter()
        .filter(|(bit, _)| mods & bit != 0)
        .map(|(_, name)| name.to_string())
        .collect();
    if parts.is_empty() {
        return None;
    }
    parts.push(key);
    Some(parts.join("+"))
}

/// Are these the same keys to Windows?
fn same_keys(a: &str, b: &str) -> bool {
    matches!((hotkeys::parse(a), hotkeys::parse(b)), (Ok(x), Ok(y)) if x == y)
}

/// Other combinations worth offering for `accelerator`, before any is checked.
pub fn candidates(accelerator: &str) -> Vec<String> {
    let key = accelerator.rsplit('+').next().unwrap_or("").trim();
    let list: Vec<String> = if key.eq_ignore_ascii_case("space") {
        [
            "Control+Shift+Space",
            "Alt+Shift+Space",
            "Control+Alt+Space",
        ]
        .iter()
        .map(|s| s.to_string())
        .collect()
    } else if key.is_empty() {
        Vec::new()
    } else {
        // Ctrl+Shift+letter is left out: many programs use it themselves.
        vec![
            format!("Alt+Shift+{key}"),
            format!("Control+Alt+Shift+{key}"),
            format!("Super+Alt+Shift+{key}"),
        ]
    };
    list.into_iter()
        .filter(|c| !same_keys(c, accelerator))
        .collect()
}

fn shortcut_folders() -> Vec<PathBuf> {
    [
        ("APPDATA", "Microsoft\\Windows\\Start Menu"),
        ("PROGRAMDATA", "Microsoft\\Windows\\Start Menu"),
        ("USERPROFILE", "Desktop"),
        ("PUBLIC", "Desktop"),
    ]
    .iter()
    .filter_map(|(var, rest)| std::env::var_os(var).map(|base| PathBuf::from(base).join(rest)))
    .collect()
}

/// (shortcut name, keys) for every `.lnk` under `folder` that has a key.
fn read_shortcut_files(
    folder: &Path,
    depth: u8,
    left: &mut usize,
    out: &mut Vec<(String, String)>,
) {
    let Ok(entries) = std::fs::read_dir(folder) else {
        return;
    };
    for entry in entries.flatten() {
        if *left == 0 {
            return;
        }
        let path = entry.path();
        let Ok(kind) = entry.file_type() else {
            continue;
        };
        if kind.is_dir() {
            if depth < 4 {
                read_shortcut_files(&path, depth + 1, left, out);
            }
            continue;
        }
        if !path
            .extension()
            .is_some_and(|e| e.eq_ignore_ascii_case("lnk"))
        {
            continue;
        }
        *left -= 1;
        let mut header = [0u8; 66];
        let read = std::fs::File::open(&path).and_then(|mut f| f.read_exact(&mut header));
        if read.is_err() {
            continue;
        }
        if let Some(keys) = lnk_hotkey(&header) {
            let name = path
                .file_stem()
                .map(|s| s.to_string_lossy().to_string())
                .unwrap_or_default();
            out.push((name, keys));
        }
    }
}

fn running_names() -> BTreeSet<String> {
    let mut system = sysinfo::System::new();
    system.refresh_processes(sysinfo::ProcessesToUpdate::All, true);
    system
        .processes()
        .values()
        .map(|p| p.name().to_string_lossy().to_ascii_lowercase())
        .collect()
}

fn users_of(keys: &str, running: &BTreeSet<String>, files: &[(String, String)]) -> Vec<String> {
    let mut out: Vec<String> = COMMON
        .iter()
        .filter(|(process, _, usual)| running.contains(*process) && same_keys(usual, keys))
        .map(|(_, name, _)| format!("{name} is running and usually uses it"))
        .collect();
    out.extend(
        files
            .iter()
            .filter(|(_, used)| same_keys(used, keys))
            .map(|(name, _)| format!("the Windows shortcut \"{name}\" is set to it")),
    );
    out.truncate(4);
    out
}

/// Would Windows give Atlas this combination now? Claims it and lets it go.
fn windows_would_give(app: &AppHandle, keys: &str) -> bool {
    let Ok(shortcut) = hotkeys::parse(keys) else {
        return false;
    };
    let manager = app.global_shortcut();
    if manager.is_registered(shortcut) {
        return false;
    }
    if manager.register(shortcut).is_err() {
        return false;
    }
    let _ = manager.unregister(shortcut);
    true
}

/// The Settings window's "Check for clashes". Reads only.
#[tauri::command]
pub async fn check_shortcuts(app: AppHandle) -> Result<Report, String> {
    let running = running_names();
    let mut files = Vec::new();
    let mut left = MOST_FILES;
    for folder in shortcut_folders() {
        read_shortcut_files(&folder, 0, &mut left, &mut files);
    }
    let bound = app.state::<hotkeys::HotkeyState>().snapshot();
    let off = hotkeys::turned_off(&app);
    let mut rows = Vec::with_capacity(bound.len());
    for row in &bound {
        let keys = row.accelerator.clone();
        let (state, users, try_instead) = if off.contains_key(&row.id) || keys.is_empty() {
            ("off", Vec::new(), Vec::new())
        } else {
            let state = if row.registered {
                "working"
            } else if windows_would_give(&app, &keys) {
                "free"
            } else {
                "taken"
            };
            let users = users_of(&keys, &running, &files);
            let try_instead = if state == "taken" || !users.is_empty() {
                candidates(&keys)
                    .into_iter()
                    .filter(|c| !bound.iter().any(|b| same_keys(&b.accelerator, c)))
                    .filter(|c| users_of(c, &running, &files).is_empty())
                    .filter(|c| windows_would_give(&app, c))
                    .take(2)
                    .collect()
            } else {
                Vec::new()
            };
            (state, users, try_instead)
        };
        rows.push(Row {
            id: row.id.clone(),
            label: row.label.clone(),
            accelerator: keys,
            state: state.to_string(),
            users,
            try_instead,
        });
    }
    Ok(Report {
        rows,
        limit: LIMIT.to_string(),
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    fn header(vk: u8, mods: u8) -> [u8; 66] {
        let mut out = [0u8; 66];
        out[0] = 0x4C;
        out[64] = vk;
        out[65] = mods;
        out
    }

    #[test]
    fn a_shortcut_files_key_is_read() {
        assert_eq!(
            lnk_hotkey(&header(b'T', 0x06)).as_deref(),
            Some("Control+Alt+T")
        );
        assert_eq!(lnk_hotkey(&header(0x74, 0x01)).as_deref(), Some("Shift+F5"));
        // No key, no modifier, or not a shortcut file.
        assert_eq!(lnk_hotkey(&header(0, 0)), None);
        assert_eq!(lnk_hotkey(&header(b'T', 0)), None);
        assert_eq!(lnk_hotkey(&[0u8; 66]), None);
    }

    #[test]
    fn what_is_offered_instead_parses_and_differs() {
        for keys in ["Alt+Space", "Alt+Shift+N"] {
            let offered = candidates(keys);
            assert!(!offered.is_empty());
            for one in offered {
                assert!(hotkeys::parse(&one).is_ok(), "{one}");
                assert!(!same_keys(&one, keys), "{one}");
            }
        }
    }

    #[test]
    fn every_usual_key_parses() {
        for (_, name, keys) in COMMON {
            assert!(hotkeys::parse(keys).is_ok(), "{name}");
        }
    }
}
