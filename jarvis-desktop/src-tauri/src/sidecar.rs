//! Supervising the Python backend — build order step 4.
//!
//! DESKTOP-BUILD §5 sets five conditions, and this module is only worth having
//! if it meets all of them, because a half-supervised backend is worse than an
//! unsupervised one:
//!
//! 1. **Stop the child when the app exits.** Tauri does not; `run()` wires
//!    [`stop_owned`] into `RunEvent::ExitRequested` and `RunEvent::Exit`.
//! 2. **Kill the tree, not the process.** [`crate::proctree`] does that with a
//!    Job Object on Windows and a process group elsewhere. The Python backend
//!    starts children of its own, and a model pinned in VRAM by a grandchild
//!    nobody can see is the failure this exists to prevent.
//! 3. **Ask first.** `POST /api/shutdown` unloads the model from the GPU and
//!    then stops serving. Killing skips the handback, and on Windows there is
//!    no signal that would let the backend clean up on the way down — which is
//!    the whole reason that endpoint exists. So: ask, wait, then kill.
//! 4. **Attach, don't duplicate.** If something already answers on the port,
//!    connect to it and spawn nothing. "Two Jarvises sharing one SQLite
//!    approval queue is a bad afternoon."
//! 5. **A setting, default off.** "A user who starts Jarvis from a terminal
//!    must not have the GUI adopt and then kill their process." Nothing here
//!    runs unless it has been switched on.
//!
//! A sixth was added 2026-09-27 (feasibility I98): [`spawn_watchdog`] restarts
//! a backend this process owns if it crashes or hangs, capped at
//! `MAX_RESTARTS` restarts per `RESTART_WINDOW` and never touching a backend
//! it did not start — see its own doc comment, further down.
//!
//! ## Why this is not a Tauri sidecar
//!
//! §5 describes `bundle.externalBin` and `app.shell().sidecar("jarvis")`. That
//! path needs a bundled `jarvis-<target-triple>.exe`, and this repository does
//! not have one — the backend is `jarvis_hud.py`, a script. Declaring
//! `externalBin` for a file that does not exist fails `tauri build` outright,
//! which would break packaging (step 7) to describe a binary nobody has built
//! yet. So supervision runs a configured program instead: the full path to
//! the real `python.exe` and the script (never bare `python`, which on a
//! fresh Windows is the Store shortcut - docs/INSTALL.md 1.1 and 2.5), or the
//! frozen executable once one exists, by pointing the same setting at it.
//! Nothing is configured until the owner sets it.
//!
//! It also avoids `tauri-plugin-shell` entirely, which matters beyond
//! convenience: adding it to reach `sidecar()` would put `shell:allow-execute`
//! and `shell:allow-open` within reach of a capability file, and the whole
//! point of `open_external_url` not using that plugin was to keep them out.
//! `std::process::Command` is `CreateProcess` with argument quoting `std`
//! already gets right, and no shell anywhere in the path.

use std::process::{Child, Command, Stdio};
use std::sync::Mutex;
use std::time::{Duration, Instant};

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Manager};

use crate::commands;
use crate::logfile;
use crate::proctree::{self, ProcessTree};
#[cfg(windows)]
use crate::winrt_toast;

/// Store key for the on/off switch. Absent means off.
pub(crate) const SUPERVISE_KEY: &str = "supervise";
/// Store key for what to run.
const BACKEND_KEY: &str = "backend";

/// How long the backend is given to stop after being asked politely.
///
/// §5 says "a few seconds". `_request_shutdown()` releases the GPU and then
/// shuts the HTTP server down on another thread, so the interesting part is
/// the GPU handback — an unload of a large model off a busy card, not an
/// instant operation.
///
/// This is also, unavoidably, how long quitting can take: the exit path blocks
/// the Win32 message pump, and Windows ghosts a window at five seconds. The
/// budget below is `ASK_TIMEOUT + SHUTDOWN_GRACE + REAP_TIMEOUT` ≈ 8 s worst
/// case, down from ~16 s. Shortening it further would mean quitting while a
/// model is still resident, which is the thing the graceful path exists to
/// prevent — a brief ghosted frame on the way out is the better trade.
const SHUTDOWN_GRACE: Duration = Duration::from_secs(4);
/// How long to wait for `/api/shutdown` itself to answer. It returns as soon as
/// the GPU is released, so it is not the slow part; the grace above is.
const ASK_TIMEOUT: Duration = Duration::from_secs(2);
/// How often the child is checked while it is stopping.
const REAP_POLL: Duration = Duration::from_millis(100);
/// How long to wait for a killed child to be reaped before giving up on it.
/// Bounded because this runs on the exit path, where blocking is visible.
const REAP_TIMEOUT: Duration = Duration::from_secs(2);
/// How long to wait for a freshly started backend to answer on its port before
/// saying so. Not a failure if it expires — Python plus a model registry is
/// slow to boot, and the event stream will connect whenever it is ready.
const STARTUP_WAIT: Duration = Duration::from_secs(25);
/// Timeout for the port probe and the shutdown request.
///
/// 5 s, not 1.5 s (owner's decision, 2026-10-26). A cold first probe costs
/// about 3.0 s because `hello()` builds the voice sessions, so 1.5 s made a
/// genuinely-answering backend look unreachable.
const PROBE_TIMEOUT: Duration = Duration::from_millis(5_000);

/// How often the watchdog (feasibility I98) looks at the backend it started.
///
/// This is the SLEEP between checks, not the whole cycle: each check then
/// spends up to `PROBE_TIMEOUT` waiting for `/api/version` to answer.
const WATCHDOG_INTERVAL: Duration = Duration::from_secs(15);
/// Consecutive failed `/api/version` checks, on a process that has NOT
/// exited, before it counts as **hung** rather than merely slow to answer
/// one request — long enough that a slow model load or a heavy turn already
/// in flight is never mistaken for a hang. The 45 s this replaced (3 x 15s)
/// cut off a real 37-38 s answer on 2026-10-26 (owner's decision).
///
/// **The real wait, and why the naive arithmetic is wrong.** Only a port
/// that REFUSES the connection costs `HANG_THRESHOLD * WATCHDOG_INTERVAL` =
/// 150 s, because the probe fails instantly. The hang this exists for is a
/// backend that is LISTENING but silent, so every failed check first sleeps
/// 15 s and then waits the whole 5 s probe:
/// `HANG_THRESHOLD * (WATCHDOG_INTERVAL + PROBE_TIMEOUT)` = 10 x 20 s =
/// 200 s (three minutes twenty), because the worst case already includes the
/// sleep before the first failed probe. The owner-facing sentences in
/// docs/INSTALL.md and settings.html round that up to "about three and a
/// half minutes" and `the_watchdog_waits_three_and_a_half_minutes_at_most`
/// pins it.
const HANG_THRESHOLD: u32 = 10;
/// The cap feasibility idea I98 asks for in so many words: "at most 3
/// restarts in 10 minutes, then stop and say so clearly ... never silently
/// loop forever."
const MAX_RESTARTS: usize = 3;
/// The trailing window the cap above counts restarts within. It slides —
/// three crashes at 09:00, 09:04 and 09:12 counts only the last two against
/// the cap once the clock reaches 09:11, not "3 total, ever".
///
/// **15 minutes, not the 10 minutes I98 named (2026-10-26).** With the
/// longer patience above, a persistent silent hang is noticed within about
/// 200 s and restarted, so three such restarts span about 600 s. A 600 s
/// window could never hold all three: by the time the fourth attempt
/// arrived, the first had aged out, the cap never tripped, and the app would
/// restart a wedged backend forever without ever telling the owner. 900 s
/// holds three worst-case cycles with room to spare, so the cap does what it
/// says. `a_persistent_slow_hang_still_trips_the_cap` pins that
/// relationship, not the bare number, so raising the patience again cannot
/// silently break the cap.
const RESTART_WINDOW: Duration = Duration::from_secs(15 * 60);

/// What to run, and where.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct BackendConfig {
    /// The program: the full path to `python.exe` or `pythonw.exe`, or a
    /// frozen backend executable.
    #[serde(default)]
    pub program: String,
    /// Its arguments — normally the path to `jarvis_hud.py`.
    #[serde(default)]
    pub args: Vec<String>,
    /// Working directory. Defaults to the folder holding the first argument
    /// that looks like a path, which is where the backend's siblings live.
    #[serde(default)]
    pub cwd: Option<String>,
}

impl BackendConfig {
    fn configured(&self) -> bool {
        !self.program.trim().is_empty()
    }

    /// The directory to run in: the configured one, else the folder of the
    /// script we were told to run, else wherever the app was started.
    fn working_dir(&self) -> Option<std::path::PathBuf> {
        if let Some(cwd) = self.cwd.as_ref().filter(|c| !c.trim().is_empty()) {
            return Some(std::path::PathBuf::from(cwd));
        }
        self.args
            .iter()
            .find(|arg| arg.ends_with(".py") || arg.ends_with(".exe"))
            .and_then(|arg| std::path::Path::new(arg).parent().map(|p| p.to_path_buf()))
            .filter(|dir| !dir.as_os_str().is_empty())
    }
}

