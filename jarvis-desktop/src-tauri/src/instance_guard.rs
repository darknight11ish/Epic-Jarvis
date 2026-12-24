//! One copy of the app, even when the single-instance plugin cannot tell.
//!
//! The plugin takes a named lock, then looks for the first copy's hidden
//! window. When the lock exists but the window does not (the first copy is
//! still starting, or is closing), it carries on and runs a SECOND full app -
//! which keeps the lock and never makes a window, so every later launch starts
//! another copy too (field test 2026-12-23). So before the app is built, wait
//! until the other copy is either ready or gone.

use std::time::{Duration, Instant};

use windows_sys::Win32::Foundation::{CloseHandle, HANDLE};
use windows_sys::Win32::System::Threading::{
    CreateMutexW, OpenMutexW, ReleaseMutex, WaitForSingleObject,
};
use windows_sys::Win32::UI::WindowsAndMessaging::FindWindowW;

/// How long a launch waits for another copy to finish starting or closing.
const WAIT: Duration = Duration::from_secs(15);
const SYNCHRONIZE: u32 = 0x0010_0000;

/// Held while this copy starts, so two launches cannot pass the check together.
pub struct Starting(HANDLE);

// SAFETY: it only moves into Tauri's setup closure, which runs on the same main
// thread that made it, as releasing a mutex needs.
unsafe impl Send for Starting {}

impl Starting {
    /// Call once the plugins are set up, on the thread that made it.
    pub fn done(self) {
        drop(self);
    }
}

impl Drop for Starting {
    fn drop(&mut self) {
        // SAFETY: a handle this type created and still owns.
        unsafe {
            ReleaseMutex(self.0);
            CloseHandle(self.0);
        }
    }
}

fn wide(text: &str) -> Vec<u16> {
    text.encode_utf16().chain([0]).collect()
}

fn lock_exists(name: &str) -> bool {
    // SAFETY: a NUL-ended name; the handle is closed at once.
    unsafe {
        let handle = OpenMutexW(SYNCHRONIZE, 0, wide(name).as_ptr());
        if handle.is_null() {
            return false;
        }
        CloseHandle(handle);
        true
    }
}

fn window_exists(class: &str, title: &str) -> bool {
    // SAFETY: two NUL-ended strings.
    unsafe { !FindWindowW(wide(class).as_ptr(), wide(title).as_ptr()).is_null() }
}

/// `Some` when this launch may go on: no other copy holds the lock, or the one
/// that does is ready to be told about this launch. `None` when a copy holds
/// the lock and never became ready, so this one must stop.
///
/// The names are the plugin's own (`<identifier>-sim`, `-sic`, `-siw`).
pub fn enter(identifier: &str) -> Option<Starting> {
    enter_within(identifier, WAIT)
}

fn enter_within(identifier: &str, wait: Duration) -> Option<Starting> {
    let boot = wide(&format!("{identifier}-boot"));
    // SAFETY: a NUL-ended name; the handle lives in `Starting`.
    let starting = unsafe {
        let handle = CreateMutexW(std::ptr::null(), 0, boot.as_ptr());
        // A copy that hangs while starting must not stop every later launch,
        // so a timeout goes on to the checks below.
        WaitForSingleObject(handle, wait.as_millis() as u32);
        Starting(handle)
    };
    let lock = format!("{identifier}-sim");
    let class = format!("{identifier}-sic");
    let title = format!("{identifier}-siw");
    let began = Instant::now();
    loop {
        if !lock_exists(&lock) || window_exists(&class, &title) {
            return Some(starting);
        }
        if began.elapsed() >= wait {
            return None;
        }
        std::thread::sleep(Duration::from_millis(100));
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A lock with no window, as a copy that is closing leaves it.
    fn hold(identifier: &str) -> Starting {
        let name = wide(&format!("{identifier}-sim"));
        // SAFETY: a NUL-ended name; the handle lives in `Starting`.
        Starting(unsafe { CreateMutexW(std::ptr::null(), 1, name.as_ptr()) })
    }

    fn id(tag: &str) -> String {
        format!("jarvis-guard-test-{tag}-{}", std::process::id())
    }

    #[test]
    fn a_launch_goes_on_when_no_copy_holds_the_lock() {
        assert!(enter_within(&id("free"), Duration::from_millis(300)).is_some());
    }

    #[test]
    fn a_launch_stops_when_a_copy_holds_the_lock_and_never_gets_a_window() {
        let name = id("stuck");
        let _other = hold(&name);
        assert!(enter_within(&name, Duration::from_millis(300)).is_none());
    }

    #[test]
    fn a_launch_waits_for_a_closing_copy_to_go() {
        let name = id("closing");
        let held = std::mem::ManuallyDrop::new(hold(&name));
        let other = held.0 as usize;
        let closer = std::thread::spawn(move || {
            std::thread::sleep(Duration::from_millis(300));
            // SAFETY: the handle made above, closed once.
            unsafe { CloseHandle(other as HANDLE) };
        });
        // The lock is gone only once that handle is closed.
        assert!(enter_within(&name, Duration::from_secs(5)).is_some());
        closer.join().expect("closer");
    }
}
