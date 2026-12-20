//! Keeping every desktop update on the per-user installer, so updating Atlas
//! never asks Windows for anything: no administrator box, and never an
//! uninstall question.
//!
//! ## What asked, and why
//!
//! The NSIS installer installs Atlas for the current user only
//! (`bundle.windows.nsis.installMode: "currentUser"` in `tauri.conf.json`),
//! and that installer needs no administrator rights. Two things still made an
//! update ask:
//!
//! * `tauri-plugin-updater` picks the download by the kind of installer the
//!   running copy came from: it looks for `windows-x86_64-<kind>` in
//!   `latest.json` first. A copy that came from the `.msi` - including one
//!   unpacked from it by hand, which is how the owner's PC was recovered on
//!   2026-11-26 (DEF-108) - is an MSI copy, so every update ran the `.msi`,
//!   which installs for ALL users under Program Files and needs administrator
//!   approval every time. [`updater_target`] fixed that on 2026-12-14 (#2152):
//!   the updater always asks for the per-user installer (`windows-x86_64-nsis`).
//!   Since 2026-12-19 `latest.json` no longer lists the `.msi` at all, so a copy
//!   too old to have this code gets the per-user installer as well.
//! * Tauri's NSIS installer, before it installs, looks for an all-users `.msi`
//!   install of the same app (`HKLM\...\Uninstall`, same `DisplayName` and
//!   `Publisher`, an `msiexec` uninstall line) and ALWAYS runs that entry's
//!   uninstall line first (`FindWixInstall` and `PageLeaveReinstall` in the
//!   bundler's `installer.nsi`). That line is `MsiExec.exe /X{code}` with no
//!   switches, so in the middle of an update Windows shows "Are you sure you
//!   want to uninstall this product?" - which the field test of 2026-12-18 met
//!   updating 0.2.927 to 0.2.944, with two old entries (0.2.871 and 0.2.294)
//!   still listed afterwards. An entry Windows Installer no longer knows
//!   (DEF-108's 0.2.294 and 0.2.297) cannot be uninstalled at all, and an
//!   administrator could not even delete its registry key on that PC.
//!
//! ## What is done about it
//!
//! 1. [`updater_target`] keeps the updater on the per-user installer.
//! 2. The installer is built from our own copy of Tauri's template,
//!    `installer/installer.nsi`, which differs from Tauri's in one marked block:
//!    when the installer runs as an UPDATE (the updater always passes
//!    `/UPDATE`), it leaves an old all-users copy alone instead of uninstalling
//!    it. The update installs in place for this user, asks nothing, and still
//!    makes the shortcuts point at this copy. A test below holds that copy to
//!    Tauri's file and to the CLI version in `package-lock.json`.
//! 3. Nothing in Atlas removes an old all-users copy any more. Before
//!    2026-12-19 Atlas tried to clear dead entries in one elevated step during
//!    the update; that was a Windows box in the middle of an update too, and on
//!    the owner's PC it could not work (DEF-108), so it is gone. Removing an old
//!    copy is the owner's own choice, in Windows' Installed apps; the log names
//!    any that are left so it can be found.
//!
//! ## What in Atlas needs administrator rights
//!
//! Nothing (checked 2026-12-14 across `src-tauri/src` and `scripts/*.ps1`, and
//! the one elevated step this module used to have was removed 2026-12-19).
//! Start-with-Windows writes `HKEY_CURRENT_USER` (`autostart.rs`), the backend
//! lives in the owner's own folders, and no service, driver, firewall rule or
//! machine-wide setting is created.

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

/// The product code a registry key name holds, upper-cased, or `None`.
///
/// Strict on purpose: only the exact GUID shape - braces, 32 hex digits, four
/// hyphens - is ever accepted as one of this app's entries.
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