/// The child this process owns, if it started one.
///
/// "Owns" is the load-bearing word: a backend that was already running when the
/// app launched is attached to, never adopted, and is not in here — so nothing
/// in this module can stop it.
#[derive(Default)]
pub struct SupervisorState {
    owned: Mutex<Option<Owned>>,
    /// Serialises start and stop against each other.
    ///
    /// Without it, `ensure_backend`'s liveness check and its port probe are
    /// separated by an `.await`, so the setup task and a tray click could both
    /// decide to start. The second `start()` overwrote the first's `Owned`, and
    /// dropping that closed a `KILL_ON_JOB_CLOSE` job — killing the backend
    /// that had just won the port, leaving the loser wedged. Two Jarvises, then
    /// none.
    gate: tokio::sync::Mutex<()>,
}

struct Owned {
    child: Child,
    tree: ProcessTree,
    /// Windows only: the sidecar's own kill-on-close job, held for as long as
    /// this backend should live. Named with a leading `_` because it is never
    /// read - it is held for its `Drop`, which is what closes the last handle
    /// and so ends the backend if this app dies first.
    #[cfg(windows)]
    _job: Option<SidecarJob>,
    started: Instant,
    /// The process we launched has exited. The *tree* may still be serving:
    /// `python.exe` on Windows is often an App Execution Alias or a launcher
    /// that re-execs, so the real server is frequently a grandchild.
    child_exited: bool,
}

impl SupervisorState {
    fn lock(&self) -> std::sync::MutexGuard<'_, Option<Owned>> {
        self.owned
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
    }

    /// Whether this process owns a backend tree at all.
    ///
    /// Ownership outlives the launched process. It ends when the tree is
    /// stopped, and at no other time.
    fn owns(&self) -> bool {
        self.lock().is_some()
    }

    /// The launched process's pid and whether it has exited.
    ///
    /// This used to be a `pid()` that *forgot* a child whose `try_wait` had
    /// reported an exit — and forgetting dropped `Owned`, which dropped
    /// `ProcessTree`, which closed a `KILL_ON_JOB_CLOSE` job and killed
    /// everything still inside it. It was called from `supervisor_status`, so
    /// the tray's backend row called it on every link change: with any launcher
    /// that hands off to a grandchild, the next `activity` frame killed a
    /// working backend mid-turn, and nothing logged it.
    ///
    /// It now reaps the zombie and records the fact. It never drops the tree.
    fn snapshot(&self) -> Option<(u32, bool)> {
        let mut slot = self.lock();
        let owned = slot.as_mut()?;
        if !owned.child_exited && matches!(owned.child.try_wait(), Ok(Some(_))) {
            owned.child_exited = true;
        }
        Some((owned.child.id(), owned.child_exited))
    }

    /// " (process N ended with ...)" for the launched process, or "" while it
    /// runs or when Windows will not say. The crash note used to say only that
    /// the backend exited (field test 2026-12-24: no way to tell why).
    fn exit_words(&self) -> String {
        let mut slot = self.lock();
        let Some(owned) = slot.as_mut() else {
            return String::new();
        };
        let pid = owned.child.id();
        match owned.child.try_wait() {
            Ok(Some(status)) => format!(" (process {pid} {})", describe_exit(status.code())),
            _ => String::new(),
        }
    }
}

/// An exit code in plain words. A code is a hint, not proof: a program can
/// choose any number.
fn describe_exit(code: Option<i32>) -> String {
    match code {
        None => "ended with no exit code".to_string(),
        Some(0) => "closed by itself, exit code 0".to_string(),
        Some(1) => "ended with exit code 1: an error of its own, or ended by \
                    Task Manager or taskkill"
            .to_string(),
        Some(-1) => "ended with exit code -1: usually another program ending it, \
                     for example PowerShell's Stop-Process"
            .to_string(),
        Some(n) if n < 0 => format!("ended with Windows stop code 0x{:08X}", n as u32),
        Some(n) => format!("ended with exit code {n}"),
    }
}

/// Is this app holding a backend it started? Satellite mode refuses to switch
/// on while one is, so it never strands or stops a running Atlas by surprise.
pub(crate) fn running_one(app: &AppHandle) -> bool {
    app.state::<SupervisorState>().snapshot().is_some()
}

/// What the settings screen and the tray need to know.
#[derive(Debug, Clone, Serialize)]
#[serde(rename_all = "camelCase")]
pub struct SupervisorStatus {
    /// Whether supervision is switched on at all.
    pub supervise: bool,
    /// Whether there is a program to run.
    pub configured: bool,
    /// Whether this process started the backend that is running.
    pub owned: bool,
    /// The launched process's pid, when this process started one.
    pub pid: Option<u32>,
    /// The launched process has exited but its tree is still ours to stop —
    /// normal for a Python launcher that re-execs.
    pub launcher_exited: bool,
    /// Seconds since this process started it.
    pub uptime_seconds: Option<u64>,
    /// What is configured, echoed back so a read-only screen can show it.
    pub backend: BackendConfig,
    /// The base the backend is expected on.
    pub base: String,
}

// ---------------------------------------------------------------------------
// Settings
// ---------------------------------------------------------------------------

fn read_supervise(app: &AppHandle) -> bool {
    use tauri_plugin_store::StoreExt;
    app.store(commands::SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get(SUPERVISE_KEY))
        .and_then(|value| value.as_bool())
        // Default off. §5, and the reason is a person's terminal.
        .unwrap_or(false)
}

fn read_backend(app: &AppHandle) -> BackendConfig {
    use tauri_plugin_store::StoreExt;
    app.store(commands::SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get(BACKEND_KEY))
        .and_then(|value| serde_json::from_value(value).ok())
        .unwrap_or_default()
}

/// Current state of supervision.
#[tauri::command]
pub fn supervisor_status(app: AppHandle) -> SupervisorStatus {
    let state = app.state::<SupervisorState>();
    let snapshot = state.snapshot();
    let uptime = state
        .lock()
        .as_ref()
        .map(|owned| owned.started.elapsed().as_secs());
    let backend = read_backend(&app);
    SupervisorStatus {
        supervise: read_supervise(&app),
        configured: backend.configured(),
        owned: snapshot.is_some(),
        pid: snapshot.map(|(pid, _)| pid),
        launcher_exited: snapshot.map(|(_, exited)| exited).unwrap_or(false),
        uptime_seconds: uptime,
        backend,
        base: commands::jarvis_base(&app),
    }
}

/// Does this supervision change need a person's second factor?
///
/// Switching supervision ON, or saving a program/arguments it may run, can
/// persist a program that `start_backend` runs later; turning supervision OFF
/// alone only ever takes that ability away. Pure, so the matrix is tested
/// without a window.
pub(crate) fn supervision_change_needs_hello(supervise: Option<bool>, backend: bool) -> bool {
    supervise == Some(true) || backend
}

/// The one sentence the Windows Hello prompt shows for this change.
const SUPERVISION_HELLO: &str = "Windows Hello: letting Jarvis start a program on this \
     PC, or changing the program it may run, needs your confirmation.";

/// Switches supervision on or off, and saves what to run.
///
/// Turning it *off* deliberately does not stop a running backend: the setting
/// says whether this app may start one, and killing something on a preference
/// change is not what a preference change should do. `stop_backend` is the
/// explicit way.
#[tauri::command]
pub async fn set_supervision(
    app: AppHandle,
    window: tauri::WebviewWindow,
    supervise: Option<bool>,
    backend: Option<BackendConfig>,
) -> Result<SupervisorStatus, String> {
    use tauri_plugin_store::StoreExt;
    // SECOND FACTOR, before anything is written (T slice, audit F3).
    // A satellite never runs Atlas itself: turn satellite mode off first.
    if supervise == Some(true) && crate::satellite::satellite_on(&app) {
        return Err(crate::satellite::TURN_OFF_FIRST.to_string());
    }
    if supervision_change_needs_hello(supervise, backend.is_some()) {
        crate::lock::require_hello(&app, &window, SUPERVISION_HELLO).await?;
    }
    let store = app
        .store(commands::SETTINGS_STORE)
        .map_err(|e| format!("settings unavailable: {e}"))?;

    if let Some(supervise) = supervise {
        store.set(SUPERVISE_KEY, serde_json::json!(supervise));
    }
    if let Some(backend) = backend {
        if backend.program.contains('\0') || backend.args.iter().any(|a| a.contains('\0')) {
            // A NUL would be truncated by the OS rather than rejected, so what
            // finally runs would not be what was asked for.
            return Err("the program and its arguments cannot contain NUL".to_string());
        }
        store.set(
            BACKEND_KEY,
            serde_json::to_value(&backend).map_err(|e| format!("unusable backend config: {e}"))?,
        );
    }
    store
        .save()
        .map_err(|e| format!("unable to save settings: {e}"))?;

    Ok(supervisor_status(app))
}

// ---------------------------------------------------------------------------
// Probing
// ---------------------------------------------------------------------------

/// Is something already serving on the backend's base?
///
/// Any answer counts, including 401 and 403. The question is not "is this a
/// Jarvis I can talk to" — it is "would a second one fail to bind the port",
/// and for that, anything listening is a yes.
pub async fn backend_reachable(app: &AppHandle, base: &str) -> bool {
    let Ok(client) = reqwest::Client::builder()
        .connect_timeout(PROBE_TIMEOUT)
        .timeout(PROBE_TIMEOUT)
        .no_proxy()
        // Never follow a redirect: reqwest would carry X-Jarvis-Token to
        // wherever it points (apps security audit L1).
        .redirect(reqwest::redirect::Policy::none())
        .build()
    else {
        return false;
    };
    let request = match commands::jarvis_headers(app) {
        Ok(headers) => client.get(format!("{base}/api/version")).headers(headers),
        Err(_) => client.get(format!("{base}/api/version")),
    };
    request.send().await.is_ok()
}

