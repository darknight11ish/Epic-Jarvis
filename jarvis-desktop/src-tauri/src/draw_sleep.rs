//! Tells a window that is hidden or minimised to stop drawing (2026-12-22:
//! measured on the owner's PC, the app used a whole core while minimised).
//!
//! WebView2 does not notice by itself that its window went away, and Tauri's
//! own `hide` leaves the page believing it is visible. Telling WebView2
//! outright would also slow the page's timers, which a hidden bar relies on,
//! so only the drawing is told: the faces, the Galaxy and the endless CSS
//! animations read `window.__jarvisAsleep`.

use std::collections::HashMap;
use std::time::Duration;

use tauri::{AppHandle, Manager};

/// How often the windows are looked at. Also the longest a face stays still
/// after its window comes back.
const EVERY: Duration = Duration::from_millis(400);

fn asleep(visible: bool, minimised: bool) -> bool {
    !visible || minimised
}

/// What a page is told. Fixed words and one boolean, nothing from outside.
fn script(asleep: bool) -> String {
    format!(
        "window.__jarvisAsleep={asleep};\
         document.documentElement.classList.toggle('jarvis-asleep',{asleep});\
         window.dispatchEvent(new Event('jarvis-asleep'));"
    )
}

/// Tells one window it is back, at the moment it is shown, instead of up to
/// [`EVERY`] later. The watch below says it again on its next look, which
/// changes nothing.
pub(crate) fn wake(window: &tauri::WebviewWindow) {
    let _ = window.eval(script(false));
}

pub fn start(app: AppHandle) {
    tauri::async_runtime::spawn(async move {
        let mut was: HashMap<String, bool> = HashMap::new();
        loop {
            tokio::time::sleep(EVERY).await;
            crate::windows::tidy_quickbar(&app);
            for (label, window) in app.webview_windows() {
                let now = asleep(
                    window.is_visible().unwrap_or(true),
                    window.is_minimized().unwrap_or(false),
                );
                // Said again while asleep, so a page that reloaded out of
                // sight hears it too; said once on waking.
                if now || was.get(&label) == Some(&true) {
                    let _ = window.eval(script(now));
                }
                was.insert(label, now);
            }
        }
    });
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hidden_or_minimised_is_asleep() {
        assert!(asleep(false, false));
        assert!(asleep(true, true));
        assert!(!asleep(true, false));
        assert!(script(true).starts_with("window.__jarvisAsleep=true;"));
        assert!(script(false).contains("toggle('jarvis-asleep',false)"));
    }
}