/// The log line for old all-users entries the update leaves alone, or `None`
/// when there are none. Pure, so the wording is a test.
pub fn left_alone_line(records: &[Record]) -> Option<String> {
    if records.is_empty() {
        return None;
    }
    let names: Vec<String> = records
        .iter()
        .map(|r| {
            let version = if r.version.trim().is_empty() {
                "unknown version".to_string()
            } else {
                r.version.trim().to_string()
            };
            let state = if r.installed {
                "still installed"
            } else {
                "a leftover record Windows no longer knows"
            };
            format!("{version} {} ({state})", r.code)
        })
        .collect();
    Some(format!(
        "[jarvis] update: {} old all-users install(s) of Atlas listed in Windows: {}. \
         The update leaves them alone and asks nothing; remove them from Windows' \
         Installed apps if you want them gone",
        records.len(),
        names.join(", ")
    ))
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

/// The `latest.json` key the desktop updater should use: always the per-user
/// installer on Windows, `None` (the updater's own choice) elsewhere.
///
/// There is no fallback to the `.msi` any more: the `.msi` installs for all
/// users and asks for administrator approval, and it is the only way an
/// all-users copy - the thing the installer used to offer to uninstall - can
/// come back.
pub fn updater_target() -> Option<&'static str> {
    #[cfg(windows)]
    {
        if let Some(line) = left_alone_line(&read_records()) {
            crate::logfile::log(&line);
        }
        Some(NSIS_TARGET)
    }
    #[cfg(not(windows))]
    {
        None
    }
}

#[cfg(windows)]
mod imp {
    use super::{is_ours, product_code, Record};
    use super::{UNINSTALL_KEY, UNINSTALL_KEY_32};
    use std::os::windows::ffi::{OsStrExt, OsStringExt};
    use windows_sys::Win32::Foundation::ERROR_SUCCESS;
    use windows_sys::Win32::System::ApplicationInstallationAndServicing::{
        MsiQueryProductStateW, INSTALLSTATE_DEFAULT,
    };
    use windows_sys::Win32::System::Registry::{
        RegCloseKey, RegEnumKeyExW, RegOpenKeyExW, RegQueryValueExW, HKEY, HKEY_LOCAL_MACHINE,
        KEY_READ, KEY_WOW64_64KEY, REG_EXPAND_SZ, REG_SZ,
    };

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
}

#[cfg(test)]
mod tests {
    use super::*;

    const A: &str = "{615C10B1-1444-4656-8F83-4B3BD56EEA75}";

    /// Our copy of Tauri's NSIS template (`tauri.conf.json` points here).
    const TEMPLATE: &str = include_str!("../installer/installer.nsi");

    /// The CLI the template was copied for, and the bundler it pins.
    const COPIED_FOR_CLI: &str = "2.12.4";

    /// FNV-1a (64-bit) of Tauri's own `installer.nsi` in tauri-bundler 2.10.4,
    /// 34,027 bytes. Our copy with its ATLAS blocks taken out must hash to this.
    const UPSTREAM_FNV1A: u64 = 0xd90c_8f09_40f7_9d90;

    fn fnv1a(bytes: &[u8]) -> u64 {
        let mut h: u64 = 0xcbf2_9ce4_8422_2325;
        for b in bytes {
            h ^= u64::from(*b);
            h = h.wrapping_mul(0x0000_0100_0000_01b3);
        }
        h
    }