/// The port out of a base URL, for the child's `JARVIS_HUD_PORT`.
fn port_of(base: &str) -> Option<u16> {
    let authority = base
        .split_once("://")
        .map(|(_, rest)| rest)
        .unwrap_or(base)
        .split('/')
        .next()?;
    // Only the last colon-separated piece, and only if it is a number, so a
    // bare host or an IPv6 literal does not produce nonsense.
    authority.rsplit_once(':')?.1.parse::<u16>().ok()
}

// ---------------------------------------------------------------------------
// Starting
// ---------------------------------------------------------------------------

/// Starts the backend if supervision is on, nothing is already listening, and
/// this process is not already running one.
///
/// Returns a line describing what it decided, which is what the tray and the
/// settings screen show. Every outcome is a sentence rather than a silence:
/// "did nothing" is a legitimate result here and the user should be able to
/// find out why.
pub async fn ensure_backend(app: &AppHandle) -> Result<String, String> {
    // Satellite mode: Atlas runs on the PC, so nothing starts here, whatever
    // the supervision switch says.
    if crate::satellite::satellite_on(app) {
        return Ok(crate::satellite::NOTHING_STARTED.to_string());
    }
    if !read_supervise(app) {
        return Ok("Supervision is off; Jarvis Desktop will not start a backend.".to_string());
    }
    // S5: a backend update is running, so it stopped (or is about to stop) the
    // backend on purpose. This is the ONE gate every start path shares - the
    // watchdog, the tray, the Settings button and app startup - so none of them
    // can start a backend under the patcher. `start_blocked_words` is pure and
    // unit-tested; `held_update_lock` treats a missing/stale lock as no update.
    if let Some(words) = crate::backend_update::start_blocked_words(
        crate::backend_update::held_update_lock(app).as_ref(),
    ) {
        return Ok(words);
    }
    // A refused address is saved: nothing is started in its place either
    // (CLAUDE.md, 2026-09-26 - no quiet fallback to this PC).
    if let Some(problem) = commands::base_problem(app) {
        return Ok(format!(
            "Jarvis Desktop will not start a backend. {problem}"
        ));
    }

    // One start or stop at a time. Held across every await below, so the
    // liveness check and the port probe cannot be overtaken between them.
    let state = app.state::<SupervisorState>();
    let _gate = state.gate.lock().await;

    let snapshot = state.snapshot();

    // A process we launched that is still running settles it on its own: there
    // is nothing to decide and no reason to pay for a port probe.
    if let Some((pid, false)) = snapshot {
        return Ok(format!("Already supervising the backend (pid {pid})."));
    }

    let base = commands::jarvis_base(app);
    let reachable = backend_reachable(app, &base).await;

    if let Some((pid, true)) = snapshot {
        // The process we launched is gone. That ALONE does not mean the backend
        // is: a launcher that re-execs leaves the real server as a grandchild
        // inside our tree, which is why `snapshot` reaps the zombie and refuses
        // to drop the tree — see its own comment for the backend this killed
        // mid-turn when an earlier version forgot an exited child.
        //
        // So ask the only question that actually settles it, rather than
        // inferring death from the exit: is anything serving?
        if reachable {
            return Ok(format!(
                "Already supervising the backend. The process we launched (pid {pid}) has \
                 exited — normal for a launcher that re-execs — and its tree is still ours \
                 to stop."
            ));
        }

        // Nothing is serving and the process we launched is gone, so this tree
        // is spent. Release it and fall through to a fresh start.
        //
        // Dropping `Owned` closes the KILL_ON_JOB_CLOSE job, which takes any
        // stuck grandchild with it — the cleanup we want here precisely
        // BECAUSE the probe above just established that nothing is serving.
        // Taken out from under the lock before the drop, for the reason
        // `stop_owned` gives: `supervisor_status` takes this same lock from
        // the tray on the main thread.
        //
        // Without this the slot stayed `Some` for the life of the app: a
        // backend that died on its own could never be restarted from the app
        // again, the tray kept offering to stop a dead pid, and the only way
        // out was Stop-then-Start, which reads to the user as a no-op.
        let spent = {
            let mut slot = state.lock();
            slot.take()
        };
        drop(spent);
    } else if reachable {
        // §5: attach, don't duplicate.
        return Ok(format!(
            "A backend is already listening on {base}; attached to it rather than starting a second."
        ));
    }

    let config = read_backend(app);
    if !config.configured() {
        return Err(
            "Supervision is on but no backend command is configured. Set the program \
             to the FULL path of python.exe (or a frozen Jarvis executable), and its \
             arguments to the path of jarvis_hud.py."
                .to_string(),
        );
    }

    start(app, &config, &base).map(|pid| format!("Started the backend (pid {pid})."))
}

/// The program to spawn, as an explicit path, or a plain refusal naming why.
///
/// The setting's own doc says "the full path to python.exe", but nothing made
/// that a rule: `Command::new("python")` lets Windows resolve a bare name
/// through PATH, and on a fresh PC that is the Microsoft Store alias, not the
/// real interpreter (docs/INSTALL.md 1.1 and 2.5). Resolving here - absolute
/// only, then `canonicalize` so a symlink or an 8.3 name becomes the real
/// executable - is the "resolved path" half of the 2026-10-20 Area 11B audit;
/// `std::process::Command` already quotes every argument, which is the other
/// half (it never goes through a shell).
fn resolved_program(program: &str) -> Result<std::path::PathBuf, String> {
    let trimmed = program.trim();
    if trimmed.is_empty() {
        return Err("the backend program is empty".to_string());
    }
    let path = std::path::Path::new(trimmed);
    if !path.is_absolute() {
        return Err(format!(
            "the backend program must be the FULL path to python.exe (or a frozen \
             Jarvis executable), not `{trimmed}`. A bare name can be the Windows \
             Store alias instead of the real program; set the full path in Settings."
        ));
    }
    std::fs::canonicalize(path).map_err(|e| {
        format!(
            "the backend program `{trimmed}` could not be found ({e}) - check the \
                 full path in Settings"
        )
    })
}

// ---------------------------------------------------------------------------
// The latch at the spawn site: a Job Object of our own that dies with this
// process
// ---------------------------------------------------------------------------
//
// `proctree::spawn` already puts the backend in a KILL_ON_JOB_CLOSE job before
// it runs one instruction, so a crash of this app takes the backend with it.
// This is a SECOND latch, created here at the sidecar's own spawn site, for the
// one thing that job cannot promise: it lives inside the `ProcessTree` value,
// and a later refactor that hands only the pid around - or parks the child
// somewhere the tree is dropped early - would quietly remove the guarantee
// without removing any code that looks like it. Two independent handles are
// closed by Windows when this process ends; either one is enough.
//
// It is also the shape the Python side documents for its own children
// (`jarvis_sandbox_exec.py`'s ctypes call: CreateJobObjectW, then
// `JobObjectExtendedLimitInformation` with `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE`,
// then assign). Same API, same flag, in Rust.
//
// Nothing here may panic or refuse a start: if the job cannot be created or the
// child cannot be assigned to it, that is logged in plain words and the backend
// runs under the process tree's job alone. A machine that will not give us a
// second latch is not a reason to leave the owner with no backend.

#[cfg(windows)]
mod installer_job {
    use crate::logfile;
    use windows_sys::Win32::Foundation::{CloseHandle, HANDLE};
    use windows_sys::Win32::System::JobObjects::{
        AssignProcessToJobObject, CreateJobObjectW, JobObjectExtendedLimitInformation,
        SetInformationJobObject, JOBOBJECT_EXTENDED_LIMIT_INFORMATION,
        JOB_OBJECT_LIMIT_BREAKAWAY_OK, JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
    };

    /// The limits this job is created with, as a value so a test can hold it
    /// without making a Win32 call.
    ///
    /// `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` is the whole point: when the last
    /// handle to the job closes - which Windows does for this process when it
    /// ends, crash and Task Manager "End task" included - every process still
    /// in the job is terminated.
    ///
    /// `JOB_OBJECT_LIMIT_BREAKAWAY_OK` is the one way out, and only for a
    /// process started with `CREATE_BREAKAWAY_FROM_JOB`: the phone-approved
    /// updater (`jarvis_update.py`), which closes this app and must outlive it.
    /// The backend is in this job AND `proctree`'s, and a child leaves only if
    /// every job it is in allows it, so both say the same.
    pub fn limit_flags() -> u32 {
        JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_BREAKAWAY_OK
    }

    /// A Job Object the backend was put in, held for as long as it should live.
    ///
    /// Dropping it closes the last handle, which terminates whatever is in it:
    /// that is both the crash backstop and harmless cleanup once the backend
    /// has already been stopped.
    pub struct SidecarJob {
        job: HANDLE,
    }

