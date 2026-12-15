//! Keeping every desktop update on the per-user installer, so Windows never
//! asks for administrator approval to update Atlas.
//!
//! ## What asked for approval, and why
//!
//! The NSIS installer has installed Atlas for the current user only
//! (`bundle.windows.nsis.installMode: "currentUser"` in `tauri.conf.json`)
//! for a long time, and that installer needs no administrator rights. The box
//! came from the OTHER installer the release also publishes, the `.msi`:
//!
//! * `tauri-plugin-updater` picks the download by the kind of installer the
//!   running copy came from: it looks for `windows-x86_64-<kind>` in
//!   `latest.json` first. A copy that came from the `.msi` - including one
//!   unpacked from it by hand, which is how the owner's PC was recovered on
//!   2026-11-26 (DEF-108) - is an MSI copy, so every update ran the `.msi`.
//!   Tauri's `.msi` installs for ALL users, under Program Files, and Windows
//!   asks for administrator approval for that every time.
//! * Tauri's NSIS installer, before it installs, looks for an all-users `.msi`
//!   install of the same app (`HKLM\...\Uninstall`, same `DisplayName` and
//!   `Publisher`, an `msiexec` uninstall line) and ALWAYS uninstalls it first
//!   (`FindWixInstall` in the bundler's `installer.nsi`, CLI 2.12.4). That is
//!   one administrator box when a real all-users copy is there - the one-time
//!   move - but an entry whose product Windows Installer no longer knows (the
//!   two DEF-108 measured on the owner's PC, 0.2.294 and 0.2.297) cannot be
//!   uninstalled at all, and the installer stops on it every time.
//!
//! ## What this module does
//!
//! 1. [`updater_target`] makes the desktop updater download the per-user NSIS
//!    installer (`windows-x86_64-nsis`) whatever kind of copy is running, so
//!    the `.msi` is never chosen again.
//! 2. Before that, it reads the all-users entries. A real all-users copy is
//!    left for the NSIS installer to remove (Windows asks once, the last time).
//!    Dead entries are cleared first in ONE elevated step - the only thing in
//!    Atlas that asks for administrator rights, and only while such an entry
//!    exists: it deletes those exact registry keys and nothing else.
//! 3. If the dead entries cannot be cleared (the box was declined, or the
//!    delete failed), the update falls back to the installer it would have used
//!    before this change, so it still works - with the box - and the log says
//!    why. Nothing is ever left half-moved.
//!
//! The quiet startup install ([`crate::update::quiet_install_decision`]) never
//! starts a step that would show a Windows box: [`needs_windows_box`] says so
//! and the quiet path leaves that update for the owner's own press.
//!
//! ## What in Atlas needs administrator rights
//!
//! Checked 2026-12-14 across `src-tauri/src` and `scripts/*.ps1`: nothing at
//! run time. Start-with-Windows writes `HKEY_CURRENT_USER` (`autostart.rs`),
//! the backend lives in the owner's own folders, and no service, driver,
//! firewall rule or machine-wide setting is created. The clearing step above is
//! the one exception, and it only runs during the one-time move.

/// `productName` in `tauri.conf.json`: what the installers write as
/// `DisplayName`, and what Tauri's NSIS installer matches on.
pub const PRODUCT_NAME: &str = "Jarvis Desktop";

/// `bundle.publisher` in `tauri.conf.json`: the installers' `Publisher`.
pub const PUBLISHER: &str = "darknight11ish";

/// The `latest.json` key of the per-user installer (`updater-manifest.mjs`
/// writes it on every release, and refuses to publish without it).
pub const NSIS_TARGET: &str = "windows-x86_64-nsis";

/// Where Windows lists installed programs, under `HKEY_LOCAL_MACHINE`.
pub const UNINSTALL_KEY: &str = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall";

/// The same list as 32-bit programs see it.
pub const UNINSTALL_KEY_32: &str =
    r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall";

/// The sentence the Install control carries while the one-time move is still
/// ahead, so the last box is announced before the press, not after it.
pub const MOVE_NOTICE: &str = "This update also moves Atlas to your own user \
     folder, so Windows asks for approval one last time. Later updates will not ask.";