    /// The template with every `; ATLAS ... BEGIN` to `; ATLAS ... END` block
    /// taken out, which must be Tauri's file exactly.
    fn without_atlas_blocks(text: &str) -> String {
        let mut out = Vec::new();
        let mut inside = false;
        for line in text.split('\n') {
            let t = line.trim();
            if t.starts_with("; ATLAS") && t.ends_with("BEGIN") {
                assert!(!inside, "an ATLAS block opened inside another");
                inside = true;
                continue;
            }
            if t.starts_with("; ATLAS") && t.ends_with("END") {
                assert!(inside, "an ATLAS block closed that never opened");
                inside = false;
                continue;
            }
            if !inside {
                out.push(line);
            }
        }
        assert!(!inside, "an ATLAS block never closed");
        out.join("\n")
    }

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
        // The per-user NSIS entry is not an MSI.
        assert!(!is_ours(
            "Jarvis Desktop",
            "darknight11ish",
            r#""C:\Users\me\AppData\Local\Jarvis Desktop\uninstall.exe""#
        ));
    }

    #[test]
    fn old_copies_are_named_in_the_log_and_never_removed() {
        assert_eq!(left_alone_line(&[]), None);
        let line = left_alone_line(&[
            Record {
                code: A.to_string(),
                version: "0.2.294".to_string(),
                installed: false,
            },
            Record {
                code: "{CBADDEE5-4D73-449A-8979-8127FC9CDCB2}".to_string(),
                version: String::new(),
                installed: true,
            },
        ])
        .expect("a line");
        assert!(line.contains("2 old all-users"), "{line}");
        assert!(
            line.contains(&format!("0.2.294 {A} (a leftover record")),
            "{line}"
        );
        assert!(line.contains("unknown version"), "{line}");
        assert!(
            line.contains("leaves them alone and asks nothing"),
            "{line}"
        );
    }

    #[test]
    fn updates_always_use_the_per_user_installer() {
        #[cfg(windows)]
        assert_eq!(updater_target(), Some(NSIS_TARGET));
        #[cfg(not(windows))]
        assert_eq!(updater_target(), None);
    }

    #[test]
    fn the_names_match_the_bundle_config() {
        let conf: serde_json::Value =
            serde_json::from_str(include_str!("../tauri.conf.json")).expect("tauri.conf.json");
        assert_eq!(conf["productName"], PRODUCT_NAME);
        assert_eq!(conf["bundle"]["publisher"], PUBLISHER);
        let nsis = &conf["bundle"]["windows"]["nsis"];
        assert_eq!(
            nsis["installMode"], "currentUser",
            "the per-user installer is the whole point of this module"
        );
        assert_eq!(
            nsis["template"], "installer/installer.nsi",
            "without our template the installer asks to uninstall an old copy mid-update"
        );
    }

    #[test]
    fn the_template_is_tauris_own_plus_the_one_marked_change() {
        assert_eq!(
            fnv1a(without_atlas_blocks(TEMPLATE).as_bytes()),
            UPSTREAM_FNV1A,
            "installer/installer.nsi differs from Tauri's template outside the ATLAS blocks"
        );
        assert_eq!(TEMPLATE.matches("; ATLAS CHANGE BEGIN").count(), 1);
    }

    #[test]
    fn the_template_was_copied_for_the_cli_this_build_uses() {
        let lock: serde_json::Value =
            serde_json::from_str(include_str!("../../package-lock.json")).expect("package-lock");
        let cli = lock["packages"]["node_modules/@tauri-apps/cli"]["version"]
            .as_str()
            .expect("the CLI version in package-lock.json");
        assert_eq!(
            cli, COPIED_FOR_CLI,
            "the Tauri CLI moved: copy installer.nsi again from the bundler it pins, \
             put the ATLAS CHANGE block back, and update COPIED_FOR_CLI and UPSTREAM_FNV1A"
        );
        assert!(TEMPLATE.contains(&format!("@tauri-apps/cli {COPIED_FOR_CLI} pins")));
    }

    #[test]
    fn an_update_never_runs_the_old_copys_uninstall() {
        // Inside PageLeaveReinstall, the WiX (old all-users copy) branch must
        // send an update to reinst_done before it can reach reinst_uninstall.
        let leave = TEMPLATE
            .split("Function PageLeaveReinstall")
            .nth(1)
            .and_then(|rest| rest.split("FunctionEnd").next())
            .expect("PageLeaveReinstall");
        let wix = leave
            .split("${If} $WixMode = 1")
            .nth(1)
            .expect("the WiX branch");
        let update_skip = wix
            .find("${If} $UpdateMode = 1\n      Goto reinst_done")
            .expect("an update skips the old copy's uninstall");
        let uninstall = wix
            .find("Goto reinst_uninstall")
            .expect("a fresh install still offers it");
        assert!(update_skip < uninstall);
        // The updater really does pass /UPDATE, which is what sets $UpdateMode.
        assert!(TEMPLATE.contains("${GetOptions} $CMDLINE \"/UPDATE\" $UpdateMode"));
    }
}
