//! Give this app the settings a normal launch has, whatever launched it.
//!
//! An update started from the phone runs in a helper that is given only a short
//! list of environment variables (so the pairing token cannot ride along), and
//! the script it runs started this app with that short list. Every `OLLAMA_*`
//! setting and `CUDA_DEVICE_ORDER` were missing, so the backend this app started
//! could not load the big model (measured 2026-12-31). The updater now puts
//! them back, and so does the app itself, as the very first thing it does - so a
//! launch from an installer, an older updater or any other program is repaired
//! too, and an app already running that way is fixed by its next restart.
//!
//! Only what is MISSING is added, from `CreateEnvironmentBlock` - the list
//! Windows itself would give a new program for this user. A value this process
//! already has is never changed. Values are never logged, only how many.
//!
//! The pairing token: a normal launch gets whatever the owner stored for
//! Windows, and so does this. Atlas does not store its token there (it lives in
//! Credential Manager), and the updater's helper never carries one.

/// Variables that only mean something inside an update run. A backend that
/// inherits one behaves as if it were still inside the updater.
const UPDATE_ONLY: &[&str] = &[
    "JARVIS_INSIDE_PATCHER",
    "JARVIS_UPDATE_AUTOMATIC",
    "JARVIS_UPDATE_RELEASE_COMMIT",
    "JARVIS_UPDATE_RELEASE_VERSION",
    "JARVIS_UPDATE_RELEASE_SOURCE_SIGNATURE",
];

/// One `NAME=value` entry of a Windows environment block. Names that start with
/// `=` are the per-drive current folders and are not settings.
#[cfg_attr(not(windows), allow(dead_code))]
fn split_entry(entry: &[u16]) -> Option<(Vec<u16>, Vec<u16>)> {
    let at = entry.iter().position(|&c| c == u16::from(b'='))?;
    if at == 0 {
        return None;
    }
    Some((entry[..at].to_vec(), entry[at + 1..].to_vec()))
}

/// Splits a whole block: entries end with a NUL, the block with an empty entry.
#[cfg_attr(not(windows), allow(dead_code))]
fn parse_block(block: &[u16]) -> Vec<(Vec<u16>, Vec<u16>)> {
    block
        .split(|&c| c == 0)
        .take_while(|e| !e.is_empty())
        .filter_map(split_entry)
        .collect()
}

/// Reads this user's environment block from Windows. `None` if Windows would
/// not give it, in which case nothing is changed.
#[cfg(windows)]
fn user_block() -> Option<Vec<(Vec<u16>, Vec<u16>)>> {
    use windows_sys::Win32::Foundation::{CloseHandle, HANDLE};
    use windows_sys::Win32::Security::{TOKEN_DUPLICATE, TOKEN_QUERY};
    use windows_sys::Win32::System::Environment::{
        CreateEnvironmentBlock, DestroyEnvironmentBlock,
    };
    use windows_sys::Win32::System::Threading::{GetCurrentProcess, OpenProcessToken};

    let mut token: HANDLE = std::ptr::null_mut();
    // SAFETY: an out-pointer to a local handle, closed below.
    if unsafe {
        OpenProcessToken(
            GetCurrentProcess(),
            TOKEN_QUERY | TOKEN_DUPLICATE,
            &mut token,
        )
    } == 0
    {
        return None;
    }
    let mut block: *mut core::ffi::c_void = std::ptr::null_mut();
    // SAFETY: `block` receives a block we free below; FALSE: do not copy this
    // process's own (stripped) variables into it.
    let ok = unsafe { CreateEnvironmentBlock(&mut block, token, 0) };
    // SAFETY: opened above, closed once.
    unsafe { CloseHandle(token) };
    if ok == 0 || block.is_null() {
        return None;
    }
    let words = block.cast::<u16>();
    let mut len = 0usize;
    // SAFETY: Windows ends the block with two NULs, so reading up to them stays
    // inside it.
    unsafe {
        while *words.add(len) != 0 {
            while *words.add(len) != 0 {
                len += 1;
            }
            len += 1;
        }
    }
    // SAFETY: `len` words were just read from this block.
    let out = parse_block(unsafe { std::slice::from_raw_parts(words, len) });
    // SAFETY: the block came from CreateEnvironmentBlock and is freed once.
    unsafe { DestroyEnvironmentBlock(block) };
    Some(out)
}

/// Add every setting a normal launch would have and this process lacks, and
/// drop update-only markers. Call before any thread is started.
#[cfg(windows)]
pub fn restore() -> usize {
    use std::os::windows::ffi::OsStringExt;

    let Some(entries) = user_block() else {
        return 0;
    };
    let entries: Vec<(std::ffi::OsString, std::ffi::OsString)> = entries
        .into_iter()
        .map(|(n, v)| {
            (
                std::ffi::OsString::from_wide(&n),
                std::ffi::OsString::from_wide(&v),
            )
        })
        .collect();
    for name in UPDATE_ONLY {
        if !entries.iter().any(|(n, _)| n.eq_ignore_ascii_case(name)) {
            std::env::remove_var(name);
        }
    }
    let mut added = 0;
    for (name, value) in entries {
        // Windows compares names without regard to case, as `var_os` does.
        if std::env::var_os(&name).is_none() {
            std::env::set_var(&name, &value);
            added += 1;
        }
    }
    added
}

#[cfg(not(windows))]
pub fn restore() -> usize {
    0
}

#[cfg(test)]
mod tests {
    use super::*;

    fn wide(s: &str) -> Vec<u16> {
        s.encode_utf16().collect()
    }

    #[test]
    fn a_block_splits_into_names_and_values() {
        let block = wide("=C:=C:\\x\0OLLAMA_URL=http://127.0.0.1:11450\0A=b=c\0\0");
        let got = parse_block(&block);
        assert_eq!(
            got,
            vec![
                (wide("OLLAMA_URL"), wide("http://127.0.0.1:11450")),
                (wide("A"), wide("b=c")),
            ]
        );
    }

    #[test]
    fn the_update_markers_are_the_ones_the_updater_sets() {
        assert!(UPDATE_ONLY.contains(&"JARVIS_INSIDE_PATCHER"));
    }

    /// Windows always has SystemRoot in a new program's environment.
    #[cfg(windows)]
    #[test]
    fn windows_hands_back_this_users_environment() {
        let entries = user_block().expect("an environment block");
        assert!(entries
            .iter()
            .any(|(n, _)| String::from_utf16_lossy(n).eq_ignore_ascii_case("SystemRoot")));
    }
}