/// One all-users install entry of this app.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Record {
    /// The MSI product code, `{XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX}`.
    pub code: String,
    /// `DisplayVersion`, as written (may be empty).
    pub version: String,
    /// Whether Windows Installer still knows the product. False is a dead
    /// entry: it cannot be uninstalled, only removed from the list.
    pub installed: bool,
}

/// What the next update must do first.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Route {
    /// Nothing in the way: the per-user installer can run now. Any real
    /// all-users copy is removed by that installer (one Windows box).
    PerUser,
    /// These dead entries must be cleared first, or the per-user installer
    /// stops on them.
    ClearFirst(Vec<String>),
}

/// The product code a registry key name holds, upper-cased, or `None`.
///
/// Strict on purpose: the code is later written into a command that runs with
/// administrator rights, so only the exact GUID shape - braces, 32 hex digits,
/// four hyphens - is ever accepted.
pub fn product_code(key_name: &str) -> Option<String> {
    let inner = key_name.strip_prefix('{')?.strip_suffix('}')?;
    let groups: Vec<&str> = inner.split('-').collect();
    let lengths = [8, 4, 4, 4, 12];
    if groups.len() != lengths.len() {
        return None;
    }
    for (group, len) in groups.iter().zip(lengths) {
        if group.len() != len || !group.chars().all(|c| c.is_ascii_hexdigit()) {
            return None;
        }
    }
    Some(format!("{{{}}}", inner.to_ascii_uppercase()))
}

/// Whether one Uninstall entry is the one Tauri's NSIS installer would act on:
/// this app's name, this publisher, and an `msiexec` uninstall line.
pub fn is_ours(display_name: &str, publisher: &str, uninstall: &str) -> bool {
    display_name.trim().eq_ignore_ascii_case(PRODUCT_NAME)
        && publisher.trim().eq_ignore_ascii_case(PUBLISHER)
        && uninstall
            .trim()
            .trim_start_matches('"')
            .to_ascii_lowercase()
            .starts_with("msiexec")
}

/// What the next update must do first, from the entries found.
pub fn route(records: &[Record]) -> Route {
    let mut dead: Vec<String> = records
        .iter()
        .filter(|r| !r.installed)
        .map(|r| r.code.clone())
        .collect();
    dead.sort();
    dead.dedup();
    if dead.is_empty() {
        Route::PerUser
    } else {
        Route::ClearFirst(dead)
    }
}

/// True when the next update would show a Windows box: a real all-users copy
/// to remove, or dead entries to clear. The quiet startup install refuses then.
pub fn needs_windows_box(records: &[Record]) -> bool {
    !records.is_empty()
}

/// The PowerShell the clearing step runs, elevated: it removes exactly these
/// keys, in both views of the list, and nothing else. Every code is checked
/// again here, so a malformed one can never reach the command.
pub fn clear_script(codes: &[String]) -> Option<String> {
    if codes.is_empty() {
        return None;
    }
    let mut paths = Vec::new();
    for code in codes {
        let code = product_code(code)?;
        for root in [UNINSTALL_KEY, UNINSTALL_KEY_32] {
            paths.push(format!("'Registry::HKEY_LOCAL_MACHINE\\{root}\\{code}'"));
        }
    }
    Some(format!(
        "$ErrorActionPreference='Stop'; foreach ($k in @({})) {{ if (Test-Path -LiteralPath $k) {{ Remove-Item -LiteralPath $k -Recurse -Force }} }}",
        paths.join(",")
    ))
}

/// `-EncodedCommand` wants the script as base64 of its UTF-16LE bytes, which
/// keeps every quote and brace out of the command line entirely.
pub fn encode_for_powershell(script: &str) -> String {
    use base64::Engine;
    let bytes: Vec<u8> = script
        .encode_utf16()
        .flat_map(|u| u.to_le_bytes())
        .collect();
    base64::engine::general_purpose::STANDARD.encode(bytes)
}

/// The all-users entries of this app on this PC (none off Windows).
pub fn read_records() -> Vec<Record> {
    #[cfg(windows)]
    {
        imp::read_records()
    }
    #[cfg(not(windows))]
    {
        Vec::new()
    }
}