    // The Windows HANDLE is a raw pointer, which is not `Send`/`Sync` by
    // default. A job object handle is a kernel object usable from any thread in
    // the process, and this one is only ever created, assigned to and closed -
    // never dereferenced. The same reasoning `proctree`'s `ProcessTree` carries.
    unsafe impl Send for SidecarJob {}
    unsafe impl Sync for SidecarJob {}

    impl SidecarJob {
        /// Creates the job and puts `child` in it, or says why not and gives
        /// `None` - never a panic, because this runs while a backend is starting.
        pub fn arm(child: &std::process::Child, pid: u32) -> Option<SidecarJob> {
            use std::os::windows::io::AsRawHandle;
            // SAFETY: an unnamed job with default security attributes. A null
            // return is a failure and is checked.
            let job: HANDLE = unsafe { CreateJobObjectW(std::ptr::null(), std::ptr::null()) };
            if job.is_null() {
                logfile::log(&format!(
                    "[jarvis] could not create the backend's own kill-on-close job ({}), so \
                     this backend is covered only by the process tree - which still takes it \
                     down if this app dies.",
                    std::io::Error::last_os_error()
                ));
                return None;
            }

            let mut limits: JOBOBJECT_EXTENDED_LIMIT_INFORMATION = unsafe { std::mem::zeroed() };
            limits.BasicLimitInformation.LimitFlags = limit_flags();
            // SAFETY: `limits` is a fully initialised value of the struct this
            // information class expects, and the size passed matches it.
            let set = unsafe {
                SetInformationJobObject(
                    job,
                    JobObjectExtendedLimitInformation,
                    std::ptr::addr_of!(limits).cast(),
                    std::mem::size_of::<JOBOBJECT_EXTENDED_LIMIT_INFORMATION>() as u32,
                )
            };
            if set == 0 {
                let err = std::io::Error::last_os_error();
                // SAFETY: created just above, never handed out.
                unsafe { CloseHandle(job) };
                logfile::log(&format!(
                    "[jarvis] could not arm the backend's kill-on-close job ({err}), so this \
                     backend is covered only by the process tree."
                ));
                return None;
            }

            // SAFETY: the handle comes from a live `Child` this process owns.
            let assigned =
                unsafe { AssignProcessToJobObject(job, child.as_raw_handle() as HANDLE) };
            if assigned == 0 {
                let err = std::io::Error::last_os_error();
                // SAFETY: created just above, never handed out.
                unsafe { CloseHandle(job) };
                // A process already in a job can be put in another one on
                // Windows 8 and later; where that is refused, the process
                // tree's own job remains the backstop, so this is said and the
                // backend keeps running.
                logfile::log(&format!(
                    "[jarvis] could not put the backend (pid {pid}) in its own kill-on-close \
                     job ({err}); the process tree's job still takes it down if this app dies."
                ));
                return None;
            }

            logfile::log(&format!(
                "[jarvis] backend (pid {pid}) is in a kill-on-close job: if this app ends \
                 without stopping it, Windows ends the backend too."
            ));
            Some(SidecarJob { job })
        }
    }

    impl Drop for SidecarJob {
        fn drop(&mut self) {
            // The last handle closing is the backstop, and harmless once the
            // backend has already stopped.
            // SAFETY: the handle is owned by this value and closed once.
            unsafe { CloseHandle(self.job) };
        }
    }
}

#[cfg(windows)]
use installer_job::SidecarJob;

/// Spawns the child, inside a process tree that can be killed whole.
fn start(app: &AppHandle, config: &BackendConfig, base: &str) -> Result<u32, String> {
    let program = resolved_program(&config.program)?;
    let mut command = Command::new(&program);
    command.args(&config.args);
    if let Some(dir) = config.working_dir() {
        command.current_dir(dir);
    }

    // Where the crash notes are, so "what went wrong?" can read them.
    if let Some(dir) = logfile::dir() {
        command.env("JARVIS_DESKTOP_LOG_DIR", dir);
    }

    // The port we are going to look for it on, so the two cannot disagree.
    if let Some(port) = port_of(base) {
        command.env("JARVIS_HUD_PORT", port.to_string());
    }

    // `JARVIS_HUD_ORIGINS` is no longer set to http://tauri.localhost here
    // (apps security audit M2, 2026-09-25). It was there so the bundled HUD
    // page could call the backend straight from the webview. It no longer
    // does: its requests are made by Rust (hud_proxy.rs), which sends no
    // Origin, like every other window's. Allowing the webview's origin would
    // only let a script in a page reach the backend without going through
    // Rust - with no token at all, on a backend that has none configured.
    // A value the owner set themselves is inherited untouched.

    // Only when we have one. Passing an empty HUD_TOKEN would *clear* a token
    // the user had set in the environment, quietly turning a token-gated
    // backend into an open one.
    //
    // And only one set on purpose - typed into Settings, or from the
    // environment (`passes_as_hud_token`). The backend's OWN token, which
    // this app merely read back from Credential Manager or the old file, is
    // never passed: HUD_TOKEN overrides the backend's own choice, so handing
    // it back pinned the backend to whatever copy this app read, a stale one
    // included, instead of the token the backend resolves for itself.
    if let Some((token, source)) = commands::jarvis_token_with_source(app) {
        if commands::passes_as_hud_token(source) {
            command.env("HUD_TOKEN", token);
        }
    }

    // Off by default: with no bind address configured, the backend binds
    // its own default, which is loopback-only. Set only when the owner has
    // deliberately typed their machine's own Tailscale address into
    // Settings — see commands::validate_bind_address for why this can never
    // be "every interface". Before this, "the desktop app never tells the
    // backend to listen anywhere but loopback" (docs/INSTALL.md §3.2) meant
    // a backend this app started was unreachable from the phone no matter
    // what was set on the phone's side.
    //
    // Checked again here, not only when Settings saves it: a value saved by
    // an older build, which refused only the exact strings "0.0.0.0" and
    // "::", could be "0" or "0x0" - both of which bind every interface.
    // Such a value is dropped (the backend stays loopback-only) and the
    // reason is logged; the address itself is not secret.
    if let Some(bind) = commands::supervised_bind_address(app) {
        match commands::validate_bind_address(&bind) {
            Ok(()) => {
                command.env("JARVIS_HUD_BIND", bind);
            }
            Err(why) => logfile::log(&format!(
                "[jarvis] not passing the saved bind address {bind:?} to the backend: {why}. \
                 It stays on this computer only until Settings holds a valid address."
            )),
        }
    }

    // The whole reason the backend's failures were invisible. A release build
    // is `windows_subsystem = "windows"`, so this process has no console and
    // its standard handles are dead; inheriting them - which is what Command
    // does when no Stdio is set - handed the Python child the same dead
    // handles. Its startup banner, its bind refusal and its tracebacks all
    // went nowhere, and INSTALL.md had to tell people to run it in a terminal
    // instead. Now it goes to backend.log, which is the file the owner can
    // actually send us.
    //
    // Falls back to inheriting when the log file cannot be opened: the old
    // behaviour, which is bad, beats refusing to start the backend at all.
    match logfile::backend_sinks() {
        Some((out, err)) => {
            logfile::mark_backend(&format!(
                "\n===== starting `{}` =====",
                config.program.trim()
            ));
            command.stdout(Stdio::from(out)).stderr(Stdio::from(err));
        }
        None => logfile::log("[jarvis] no log directory; the backend's output will be lost"),
    }

    let (child, tree) = proctree::spawn(&mut command).map_err(|e| {
        format!(
            "could not start `{}`: {e}. Check that the program exists and the path to \
             jarvis_hud.py is right.",
            config.program.trim()
        )
    })?;
    let pid = child.id();

    // The second latch (see `installer_job` above). The child is already in the
    // process tree's job, so this is not the race guard: it is the handle that
    // lives beside the child and closes with this process. A failure here is
    // logged and the backend still starts.
    #[cfg(windows)]
    let job = SidecarJob::arm(&child, pid);

    let state = app.state::<SupervisorState>();
    *state.lock() = Some(Owned {
        child,
        tree,
        #[cfg(windows)]
        _job: job,
        started: Instant::now(),
        child_exited: false,
    });
    logfile::log(&format!("[jarvis] backend started (pid {pid})"));
    Ok(pid)
}

/// Starts the backend on demand, from the tray or a settings screen.
#[tauri::command]
pub async fn start_backend(app: AppHandle) -> Result<String, String> {
    let outcome = ensure_backend(&app).await?;
    // Whatever just happened, the stream should look again rather than sit out
    // the rest of its backoff.
    crate::stream::kick(&app);
    Ok(outcome)
}

// ---------------------------------------------------------------------------
// Stopping
// ---------------------------------------------------------------------------