/// The `latest.json` key the desktop updater should use, after clearing dead
/// entries if there are any. `None` means "let the updater choose as it always
/// did" - off Windows, and on Windows when the dead entries could not be
/// cleared (the update then still works, with the box, and the log says why).
pub fn updater_target() -> Option<&'static str> {
    #[cfg(windows)]
    {
        match route(&read_records()) {
            Route::PerUser => Some(NSIS_TARGET),
            Route::ClearFirst(dead) => {
                crate::logfile::log(&format!(
                    "[jarvis] update: {} old all-users install record(s) of Atlas that \
                     Windows no longer knows ({}); clearing them once so updates can \
                     stay per-user",
                    dead.len(),
                    dead.join(", ")
                ));
                let cleared = imp::clear_dead(&dead);
                match (&cleared, route(&read_records())) {
                    (Ok(()), Route::PerUser) => {
                        crate::logfile::log("[jarvis] update: old records cleared");
                        Some(NSIS_TARGET)
                    }
                    (outcome, _) => {
                        let why = match outcome {
                            Err(e) => e.clone(),
                            Ok(()) => "the records were still there afterwards".to_string(),
                        };
                        crate::logfile::log(&format!(
                            "[jarvis] update: could not clear the old records ({why}); \
                             this update uses the installer it used before, so Windows \
                             may ask again"
                        ));
                        None
                    }
                }
            }
        }
    }
    #[cfg(not(windows))]
    {
        None
    }
}

#[cfg(windows)]
mod imp {
    use super::{clear_script, encode_for_powershell, is_ours, product_code, Record};
    use super::{UNINSTALL_KEY, UNINSTALL_KEY_32};
    use std::os::windows::ffi::{OsStrExt, OsStringExt};
    use windows_sys::Win32::Foundation::{CloseHandle, ERROR_SUCCESS, WAIT_OBJECT_0};
    use windows_sys::Win32::System::ApplicationInstallationAndServicing::{
        MsiQueryProductStateW, INSTALLSTATE_DEFAULT,
    };
    use windows_sys::Win32::System::Registry::{
        RegCloseKey, RegEnumKeyExW, RegOpenKeyExW, RegQueryValueExW, HKEY, HKEY_LOCAL_MACHINE,
        KEY_READ, KEY_WOW64_64KEY, REG_EXPAND_SZ, REG_SZ,
    };
    use windows_sys::Win32::System::Threading::{GetExitCodeProcess, WaitForSingleObject};
    use windows_sys::Win32::UI::Shell::{
        ShellExecuteExW, SEE_MASK_NOASYNC, SEE_MASK_NOCLOSEPROCESS, SHELLEXECUTEINFOW,
    };
    use windows_sys::Win32::UI::WindowsAndMessaging::SW_HIDE;

    fn wide(s: &str) -> Vec<u16> {
        std::ffi::OsStr::new(s)
            .encode_wide()
            .chain(std::iter::once(0))
            .collect()
    }

    struct Key(HKEY);

    impl Drop for Key {
        fn drop(&mut self) {
            unsafe { RegCloseKey(self.0) };
        }
    }

    fn open(path: &str, extra: u32) -> Option<Key> {
        let mut key: HKEY = std::ptr::null_mut();
        let rc = unsafe {
            RegOpenKeyExW(
                HKEY_LOCAL_MACHINE,
                wide(path).as_ptr(),
                0,
                KEY_READ | extra,
                &mut key,
            )
        };
        (rc == ERROR_SUCCESS).then_some(Key(key))
    }

    fn string(key: &Key, name: &str) -> String {
        let name = wide(name);
        let mut kind = 0u32;
        let mut len = 0u32;
        let rc = unsafe {
            RegQueryValueExW(
                key.0,
                name.as_ptr(),
                std::ptr::null(),
                &mut kind,
                std::ptr::null_mut(),
                &mut len,
            )
        };
        if rc != ERROR_SUCCESS || (kind != REG_SZ && kind != REG_EXPAND_SZ) || len == 0 {
            return String::new();
        }
        let mut buf = vec![0u16; (len as usize).div_ceil(2)];
        let mut len2 = len;
        let rc = unsafe {
            RegQueryValueExW(
                key.0,
                name.as_ptr(),
                std::ptr::null(),
                &mut kind,
                buf.as_mut_ptr().cast(),
                &mut len2,
            )
        };
        if rc != ERROR_SUCCESS {
            return String::new();
        }
        while buf.last() == Some(&0) {
            buf.pop();
        }
        std::ffi::OsString::from_wide(&buf)
            .to_string_lossy()
            .into_owned()
    }

    fn subkeys(key: &Key) -> Vec<String> {
        let mut out = Vec::new();
        let mut index = 0u32;
        loop {
            let mut buf = [0u16; 256];
            let mut len = buf.len() as u32;
            let rc = unsafe {
                RegEnumKeyExW(
                    key.0,
                    index,
                    buf.as_mut_ptr(),
                    &mut len,
                    std::ptr::null(),
                    std::ptr::null_mut(),
                    std::ptr::null_mut(),
                    std::ptr::null_mut(),
                )
            };
            if rc != ERROR_SUCCESS {
                break;
            }
            out.push(
                std::ffi::OsString::from_wide(&buf[..len as usize])
                    .to_string_lossy()
                    .into_owned(),
            );
            index += 1;
        }
        out
    }

    fn known_to_windows_installer(code: &str) -> bool {
        let state = unsafe { MsiQueryProductStateW(wide(code).as_ptr()) };
        state == INSTALLSTATE_DEFAULT
    }

    pub fn read_records() -> Vec<Record> {
        let mut found: Vec<Record> = Vec::new();
        for (root, extra) in [(UNINSTALL_KEY, KEY_WOW64_64KEY), (UNINSTALL_KEY_32, 0)] {
            let Some(list) = open(root, extra) else {
                continue;
            };
            for name in subkeys(&list) {
                let Some(code) = product_code(&name) else {
                    continue;
                };
                if found.iter().any(|r| r.code == code) {
                    continue;
                }
                let Some(entry) = open(&format!("{root}\\{name}"), extra) else {
                    continue;
                };
                if !is_ours(
                    &string(&entry, "DisplayName"),
                    &string(&entry, "Publisher"),
                    &string(&entry, "UninstallString"),
                ) {
                    continue;
                }
                found.push(Record {
                    installed: known_to_windows_installer(&code),
                    version: string(&entry, "DisplayVersion"),
                    code,
                });
            }
        }
        found
    }