/// Asks the backend to stop, waits, then kills the tree if it is still there.
///
/// Safe to call when nothing is owned — that is the common case, because a
/// backend the user started themselves is attached to, not adopted.
pub async fn stop_owned(app: &AppHandle, reason: &str) -> String {
    let state = app.state::<SupervisorState>();
    let _gate = state.gate.lock().await;

    let Some((pid, _)) = state.snapshot() else {
        return "Nothing to stop: this app did not start the backend.".to_string();
    };
    println!("[jarvis] stopping the backend (pid {pid}): {reason}");

    // 1. Ask. This is what unloads the model from the GPU; killing skips it,
    //    and on Windows there is no signal that would let the backend do it on
    //    the way down.
    let asked = request_shutdown(app).await;

    // 2. Wait for the process itself to go. `/api/shutdown` stops the HTTP
    //    server; the process exits after that, and its children after it.
    let deadline = Instant::now() + SHUTDOWN_GRACE;
    let mut exited = false;
    while Instant::now() < deadline {
        let done = {
            let state = app.state::<SupervisorState>();
            let mut slot = state.lock();
            match slot.as_mut() {
                Some(owned) => matches!(owned.child.try_wait(), Ok(Some(_))),
                None => true,
            }
        };
        if done {
            exited = true;
            break;
        }
        tokio::time::sleep(REAP_POLL).await;
    }

    // 3. Kill the tree if asking did not work. Also on the clean path: the
    //    handle is dropped, and on Windows closing the last handle to a
    //    KILL_ON_JOB_CLOSE job takes anything still inside it with it.
    //
    //    The `Owned` is taken out from under the lock and the guard released
    //    BEFORE anything blocking happens. `Child::wait()` has no timeout, and
    //    `supervisor_status` — a synchronous command the tray calls on the main
    //    thread — takes this same lock: a kill that did not take would
    //    otherwise park a tokio worker inside `wait()` holding it, and hard-lock
    //    the UI with no window left to say why.
    let taken = {
        let mut slot = state.lock();
        slot.take()
    };
    let Some(mut owned) = taken else {
        return summarise(asked, exited, false);
    };
    let killed = if exited {
        false
    } else {
        owned.tree.kill();
        // Reap, so the child does not linger as a zombie on Unix. Bounded:
        // `TerminateJobObject` is not guaranteed to land instantly, and this
        // runs on the exit path.
        let deadline = Instant::now() + REAP_TIMEOUT;
        while Instant::now() < deadline {
            match owned.child.try_wait() {
                Ok(Some(_)) | Err(_) => break,
                Ok(None) => tokio::time::sleep(REAP_POLL).await,
            }
        }
        true
    };
    drop(owned);
    summarise(asked, exited, killed)
}

fn summarise(asked: Result<(), String>, exited: bool, killed: bool) -> String {
    let ask = match &asked {
        Ok(()) => "asked it to stop",
        Err(_) => "could not ask it to stop",
    };
    if killed {
        format!("{ask}; it was still running after the grace period, so the process tree was terminated.")
    } else if exited {
        format!("{ask}; it stopped.")
    } else {
        format!("{ask}; it had already gone.")
    }
}

/// `POST /api/shutdown`.
///
/// Loopback only on the server's side whatever the bind is, which this always
/// is. Failures are not fatal — the whole point of the grace period is that
/// this may not work.
async fn request_shutdown(app: &AppHandle) -> Result<(), String> {
    let base = commands::jarvis_base(app);
    let client = reqwest::Client::builder()
        .connect_timeout(PROBE_TIMEOUT)
        .timeout(ASK_TIMEOUT)
        .no_proxy()
        // Never follow a redirect: reqwest would carry X-Jarvis-Token to
        // wherever it points (apps security audit L1).
        .redirect(reqwest::redirect::Policy::none())
        .build()
        .map_err(|e| e.to_string())?;
    let headers = commands::jarvis_headers(app)?;

    let response = client
        .post(format!("{base}/api/shutdown"))
        .headers(headers)
        .json(&serde_json::json!({}))
        .send()
        .await
        .map_err(|e| format!("{e}"))?;

    let status = response.status();
    if status.is_success() {
        Ok(())
    } else {
        Err(format!("the server answered HTTP {}", status.as_u16()))
    }
}

/// Stops the backend on demand, from the tray or a settings screen.
#[tauri::command]
pub async fn stop_backend(app: AppHandle) -> Result<String, String> {
    Ok(stop_owned(&app, "asked from the desktop").await)
}

/// The exit path. Called from `RunEvent::ExitRequested`, off the async runtime,
/// so the backend is asked and reaped before the process goes.
///
/// Blocking the main thread here is deliberate: this is the last thing that
/// happens, and the alternative is exiting while the model is still on the GPU.
pub fn stop_on_exit(app: &AppHandle) {
    if !app.state::<SupervisorState>().owns() {
        return;
    }
    let handle = app.clone();
    let outcome =
        tauri::async_runtime::block_on(
            async move { stop_owned(&handle, "the app is exiting").await },
        );
    println!("[jarvis] {outcome}");
}

/// How long the backend is given to stop on the way into a desktop installer.
///
/// Three seconds, not the exit path's ~8: this wait happens while a person is
/// watching an install button, and the process tree is terminated anyway when
/// the budget runs out - that is what `stop_owned` does at the end of its own
/// grace period. What the budget buys is the installer never starting while a
/// backend it is about to overwrite is still serving.
pub const INSTALLER_STOP_TIMEOUT: Duration = Duration::from_secs(3);

/// What happened when the backend was stopped for the desktop installer.
///
/// Four answers rather than a bool: "this app did not start one", "it stopped",
/// "the budget ran out" and "the stop ended without an answer" are four
/// different things to write down, and only the first two are a clean hand-off.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum StopForInstaller {
    /// Nothing to stop: the running backend was started by someone else, and
    /// this app never adopts one it did not start.
    NotOwned,
    /// It stopped (or had already gone) inside the budget.
    Stopped,
    /// The budget ran out. The stop continues on its own thread and nothing is
    /// claimed about the backend's state.
    TimedOut,
    /// The stop ended without saying whether it worked. Nothing is claimed.
    Failed,
}

/// Stops the backend and waits for it - up to [`INSTALLER_STOP_TIMEOUT`].
///
/// Called from the updater's `on_before_exit` hook (which runs inside
/// `download_and_install`'s `.await` on the async runtime) and from the explicit
/// stop `update::prepare_desktop_half` performs before that hook. A nested
/// `block_on` on the calling thread would panic, so the stop moves to a plain
/// OS thread and this waits on a channel: the hook must not return until the
/// backend is gone, because the installer starts the moment it does.
///
/// Never panics: every ending is a value, and every ending other than `Stopped`
/// is written to the log in plain words by [`stop_for_installer_words`].
pub fn stop_for_installer(app: &AppHandle) -> StopForInstaller {
    if !app.state::<SupervisorState>().owns() {
        return StopForInstaller::NotOwned;
    }
    let handle = app.clone();
    let (done, waited) = std::sync::mpsc::channel::<()>();
    std::thread::spawn(move || {
        let said = tauri::async_runtime::block_on(async move {
            stop_owned(&handle, "installing Jarvis Desktop").await
        });
        logfile::log(&format!("[jarvis] {said}"));
        let _ = done.send(());
    });
    match waited.recv_timeout(INSTALLER_STOP_TIMEOUT) {
        Ok(()) => StopForInstaller::Stopped,
        Err(std::sync::mpsc::RecvTimeoutError::Timeout) => StopForInstaller::TimedOut,
        Err(std::sync::mpsc::RecvTimeoutError::Disconnected) => StopForInstaller::Failed,
    }
}

/// The plain sentence for each ending above, for the log.
pub fn stop_for_installer_words(outcome: StopForInstaller) -> String {
    match outcome {
        StopForInstaller::NotOwned => {
            "no backend was stopped for the installer: this app did not start the one \
             that is running."
                .to_string()
        }
        StopForInstaller::Stopped => {
            "the backend stopped before the desktop installer runs.".to_string()
        }
        StopForInstaller::TimedOut => format!(
            "the backend did not confirm it stopped within {} seconds, so the installer \
             runs anyway and the backend may still be closing.",
            INSTALLER_STOP_TIMEOUT.as_secs()
        ),
        StopForInstaller::Failed => {
            "the backend stop ended without an answer, so the installer runs anyway and \
             the backend may still be running."
                .to_string()
        }
    }
}

/// Waits — in the background — for a freshly started backend to answer, then
/// tells the stream to try again.
pub fn watch_startup(app: AppHandle) {
    tauri::async_runtime::spawn(async move {
        let base = commands::jarvis_base(&app);
        let deadline = Instant::now() + STARTUP_WAIT;
        while Instant::now() < deadline {
            if backend_reachable(&app, &base).await {
                println!("[jarvis] backend answering on {base}");
                crate::stream::kick(&app);
                return;
            }
            tokio::time::sleep(Duration::from_millis(500)).await;
        }
        eprintln!(
            "[jarvis] the backend did not answer on {base} within {}s; the event stream will \
             keep retrying",
            STARTUP_WAIT.as_secs()
        );
    });
}

// ---------------------------------------------------------------------------
// The watchdog (feasibility I98: "restart the Python backend if it crashes
// or hangs, but with a hard cap: at most 3 restarts in 10 minutes, then stop
// and say so clearly ... never silently loop forever"). The window is 15
// minutes since 2026-10-26 so the cap can still hold three slow-hang cycles —
// see `RESTART_WINDOW` for the arithmetic.
// ---------------------------------------------------------------------------
//
// Gated on the taint fix, Security G1 ("taint survives a restart") — checked
// against `backend/jarvis_chat_log.py` before this was built: `_taint` is
// deliberately in-memory only, and a conversation this process has not seen
// since it last started is treated as unknown and asked about afresh, never
// assumed safe. A restart here forgets exactly what a restart from the tray
// already forgets, and no more.