    /// Runs the clearing script with administrator rights: ONE Windows box.
    /// Waits up to two minutes for it to finish.
    pub fn clear_dead(codes: &[String]) -> Result<(), String> {
        let script = clear_script(codes).ok_or("no valid record to clear")?;
        let system_root = std::env::var("SystemRoot").unwrap_or_else(|_| r"C:\Windows".into());
        let exe = format!(r"{system_root}\System32\WindowsPowerShell\v1.0\powershell.exe");
        let params = format!(
            "-NoProfile -NonInteractive -WindowStyle Hidden -EncodedCommand {}",
            encode_for_powershell(&script)
        );
        let verb = wide("runas");
        let file = wide(&exe);
        let params = wide(&params);
        let mut info: SHELLEXECUTEINFOW = unsafe { std::mem::zeroed() };
        info.cbSize = std::mem::size_of::<SHELLEXECUTEINFOW>() as u32;
        info.fMask = SEE_MASK_NOCLOSEPROCESS | SEE_MASK_NOASYNC;
        info.lpVerb = verb.as_ptr();
        info.lpFile = file.as_ptr();
        info.lpParameters = params.as_ptr();
        info.nShow = SW_HIDE;
        let ok = unsafe { ShellExecuteExW(&mut info) };
        if ok == 0 {
            let err = std::io::Error::last_os_error();
            // 1223 is ERROR_CANCELLED: the owner said No on the Windows box.
            if err.raw_os_error() == Some(1223) {
                return Err("the Windows approval was declined".to_string());
            }
            return Err(format!("the clearing step could not start ({err})"));
        }
        if info.hProcess.is_null() {
            return Err("the clearing step started but cannot be watched".to_string());
        }
        let waited = unsafe { WaitForSingleObject(info.hProcess, 120_000) };
        let mut code = 1u32;
        unsafe { GetExitCodeProcess(info.hProcess, &mut code) };
        unsafe { CloseHandle(info.hProcess) };
        if waited != WAIT_OBJECT_0 {
            return Err("the clearing step did not finish within two minutes".to_string());
        }
        if code != 0 {
            return Err(format!("the clearing step ended with code {code}"));
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rec(code: &str, installed: bool) -> Record {
        Record {
            code: code.to_string(),
            version: String::new(),
            installed,
        }
    }

    const A: &str = "{615C10B1-1444-4656-8F83-4B3BD56EEA75}";
    const B: &str = "{CBADDEE5-4D73-449A-8979-8127FC9CDCB2}";

    #[test]
    fn only_an_exact_guid_is_a_product_code() {
        assert_eq!(product_code(&A.to_lowercase()).as_deref(), Some(A));
        for bad in [
            "Jarvis Desktop",
            "{615C10B1-1444-4656-8F83-4B3BD56EEA7}",
            "{615C10B1-1444-4656-8F83-4B3BD56EEA75",
            "{615C10B1-1444-4656-8F83-4B3BD56EEA7G}",
            "{615C10B1-1444-4656-8F834B3BD56EEA75}",
            "{615C10B1-1444-4656-8F83-4B3BD56EEA75}'; Remove-Item C:\\",
        ] {
            assert_eq!(product_code(bad), None, "{bad}");
        }
    }

    #[test]
    fn ours_is_the_same_match_the_nsis_installer_makes() {
        let msi = "MsiExec.exe /X{615C10B1-1444-4656-8F83-4B3BD56EEA75}";
        assert!(is_ours("Jarvis Desktop", "darknight11ish", msi));
        assert!(is_ours("jarvis desktop", "DARKNIGHT11ISH", msi));
        assert!(!is_ours("Atlas", "darknight11ish", msi));
        assert!(!is_ours("Jarvis Desktop", "someone else", msi));
        // The per-user NSIS entry is not an MSI and is never touched.
        assert!(!is_ours(
            "Jarvis Desktop",
            "darknight11ish",
            r#""C:\Users\me\AppData\Local\Jarvis Desktop\uninstall.exe""#
        ));
    }

    #[test]
    fn dead_entries_are_cleared_first_and_a_real_copy_is_left_to_the_installer() {
        assert_eq!(route(&[]), Route::PerUser);
        assert_eq!(route(&[rec(A, true)]), Route::PerUser);
        assert_eq!(
            route(&[rec(B, false), rec(A, false), rec(A, false)]),
            Route::ClearFirst(vec![A.to_string(), B.to_string()])
        );
        assert_eq!(
            route(&[rec(A, true), rec(B, false)]),
            Route::ClearFirst(vec![B.to_string()])
        );
    }

    #[test]
    fn the_quiet_install_never_starts_a_windows_box() {
        assert!(!needs_windows_box(&[]));
        assert!(needs_windows_box(&[rec(A, true)]));
        assert!(needs_windows_box(&[rec(B, false)]));
    }

    #[test]
    fn the_clearing_script_names_only_those_keys() {
        assert_eq!(clear_script(&[]), None);
        assert_eq!(clear_script(&["not a code".to_string()]), None);
        let script = clear_script(&[A.to_string()]).expect("a script");
        assert!(script.contains(&format!(
            "'Registry::HKEY_LOCAL_MACHINE\\{UNINSTALL_KEY}\\{A}'"
        )));
        assert!(script.contains(&format!(
            "'Registry::HKEY_LOCAL_MACHINE\\{UNINSTALL_KEY_32}\\{A}'"
        )));
        assert_eq!(script.matches("Registry::").count(), 2);
        assert!(!script.contains(B));
    }

    #[test]
    fn the_encoded_command_is_utf16le_base64() {
        // "a" is 0x61 0x00 in UTF-16LE, which is "YQA=" in base64.
        assert_eq!(encode_for_powershell("a"), "YQA=");
    }

    #[test]
    fn the_names_match_the_bundle_config() {
        let conf: serde_json::Value =
            serde_json::from_str(include_str!("../tauri.conf.json")).expect("tauri.conf.json");
        assert_eq!(conf["productName"], PRODUCT_NAME);
        assert_eq!(conf["bundle"]["publisher"], PUBLISHER);
        assert_eq!(
            conf["bundle"]["windows"]["nsis"]["installMode"], "currentUser",
            "the per-user installer is the whole point of this module"
        );
    }
}