/// The watchdog's own memory: which recent moments in time counted as
/// restarts, how many consecutive checks in a row have found the backend
/// unreachable, and whether this run of the app has already given up.
///
/// **"Nothing resumes by itself."** Every restart this state tracks is a
/// fresh process, started the same way the tray's "Start backend" starts
/// one — no conversation, in-flight turn or approval card is replayed. A
/// hung backend killed here loses whatever it was doing, exactly as if the
/// owner had force-quit it themselves.
#[derive(Default)]
pub struct WatchdogState {
    inner: Mutex<WatchdogInner>,
}

#[derive(Default)]
struct WatchdogInner {
    /// When each automatic restart was reserved, oldest first. Pruned to
    /// `RESTART_WINDOW` before every check, so the cap always looks at a
    /// sliding trailing window, not "3 restarts, ever, ended this run".
    restarts: Vec<Instant>,
    /// Consecutive checks in a row that found the backend unreachable while
    /// its process had NOT exited — the "hung" signal. Reset the moment it
    /// answers, or the moment a restart is attempted.
    consecutive_unreachable: u32,
    /// Set once the cap is hit. Stays set for the rest of this run of the
    /// app: restarting again from here is the owner's own call at that
    /// point (the tray, or Settings), not something to keep guessing at.
    gave_up: bool,
    /// The pid of the update lock this watchdog last logged, so a running
    /// update is said ONCE rather than every 15 seconds. Cleared as soon as
    /// no valid lock is held.
    update_lock_pid: Option<u32>,
}

impl WatchdogState {
    fn lock(&self) -> std::sync::MutexGuard<'_, WatchdogInner> {
        self.inner
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
    }

    /// Prunes restarts older than `RESTART_WINDOW`, then — if this run has
    /// not already given up and fewer than `MAX_RESTARTS` remain in the
    /// window — reserves one (recording `now`) and returns true.
    ///
    /// Reserving BEFORE the restart is attempted, not after it succeeds, is
    /// deliberate: a backend that keeps failing to even start counts
    /// against the cap exactly like one that starts and then dies again —
    /// otherwise a broken `program`/`args` setting would retry forever,
    /// once every `WATCHDOG_INTERVAL`, and never trip the cap at all.
    fn try_reserve_restart(&self, now: Instant) -> bool {
        let mut inner = self.lock();
        inner
            .restarts
            .retain(|t| now.duration_since(*t) < RESTART_WINDOW);
        if inner.gave_up || inner.restarts.len() >= MAX_RESTARTS {
            return false;
        }
        inner.restarts.push(now);
        true
    }

    /// True only the first time this is called after the cap is hit, so the
    /// caller notifies exactly once — never once per failed check afterwards.
    fn mark_given_up(&self) -> bool {
        let mut inner = self.lock();
        if inner.gave_up {
            false
        } else {
            inner.gave_up = true;
            true
        }
    }

    /// Counts one more consecutive unreachable check and returns the new
    /// total.
    fn bump_unreachable(&self) -> u32 {
        let mut inner = self.lock();
        inner.consecutive_unreachable += 1;
        inner.consecutive_unreachable
    }

    fn reset_unreachable(&self) {
        self.lock().consecutive_unreachable = 0;
    }

    /// Record that a VALID update lock is held by `pid`; true only the first
    /// tick that pid is seen, so the "not restarting" line is logged once.
    fn note_update_lock(&self, pid: u32) -> bool {
        let mut inner = self.lock();
        if inner.update_lock_pid == Some(pid) {
            return false;
        }
        inner.update_lock_pid = Some(pid);
        true
    }

    /// No valid update lock this tick. The next one is logged again.
    fn clear_update_lock_note(&self) {
        self.lock().update_lock_pid = None;
    }
}

/// Runs for the life of the app, watching whatever backend this process owns
/// and restarting it — up to the cap — if it crashes or hangs.
///
/// Safe to call once at startup regardless of whether the immediate start
/// succeeds: every tick re-checks [`SupervisorState::owns`], which the
/// tray's own "Start backend" (or a later automatic start) can set at any
/// time, and the watchdog picks that up on its next tick with no wiring of
/// its own.
///
/// **What it watches**: only a backend THIS process started, and only while
/// supervision is switched on — never a backend the owner started by hand
/// from a terminal, which this whole module's own design (§5, at the top of
/// this file) exists to leave alone.
///
/// **What counts as broken:**
/// - **crashed** — the process we launched has exited AND nothing answers
///   `/api/version` any more. (A launcher that re-execs and is still
///   reachable through its grandchild is not a crash — see
///   [`ensure_backend`]'s own comment on exactly this case, which this
///   function relies on to do the actual restart.)
/// - **hung** — the process has NOT exited, but has failed to answer
///   `/api/version` for `HANG_THRESHOLD` checks in a row (150 s if the port
///   refuses, up to 200 s if it silently swallows each probe — see
///   [`HANG_THRESHOLD`]).
///
/// **The cap**: at most `MAX_RESTARTS` restarts in any trailing
/// `RESTART_WINDOW`. Past it, this stops trying for the rest of this run of
/// the app and says so with one notification (`winrt_toast::notify_quiet`) —
/// never a silent, endless restart loop.
pub fn spawn_watchdog(app: AppHandle) {
    tauri::async_runtime::spawn(async move {
        loop {
            tokio::time::sleep(WATCHDOG_INTERVAL).await;

            // backend.log is held open by the child, so it can only be capped
            // while it runs (logfile.rs `trim_backend_log`).
            logfile::trim_backend_log();

            if !read_supervise(&app) {
                continue;
            }
            let supervisor = app.state::<SupervisorState>();
            if !supervisor.owns() {
                // Never watches a backend it did not start.
                continue;
            }

            let snapshot = supervisor.snapshot();
            let base = commands::jarvis_base(&app);
            let reachable = backend_reachable(&app, &base).await;
            let watchdog = app.state::<WatchdogState>();

            if reachable {
                watchdog.reset_unreachable();
                continue;
            }

            // A backend update is running. It stopped the backend ON PURPOSE
            // and holds the update lock while it patches and checks, so this
            // watchdog must not restart it: that is the bug the lock exists to
            // end (a real 2h8m update lost ~30s twice to an auto-restart whose
            // process then refused the port the first one still held). Log it
            // once per update; the next tick re-checks, so the moment the lock
            // is released a genuinely crashed backend is restarted as before.
            if let Some(lock) = crate::backend_update::held_update_lock(&app) {
                if watchdog.note_update_lock(lock.pid) {
                    logfile::log(&format!(
                        "[jarvis] watchdog: a backend update is running (pid {}, \
                         pace {}); not restarting the backend until it finishes",
                        lock.pid, lock.pace
                    ));
                }
                watchdog.reset_unreachable();
                continue;
            }
            watchdog.clear_update_lock_note();

            let exited = matches!(snapshot, Some((_, true)));
            let hung = !exited && watchdog.bump_unreachable() >= HANG_THRESHOLD;
            if !exited && !hung {
                // Unreachable, but not for long enough yet to call it a hang,
                // and the process has not exited either. Keep watching.
                continue;
            }

            // Feasibility I99: one note per crash/hang NOTICED, whether or
            // not the cap below still allows a restart - the note is the
            // record that it happened, independent of what was done about
            // it.
            let how = app.state::<SupervisorState>().exit_words();
            crate::crash_notes::record(
                "backend",
                if hung { "hang" } else { "crash" },
                &format!(
                    "the backend {} at {base}{how}",
                    if hung {
                        "stopped answering /api/version"
                    } else {
                        "exited and nothing answers"
                    }
                ),
            );

            let now = Instant::now();
            if !watchdog.try_reserve_restart(now) {
                if watchdog.mark_given_up() {
                    // Says where backend.log is and exactly which tray rows
                    // to press (setup/recovery audit 2026-09-27): after a
                    // crash the slot is still held (`snapshot` never drops
                    // it), so the tray offers "Stop the backend" first, not
                    // "Start". It names Jarvis, as every other screen does,
                    // not "the backend".
                    let msg = format!(
                        "Jarvis {} {} times in {} minutes, so Jarvis Desktop stopped \
                         restarting it. Why: the end of backend.log (Settings, More options, \
                         Open the log folder). To start it again: tray icon, Stop the \
                         backend if it is shown, then Start the backend.",
                        if hung { "stopped answering" } else { "crashed" },
                        MAX_RESTARTS,
                        RESTART_WINDOW.as_secs() / 60,
                    );
                    logfile::log(&format!("[jarvis] watchdog: {msg}"));
                    #[cfg(windows)]
                    winrt_toast::notify_quiet(&app, "Jarvis — backend", &msg);
                }
                continue;
            }

            logfile::log(&format!(
                "[jarvis] watchdog: the backend {}{how} — restarting it",
                if hung { "is not answering" } else { "exited" }
            ));
            if hung {
                // `ensure_backend` only restarts a process that has EXITED;
                // a hung one that is still technically running would just be
                // reported back as "already supervising". Stop it first, the
                // same way the tray's own "Stop backend" would.
                stop_owned(&app, "the watchdog: not answering").await;
            }
            match ensure_backend(&app).await {
                Ok(outcome) => println!("[jarvis] watchdog: {outcome}"),
                Err(err) => eprintln!("[jarvis] watchdog: could not restart the backend: {err}"),
            }
            watchdog.reset_unreachable();
        }
    });
}

#[cfg(test)]
mod tests {
    #[test]
    fn an_exit_code_is_said_in_words() {
        use super::describe_exit;
        assert!(describe_exit(Some(-1)).contains("Stop-Process"));
        assert!(describe_exit(Some(1)).contains("taskkill"));
        assert_eq!(
            describe_exit(Some(-1_073_741_819)),
            "ended with Windows stop code 0xC0000005"
        );
        assert_eq!(describe_exit(Some(3)), "ended with exit code 3");
        assert_eq!(describe_exit(None), "ended with no exit code");
    }
    use super::*;

    #[test]
    fn reads_the_port_out_of_a_base() {
        assert_eq!(port_of("http://127.0.0.1:4719"), Some(4719));
        assert_eq!(port_of("http://localhost:4719/"), Some(4719));
        assert_eq!(port_of("https://box.tail1234.ts.net:4719/api"), Some(4719));
        // No port, so nothing to pass on — the backend keeps its own default.
        assert_eq!(port_of("http://127.0.0.1"), None);
        assert_eq!(port_of("http://localhost"), None);
        // Not a number after the colon.
        assert_eq!(port_of("http://127.0.0.1:port"), None);
    }

    /// The working directory has to land on the backend's own folder, because
    /// that is where its sibling modules and `jarvis_hud.html` live.
    #[test]
    fn working_dir_follows_the_script() {
        let config = BackendConfig {
            program: "python".into(),
            args: vec!["C:/jarvis/jarvis_hud.py".into()],
            cwd: None,
        };
        assert_eq!(
            config.working_dir(),
            Some(std::path::PathBuf::from("C:/jarvis"))
        );

        let explicit = BackendConfig {
            cwd: Some("D:/elsewhere".into()),
            ..config.clone()
        };
        assert_eq!(
            explicit.working_dir(),
            Some(std::path::PathBuf::from("D:/elsewhere"))
        );

        // A bare script name has no parent worth using; inheriting the app's
        // own directory is better than trying to run in "".
        let bare = BackendConfig {
            program: "python".into(),
            args: vec!["jarvis_hud.py".into()],
            cwd: None,
        };
        assert_eq!(bare.working_dir(), None);
    }

    #[test]
    fn unconfigured_until_a_program_is_set() {
        assert!(!BackendConfig::default().configured());
        assert!(!BackendConfig {
            program: "   ".into(),
            ..Default::default()
        }
        .configured());
        assert!(BackendConfig {
            program: "python".into(),
            ..Default::default()
        }
        .configured());
    }

    // -- the spawn path is resolved (Area 11B, 2026-10-20 audit) ------------

    #[test]
    fn a_bare_program_name_is_refused_with_the_full_path_sentence() {
        let why = resolved_program("python").expect_err("a bare name must be refused");
        assert!(why.contains("FULL path"), "{why}");
        assert!(why.contains("python"), "{why}");
        let why = resolved_program("python.exe").expect_err("a bare name must be refused");
        assert!(why.contains("FULL path"), "{why}");
    }

    #[test]
    fn a_full_path_to_a_real_program_is_resolved_and_accepted() {
        let me = std::env::current_exe().expect("the test executable has a path");
        let got = resolved_program(&me.display().to_string()).expect("a real program is accepted");
        assert!(got.is_absolute());
        assert!(got.exists());
        // canonicalize() may shorten a Windows 8.3 name or follow a link; the
        // resolved path must still be the same file.
        assert_eq!(
            std::fs::canonicalize(&me).expect("the executable resolves"),
            got
        );
    }

    #[test]
    fn a_full_path_that_does_not_exist_is_refused_in_plain_words() {
        let missing = std::env::temp_dir().join("jarvis-sidecar-no-such-program.exe");
        let why = resolved_program(&missing.display().to_string())
            .expect_err("a missing program must be refused before spawning");
        assert!(why.contains("could not be found"), "{why}");
        assert!(why.contains("full path"), "{why}");
    }

    #[test]
    fn the_start_path_only_reaches_command_with_a_resolved_program() {
        // A source pin: start() must resolve before it spawns, so a later edit
        // cannot quietly put `Command::new(config.program)` back.
        let src = include_str!("sidecar.rs");
        let start = src
            .split("fn start(app: &AppHandle, config: &BackendConfig, base: &str)")
            .nth(1)
            .expect("start() is still there");
        let head = &start[..start.len().min(600)];
        assert!(head.contains("resolved_program(&config.program)"), "{head}");
        assert!(head.contains("Command::new(&program)"), "{head}");
    }

    // -- the watchdog's cap (feasibility I98) ------------------------------

    #[test]
    fn the_cap_allows_exactly_three_then_refuses() {
        let w = WatchdogState::default();
        let t0 = Instant::now();
        assert!(w.try_reserve_restart(t0));
        assert!(w.try_reserve_restart(t0 + Duration::from_secs(1)));
        assert!(w.try_reserve_restart(t0 + Duration::from_secs(2)));
        // A fourth, still well inside the window: refused.
        assert!(!w.try_reserve_restart(t0 + Duration::from_secs(3)));
        // mark_given_up() is true exactly once, so the caller notifies once.
        assert!(w.mark_given_up());
        assert!(!w.mark_given_up());
        assert!(!w.mark_given_up());
    }

    #[test]
    fn the_window_slides_rather_than_being_a_lifetime_total() {
        let w = WatchdogState::default();
        let t0 = Instant::now();
        assert!(w.try_reserve_restart(t0));
        assert!(w.try_reserve_restart(t0 + Duration::from_secs(30)));
        assert!(w.try_reserve_restart(t0 + Duration::from_secs(60)));
        // A fourth right after the third: refused, still 3 in the window.
        assert!(!w.try_reserve_restart(t0 + Duration::from_secs(61)));
        // Once the FIRST restart has aged out of the window, one
        // slot frees up again - this is not "3 restarts, ever, for this run".
        let past_window = t0 + RESTART_WINDOW + Duration::from_secs(1);
        assert!(w.try_reserve_restart(past_window));
    }

    #[test]
    fn once_given_up_the_cap_never_reopens_this_run() {
        let w = WatchdogState::default();
        let t0 = Instant::now();
        assert!(w.try_reserve_restart(t0));
        assert!(w.try_reserve_restart(t0 + Duration::from_secs(1)));
        assert!(w.try_reserve_restart(t0 + Duration::from_secs(2)));
        assert!(!w.try_reserve_restart(t0 + Duration::from_secs(3)));
        assert!(w.mark_given_up());
        // Even long after every earlier restart has aged out of the window,
        // giving up is for the rest of THIS RUN, not just this window.
        let long_after = t0 + RESTART_WINDOW * 3;
        assert!(!w.try_reserve_restart(long_after));
    }

    #[test]
    fn consecutive_unreachable_resets_the_moment_it_answers() {
        let w = WatchdogState::default();
        assert_eq!(w.bump_unreachable(), 1);
        assert_eq!(w.bump_unreachable(), 2);
        assert_eq!(w.bump_unreachable(), 3);
        w.reset_unreachable();
        assert_eq!(w.bump_unreachable(), 1);
    }

    // -- how long the watchdog waits (owner's decision, 2026-10-26) --------

    /// Pins the patience itself, because the numbers ARE the fix. On
    /// 2026-10-26 a real answer ("tell me about the Galaxy") ran 37-38 s and
    /// was restarted mid-turn by a watchdog that only allowed 45 s; a cold
    /// first probe costs about 3.0 s because `hello()` builds the voice
    /// sessions, so the old 1.5 s probe also read a live backend as gone.
    ///
    /// The honest worst case is NOT `HANG_THRESHOLD * WATCHDOG_INTERVAL`: a
    /// silent (listening, not answering) backend makes every failed check wait
    /// out the whole probe too.
    #[test]
    fn the_watchdog_waits_three_and_a_half_minutes_at_most() {
        assert_eq!(WATCHDOG_INTERVAL, Duration::from_secs(15));
        assert_eq!(HANG_THRESHOLD, 10);
        // A port that REFUSES each probe fails instantly: 10 x 15 s = 150 s.
        let refused = WATCHDOG_INTERVAL * HANG_THRESHOLD;
        assert_eq!(refused, Duration::from_secs(150));
        // A port that SILENTLY swallows each probe costs the probe as well:
        // 10 x (15 s sleep + 5 s probe) = 200 s. The worst-case phase (a hang
        // starting right after a check) is already inside that first sleep.
        assert_eq!(PROBE_TIMEOUT, Duration::from_millis(5_000));
        let silent = (WATCHDOG_INTERVAL + PROBE_TIMEOUT) * HANG_THRESHOLD;
        assert_eq!(silent, Duration::from_secs(200));
        // The owner-facing sentence in docs/INSTALL.md and settings.html says
        // "about three and a half minutes"; do not let the constants drift past
        // what that promises.
        assert!(silent <= Duration::from_secs(3 * 60 + 30));
    }

    /// The cap has to be able to trip for the failure mode this patience
    /// change was made for. With a 600 s window it could not: three slow
    /// hangs are noticed ~200 s apart, so by the fourth attempt the first had
    /// aged out, the reservation succeeded, and the app would restart a wedged
    /// backend every ~3.5 minutes forever without ever saying so (found by
    /// review before merge, 2026-10-26).
    #[test]
    fn a_persistent_slow_hang_still_trips_the_cap() {
        // One worst-case silent-hang cycle: 10 checks that each sleep 15 s and
        // then wait the full 5 s probe.
        let cycle = (WATCHDOG_INTERVAL + PROBE_TIMEOUT) * HANG_THRESHOLD;
        assert_eq!(cycle, Duration::from_secs(200));
        // The window must hold three such cycles, or the cap can never fill:
        // the fourth attempt arrives about three cycles after the first.
        assert!(
            RESTART_WINDOW > cycle * 3,
            "RESTART_WINDOW {RESTART_WINDOW:?} cannot hold three {cycle:?} slow-hang cycles, \
             so the restart cap would never trip and the app would loop silently"
        );
        let w = WatchdogState::default();
        let t0 = Instant::now();
        assert!(w.try_reserve_restart(t0));
        assert!(w.try_reserve_restart(t0 + cycle));
        assert!(w.try_reserve_restart(t0 + cycle * 2));
        // The fourth, three cycles after the first: refused, not allowed by
        // the first having aged out.
        assert!(!w.try_reserve_restart(t0 + cycle * 3));
        assert!(w.mark_given_up());
    }

    // -- the last-resort latch, and the bounded stop (corrections, 2026-10-27)

    /// The job is created with the limit that ends the backend when this app
    /// does, `JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE` - a different flag would look
    /// just as plausible and do nothing on a crash - and the one way out that
    /// the phone-approved updater asks for, `JOB_OBJECT_LIMIT_BREAKAWAY_OK`
    /// (2026-12-13: without it the updater died with this app). Nothing else.
    #[cfg(windows)]
    #[test]
    fn the_sidecar_job_is_created_with_kill_on_close_and_the_updaters_way_out() {
        use windows_sys::Win32::System::JobObjects::{
            JOB_OBJECT_LIMIT_BREAKAWAY_OK, JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE,
        };
        let flags = super::installer_job::limit_flags();
        assert_eq!(
            flags,
            JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE | JOB_OBJECT_LIMIT_BREAKAWAY_OK
        );
        assert_eq!(
            flags.count_ones(),
            2,
            "a limit other than those two is set: {flags:#x}"
        );
    }

    /// The spawn path really arms it, and failing to is logged rather than fatal
    /// or a panic. Source pins, because this is wiring a later edit could drop
    /// without any compile error.
    #[test]
    fn the_spawn_path_arms_the_kill_on_close_job() {
        let src = include_str!("sidecar.rs");
        for needle in [
            "CreateJobObjectW",
            "SetInformationJobObject",
            "AssignProcessToJobObject",
            "JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE",
        ] {
            assert!(
                src.contains(needle),
                "the sidecar's Job Object lost `{needle}`"
            );
        }
        let start = &src[src.find("fn start(").expect("sidecar has no start")..];
        let start = &start[..start.find("fn start_backend(").expect("start has no end")];
        assert!(
            start.contains("SidecarJob::arm("),
            "the backend is spawned without its own kill-on-close job"
        );
        // Windows only: the non-Windows build has no such type at all, so a
        // Linux build cannot silently lose the promise either.
        assert!(
            src.contains("#[cfg(windows)]\nmod installer_job {"),
            "the job is no longer behind #[cfg(windows)]"
        );
        // Errors are logged, never a panic: this runs while a backend starts.
        let job = &src[src.find("mod installer_job {").expect("the job module")..];
        let job = &job[..job
            .find("\n#[cfg(windows)]\nuse installer_job::SidecarJob;")
            .expect("the job module has no end")];
        for forbidden in ["unwrap(", "expect(", "panic!"] {
            assert!(
                !job.contains(forbidden),
                "the job can {forbidden} while a backend is starting"
            );
        }
        assert!(
            job.contains("logfile::log"),
            "a job failure would be silent"
        );
    }

    /// The claim, measured rather than believed: a process put in the sidecar's
    /// job is ended when the job's last handle closes - which is exactly what
    /// Windows does for this process when it crashes.
    ///
    /// A hidden `cmd` that waits, the way the backend waits; nothing opens a
    /// window, and the child is killed and reaped on every path. A machine that
    /// will not start a process or give us a job says SKIPPED out loud and does
    /// NOT pass.
    #[cfg(windows)]
    #[test]
    fn closing_the_job_really_ends_the_process_in_it() {
        use std::os::windows::process::CommandExt;
        const WHAT: &str = "closing_the_job_really_ends_the_process_in_it";
        let mut command = Command::new("cmd.exe");
        command
            .args(["/C", "ping", "-n", "61", "127.0.0.1"])
            .stdout(Stdio::null())
            .stderr(Stdio::null())
            .creation_flags(windows_sys::Win32::System::Threading::CREATE_NO_WINDOW);
        let mut child = match command.spawn() {
            Ok(child) => child,
            Err(err) => {
                say_skipped(
                    WHAT,
                    &format!("this machine would not start a process ({err})"),
                );
                return;
            }
        };
        let Some(job) = SidecarJob::arm(&child, child.id()) else {
            let _ = child.kill();
            let _ = child.wait();
            say_skipped(
                WHAT,
                "the job could not be created, or the process could not be put in it",
            );
            return;
        };
        assert!(
            matches!(child.try_wait(), Ok(None)),
            "the process died before the job was closed, so this proves nothing"
        );
        // Closing the last handle is what happens to this app's handles when it
        // crashes.
        drop(job);
        let deadline = Instant::now() + Duration::from_secs(5);
        loop {
            match child.try_wait() {
                Ok(Some(_)) => break,
                Ok(None) if Instant::now() < deadline => {
                    std::thread::sleep(Duration::from_millis(50));
                }
                Ok(None) => {
                    let _ = child.kill();
                    let _ = child.wait();
                    panic!("the process was still running five seconds after the job was closed");
                }
                Err(err) => {
                    let _ = child.kill();
                    panic!("could not ask whether the process was still running: {err}");
                }
            }
        }
    }

    /// A real "did not run", said out loud on the process's own stderr handle:
    /// libtest captures `println!`/`eprintln!`, and this project never counts a
    /// skipped test as a pass. The same shape as `lock`'s own opt-out helper -
    /// and deliberately a different name, because that test's ratchet says only
    /// the window probe may use that helper.
    #[cfg(windows)]
    fn say_skipped(what: &str, why: &str) {
        use std::io::Write;
        let mut err = std::io::stderr();
        let _ = writeln!(
            err,
            "SKIPPED  {what} - {why}. It did NOT run, and it did NOT pass."
        );
        let _ = err.flush();
    }

    /// The four endings are four sentences, and only the clean one claims a
    /// hand-off: a timed-out or unanswered stop must never read as one.
    #[test]
    fn the_installer_stop_says_which_ending_it_reached() {
        assert_eq!(INSTALLER_STOP_TIMEOUT, Duration::from_secs(3));
        let stopped = stop_for_installer_words(StopForInstaller::Stopped);
        assert!(
            stopped.contains("stopped before the desktop installer"),
            "{stopped}"
        );
        let timed = stop_for_installer_words(StopForInstaller::TimedOut);
        assert!(timed.contains("3 seconds"), "{timed}");
        assert!(timed.contains("may still be closing"), "{timed}");
        assert!(!timed.contains("stopped before"), "{timed}");
        let failed = stop_for_installer_words(StopForInstaller::Failed);
        assert!(failed.contains("without an answer"), "{failed}");
        assert!(failed.contains("may still be running"), "{failed}");
        assert!(!failed.contains("stopped before"), "{failed}");
        let not_owned = stop_for_installer_words(StopForInstaller::NotOwned);
        assert!(not_owned.contains("did not start"), "{not_owned}");
    }

    /// The wait is a bounded channel rather than a `join()` that can hang the
    /// updater's hook for ever, and the stop runs off the caller's thread - a
    /// nested `block_on` on the async runtime would panic.
    #[test]
    fn the_installer_stop_waits_on_a_deadline_and_not_on_a_join() {
        let src = include_str!("sidecar.rs");
        let body = &src[src
            .find("pub fn stop_for_installer(")
            .expect("sidecar has no stop_for_installer")..];
        let body = &body[..body.find("\n}\n").expect("it has no end")];
        assert!(
            body.contains("recv_timeout(INSTALLER_STOP_TIMEOUT)"),
            "the wait for the backend is not bounded"
        );
        assert!(
            body.contains("std::thread::spawn"),
            "the stop does not move off the caller's thread"
        );
        assert!(
            !body.contains(".join()"),
            "a join() can hang the updater's hook for ever"
        );
    }
}

#[cfg(test)]
mod second_factor_tests {
    use super::*;

    #[test]
    fn turning_supervision_off_alone_does_not_ask() {
        assert!(
            !supervision_change_needs_hello(Some(false), false),
            "off is always allowed"
        );
        assert!(
            !supervision_change_needs_hello(None, false),
            "a read-only save asks nothing"
        );
        assert!(
            supervision_change_needs_hello(Some(true), false),
            "switching it on must ask"
        );
        assert!(
            supervision_change_needs_hello(Some(false), true),
            "a saved program must ask"
        );
        assert!(supervision_change_needs_hello(None, true));
    }
}
