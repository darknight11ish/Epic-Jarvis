//! Settings -> "Devices": pairing a phone by QR code, with a key per device
//! (docs/PAIRING-DESIGN.md, phase 1 - the owner's "build QR-code pairing
//! now", 2026-09-28). The routes are the design's section 6, frozen for the
//! three builders (backend, phone, this app); nothing here changes them.
//!
//! Seven commands, settings window only (permissions/surfaces.toml,
//! `settings-surface`):
//!
//! * [`pair_phone_address`] - the name the phone reaches this PC at, for the
//!   QR code: the one the owner typed last time, else this PC's Tailscale
//!   name from `tailscale status --json` (a local, read-only command with a
//!   2-second limit; nothing is sent anywhere), else the name this PC's own
//!   mesh address proves by a local reverse lookup checked forwards again
//!   (which is what covers NordVPN Meshnet, whose Windows app has no command
//!   to ask), else nothing - typed once.
//! * [`pair_start`] - `POST /api/pair/start {"address", "port"?}` (PC only).
//!   The answer's `qr` text is turned into a picture HERE, with the
//!   `qrcodegen` crate, and thrown away: the page gets the SVG, the typed
//!   backup code, the countdown and the tries left - never the QR text,
//!   whose secret would otherwise sit in the page's scripts (design 8.2).
//!   Before the code is handed to the page the settings window is hidden
//!   from screen capture (design 7.1). Held on a stale link: it ends in an
//!   approval card.
//! * [`pair_session`] - `GET /api/pair/session`, read every 2 s while the
//!   panel is open: the state, the countdown, the phone's name and the four
//!   words once it has asked, and the PC's own sentence for the state. The
//!   capture guard comes off as soon as the session has ended.
//! * [`pair_cancel`] - `POST /api/pair/cancel {}`. Never held; it only takes
//!   something away. The capture guard comes off.
//! * [`devices_list`] - `GET /api/devices`. A read.
//! * [`devices_remove`] - `POST /api/devices/remove {"id"}`: ONE device,
//!   immediate, no card (it only takes access away, like Forget). Never held
//!   on a stale link (design 12, rule 4: only a loosening waits).
//! * [`devices_cut_off`] - `POST /api/devices/cut-off {}`: a lost phone -
//!   every phone removed and the old shared key retired. Immediate.
//! * [`devices_shared`] - `POST /api/devices/shared {"retired"}`: Retire is
//!   stricter, immediate and never held; Bring it back is looser - one card
//!   with Windows Hello on the PC - and held on a stale link.
//!
//! The approval itself - "Atlas wants to connect a new device" - is an
//! ordinary card, answered in the Jarvis bar or the widget through
//! [`crate::commands::decide_approval`] like every other one, with Windows
//! Hello asked by the backend. Nothing here approves anything.
//!
//! The token goes out in `X-Jarvis-Token` through
//! [`crate::commands::jarvis_headers`], never logged. The QR text and the
//! typed code are never logged either: no `println!` below prints an answer.

use std::net::{IpAddr, Ipv4Addr, ToSocketAddrs};
use std::time::Duration;

use tauri::{AppHandle, Manager};

use crate::commands::{
    backend_refusal, backend_unreachable, base_is_loopback, jarvis_base, jarvis_client,
    jarvis_headers, own_network_host, SETTINGS_STORE,
};

pub(crate) const LIST_PATH: &str = "/api/devices";
const VERSION_PATH: &str = "/api/version";
const REMOVE_PATH: &str = "/api/devices/remove";
const CUT_OFF_PATH: &str = "/api/devices/cut-off";
const LABEL_PATH: &str = "/api/devices/label";
const ABILITIES_PATH: &str = "/api/devices/abilities";
const CLIP_SEND_PATH: &str = "/api/clip/send";
const CLIP_HELD_PATH: &str = "/api/clip/held";
const CLIP_CLEAR_PATH: &str = "/api/clip/clear";
const SHARED_PATH: &str = "/api/devices/shared";
const CLEANUP_PATH: &str = "/api/devices/cleanup";
const MINT_PATH: &str = "/api/devices/mint";
const MINT_METHODS_PATH: &str = "/api/devices/mint-methods";
const PAIR_START_PATH: &str = "/api/pair/start";
const PAIR_SESSION_PATH: &str = "/api/pair/session";
const PAIR_CANCEL_PATH: &str = "/api/pair/cancel";

/// Where the address typed for the QR code is remembered (design 4: it is
/// not a secret, so the ordinary settings store).
pub(crate) const ADDRESS_KEY: &str = "pair_phone_address";

/// What a PC whose backend has no `jarvis_devices.py` answers (a 404 - the
/// route is not there, design 6).
pub(crate) const PAIRING_MISSING: &str = "Your PC's Jarvis cannot pair phones by QR code yet - \
     run apply-patches.ps1 on this PC. Until then, your phone keeps using the old shared key \
     (Settings, Connection).";

const STALE: &str =
    "The connection to Jarvis is catching up, so nothing can be sent until it does.";

const UNREADABLE: &str = "Atlas answered, but not in a way this app can read. Update the \
                          backend by running apply-patches.ps1.";

/// The QR text did not have the design's shape (8.4). The session is
/// cancelled rather than a picture drawn of something unexpected.
pub(crate) const NOT_A_CODE: &str = "That is not a Jarvis pairing code.";
pub(crate) const NEWER_CODE: &str = "This code is from a newer Jarvis - update the app.";

/// A device key refused because the owner removed it (design 5.3). The
/// design's sentence speaks to a phone; this app is a computer, so it says
/// the same thing in a computer's words. A desktop never gets a device key
/// by pairing (only phones pair), so this is a key typed into Settings by
/// hand.
pub(crate) const KEY_REMOVED: &str = "The key this app uses was removed on the PC running \
     Jarvis, so Jarvis no longer answers it. In Settings, Connection, clear the token to go \
     back to Jarvis's own.";

/// The old shared key, used from another computer after the owner retired
/// it (design 5.3). Only a Jarvis Desktop on a DIFFERENT computer can hit
/// this: from the PC itself the shared key always works (design 2.3).
pub(crate) const SHARED_RETIRED: &str = "This computer was using the old shared key, which \
     has been retired on the PC running Jarvis, so Jarvis no longer answers it from here. On \
     that PC, open Settings, Devices, and press Bring it back.";

/// The design's 409 `uses_it_yourself` sentence (6.4), for an answer that
/// carries only the reason.
const USES_IT_YOURSELF: &str = "This device is still using the old shared key. Pair it with \
     the QR code first, or it would cut itself off.";

const NO_SUCH_DEVICE: &str = "That device is not paired any more.";

const READ_TIMEOUT: Duration = Duration::from_secs(15);
/// `tailscale status` normally answers in well under a second (design 8.1:
/// "if the Tailscale command answers within 2 s").
const TAILSCALE_LIMIT: Duration = Duration::from_secs(2);
/// The whole "this PC's own mesh name" probe (below): the owner's own PC
/// answers in well under a second (measured 2026-10-11), and a resolver that
/// never answers must not hold the pairing panel open - it gives up and the
/// owner is asked, exactly as before.
const MESH_LIMIT: Duration = Duration::from_secs(3);

/// The session states in which a code or the four words are on screen, so
/// the window stays hidden from screen capture (design 3).
const ACTIVE: [&str; 3] = ["waiting_for_phone", "waiting_for_card", "approved"];

/// The fields of `GET /api/pair/session` the page gets - all of them in the
/// design (6.1). A whitelist, so if a backend ever put the code or the
/// secret into this answer by mistake, it would still not reach the page.
const SESSION_FIELDS: [&str; 8] = [
    "state",
    // True while the session is "Sign in a browser", not "Pair a phone".
    "browser",
    "expires_in",
    "tries_left",
    "device_name",
    "words",
    "wrong_tries_from",
    "message",
];

// ---------------------------------------------------------------------------
// The QR text (design 8.4) and its picture (8.2)
// ---------------------------------------------------------------------------

/// One QR text, read by the design's strict rule (8.4):
/// `jarvis-pair:1/<host>/<port>/<pair_id>/<secret>/<expires>`.
#[derive(Debug, PartialEq, Eq)]
pub(crate) struct PairQr<'a> {
    pub host: &'a str,
    pub port: u16,
    pub pair_id: &'a str,
    pub secret: &'a str,
    pub expires: u64,
}

/// Reads a QR text by the design's rule, or says why not. The same cases
/// the backend (Python) and the phone (Kotlin) check; one shape, no URL
/// library guessing at an odd string.
pub(crate) fn parse_pair_qr(text: &str) -> Result<PairQr<'_>, &'static str> {
    let rest = text.strip_prefix("jarvis-pair:").ok_or(NOT_A_CODE)?;
    let parts: Vec<&str> = rest.split('/').collect();
    let version = parts[0];
    if version != "1" {
        // A plain number other than 1 is a later format; anything else is
        // not a pairing code at all.
        let newer = !version.is_empty()
            && version.len() <= 4
            && version.bytes().all(|b| b.is_ascii_digit())
            && !version.starts_with('0');
        return Err(if newer { NEWER_CODE } else { NOT_A_CODE });
    }
    let [_, host, port, pair_id, secret, expires] = parts[..] else {
        return Err(NOT_A_CODE);
    };
    if !phone_host_ok(host) {
        return Err(NOT_A_CODE);
    }
    let port = plain_number(port, 5)
        .filter(|p| (1..=65535).contains(p))
        .ok_or(NOT_A_CODE)? as u16;
    let hex_id = pair_id.len() == 16
        && pair_id
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b));
    if !hex_id {
        return Err(NOT_A_CODE);
    }
    let secret_ok = secret.len() == 22
        && secret
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_');
    if !secret_ok {
        return Err(NOT_A_CODE);
    }
    if expires.len() != 10 {
        return Err(NOT_A_CODE);
    }
    let expires = plain_number(expires, 10).ok_or(NOT_A_CODE)?;
    Ok(PairQr {
        host,
        port,
        pair_id,
        secret,
        expires,
    })
}

/// What "Sign in a browser"'s QR code carries: this PC's own web address, with
/// the one-time secret after `#`, which a browser never sends to a server.
/// `http://<host>:<port>/sign-in#1.<pair_id>.<secret>`, the host held to the
/// same rule as a phone's. Gives back the address without the secret, which is
/// what the panel may show for typing the code instead.
pub(crate) fn browser_link_page(text: &str) -> Option<String> {
    let rest = text.strip_prefix("http://")?;
    let (address, fragment) = rest.split_once("/sign-in#")?;
    let (host, port) = address.split_once(':')?;
    if !phone_host_ok(host) {
        return None;
    }
    plain_number(port, 5).filter(|p| (1..=65535).contains(p))?;
    let parts: Vec<&str> = fragment.split('.').collect();
    let [version, pair_id, secret] = parts[..] else {
        return None;
    };
    let hex_id = pair_id.len() == 16
        && pair_id
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b));
    let secret_ok = secret.len() == 22
        && secret
            .bytes()
            .all(|b| b.is_ascii_alphanumeric() || b == b'-' || b == b'_');
    (version == "1" && hex_id && secret_ok).then(|| format!("http://{address}/sign-in"))
}

/// What the owner reads when the PC answers a browser sign-in with a phone's
/// code: its Atlas is from before this existed.
const BROWSER_SIGN_IN_MISSING: &str =
    "This PC's Atlas does not know how to sign a browser in yet. Run apply-patches.ps1 again, \
     then restart Atlas.";

/// Digits only, at most `max` of them, no leading zero (a `0` alone is
/// read as 0, which no field accepts).
fn plain_number(text: &str, max: usize) -> Option<u64> {
    if text.is_empty() || text.len() > max || !text.bytes().all(|b| b.is_ascii_digit()) {
        return None;
    }
    if text.len() > 1 && text.starts_with('0') {
        return None;
    }
    text.parse().ok()
}

/// The phone's own host rule (design 8.4): lower case `[a-z0-9.-]`, 1-253
/// characters, a Tailscale (`.ts.net`) or NordVPN Meshnet (`.nord`) name,
/// and on the owner's own networks by the shared rule.
pub(crate) fn phone_host_ok(host: &str) -> bool {
    (1..=253).contains(&host.len())
        && host
            .bytes()
            .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b == b'.' || b == b'-')
        && (host.ends_with(".ts.net") || host.ends_with(".nord"))
        && own_network_host(host)
}

/// The typed backup code as the backend gives it (design 8.5): 8
/// characters from Crockford's alphabet, shown as `K7QM-4TXD`. Anything
/// else is not shown - the backend is updated to match, not guessed at.
pub(crate) fn code_ok(code: &str) -> bool {
    let plain: String = code.chars().filter(|c| *c != '-').collect();
    plain.len() == 8
        && plain
            .bytes()
            .all(|b| b.is_ascii_digit() || (b.is_ascii_uppercase() && !b"ILOU".contains(&b)))
        && code.len() <= 9
}

/// The QR code as an SVG picture, and its QR version (its size class).
///
/// Error correction level M, as the design asks (the library may raise it
/// when that fits in the same size, which only makes it easier to read).
/// Black squares on white with the standard 4-square quiet border, whatever
/// the app's theme: a camera reads dark-on-light codes, not the other way.
pub(crate) fn qr_svg(text: &str) -> Result<(String, u8), String> {
    use qrcodegen::{QrCode, QrCodeEcc};
    use std::fmt::Write;

    let qr = QrCode::encode_text(text, QrCodeEcc::Medium)
        .map_err(|_| "The pairing code is too long to draw.".to_string())?;
    let border = 4;
    let size = qr.size();
    let dim = size + border * 2;
    let mut path = String::with_capacity((size * size) as usize * 6);
    for y in 0..size {
        for x in 0..size {
            if qr.get_module(x, y) {
                let _ = write!(path, "M{},{}h1v1h-1z", x + border, y + border);
            }
        }
    }
    let svg = format!(
        "<svg xmlns=\"http://www.w3.org/2000/svg\" viewBox=\"0 0 {dim} {dim}\" \
         shape-rendering=\"crispEdges\"><rect width=\"{dim}\" height=\"{dim}\" \
         fill=\"#ffffff\"/><path d=\"{path}\" fill=\"#000000\"/></svg>"
    );
    Ok((svg, qr.version().value()))
}

/// [`qr_svg`] as a `data:` address the page's `<img>` can show - the page
/// policy allows `img-src data:` (tauri.conf.json), and nothing is fetched.
pub(crate) fn qr_data_uri(text: &str) -> Result<String, String> {
    use base64::Engine;

    let (svg, _) = qr_svg(text)?;
    Ok(format!(
        "data:image/svg+xml;base64,{}",
        base64::engine::general_purpose::STANDARD.encode(svg)
    ))
}

// ---------------------------------------------------------------------------
// The address the phone reaches this PC at (design 8.1)
// ---------------------------------------------------------------------------

/// The owner's typing, made into `(host, port)`: a leading `http://` or
/// `https://` and a trailing `/` are dropped, a `:port` is split off, and
/// the name is lower-cased. Whether the name passes the phone's rule is the
/// backend's call (its 400 carries the phone's own sentence); this only
/// refuses what could not be a name at all.
pub(crate) fn split_address(typed: &str) -> Result<(String, Option<u16>), &'static str> {
    const TYPE_IT: &str = "Type the name your phone reaches this PC at - it ends in .ts.net \
                           (Tailscale) or .nord (NordVPN Meshnet).";
    let t = typed.trim();
    let t = t
        .strip_prefix("http://")
        .or_else(|| t.strip_prefix("https://"))
        .unwrap_or(t);
    let t = t.trim_end_matches('/');
    let (host, port) = match t.rsplit_once(':') {
        Some((host, port)) => {
            let port = plain_number(port, 5)
                .filter(|p| (1..=65535).contains(p))
                .ok_or(TYPE_IT)? as u16;
            (host, Some(port))
        }
        None => (t, None),
    };
    let host = host.trim_end_matches('.').to_lowercase();
    if host.is_empty()
        || host.len() > 253
        || host
            .chars()
            .any(|c| c.is_whitespace() || c.is_control() || "/@?#\\[]".contains(c))
    {
        return Err(TYPE_IT);
    }
    Ok((host, port))
}

/// `host` or `host:port`, as it is remembered and shown back.
fn address_text(host: &str, port: Option<u16>) -> String {
    match port {
        Some(p) => format!("{host}:{p}"),
        None => host.to_string(),
    }
}

/// This PC's Tailscale name from `tailscale status --json`'s
/// `Self.DNSName`, trailing dot removed - or `None` when it is missing or
/// is not a name the phone may use.
pub(crate) fn tailscale_name(json: &str) -> Option<String> {
    let v: serde_json::Value = serde_json::from_str(json).ok()?;
    let name = v.get("Self")?.get("DNSName")?.as_str()?;
    let name = name.trim().trim_end_matches('.').to_lowercase();
    (name.ends_with(".ts.net") && phone_host_ok(&name)).then_some(name)
}

/// What to tell the owner when Tailscale is on this PC but cannot carry the
/// phone right now - `BackendState` from the same `status --json` answer. `None`
/// when it is running, still starting, or the answer says nothing.
pub(crate) fn tailscale_note(json: &str) -> Option<&'static str> {
    let v: serde_json::Value = serde_json::from_str(json).ok()?;
    match v.get("BackendState")?.as_str()? {
        "NeedsLogin" => Some(
            "Tailscale on this PC is logged out, so a phone cannot reach it that way. \
             Click the Tailscale icon by the clock and choose Log in, then open this \
             page again.",
        ),
        "Stopped" => Some(
            "Tailscale on this PC is switched off. Click the Tailscale icon by the \
             clock and choose Connect, then open this page again.",
        ),
        "NeedsMachineAuth" => Some(
            "Tailscale is waiting for this PC to be approved. Approve it on \
             Tailscale's admin page, then open this page again.",
        ),
        _ => None,
    }
}

/// Runs `tailscale status --json --peers=false` with a 2-second limit.
/// `--peers=false` keeps the answer small (only this PC); the output is
/// read on its own thread while the command runs, so a long answer can
/// never fill the pipe and stall it. **Unverified on Windows** (design 10,
/// the half-hour test): if the command is missing or answers differently,
/// this gives `None` and the owner types the name once. The answer is the raw
/// JSON, read by [`tailscale_name`] and [`tailscale_note`].
fn ask_tailscale() -> Option<String> {
    let mut candidates = vec![std::path::PathBuf::from("tailscale")];
    if let Some(pf) = std::env::var_os("ProgramFiles") {
        candidates.push(
            std::path::Path::new(&pf)
                .join("Tailscale")
                .join("tailscale.exe"),
        );
    }
    for program in candidates {
        let mut command = std::process::Command::new(&program);
        command.args(["status", "--json", "--peers=false"]);
        #[cfg(target_os = "windows")]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            command.creation_flags(CREATE_NO_WINDOW);
        }
        if let Some(out) = run_briefly(command, TAILSCALE_LIMIT) {
            return Some(out);
        }
    }
    None
}

/// A command's standard output, or `None` when it could not start, failed,
/// or did not finish within `limit` (it is then killed).
fn run_briefly(mut command: std::process::Command, limit: Duration) -> Option<String> {
    use std::io::Read;
    use std::process::Stdio;

    command
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null());
    let mut child = command.spawn().ok()?;
    let mut pipe = child.stdout.take()?;
    let (tx, rx) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        let mut out = Vec::new();
        let _ = pipe.by_ref().take(1 << 20).read_to_end(&mut out);
        let _ = tx.send(out);
    });
    let out = match rx.recv_timeout(limit) {
        Ok(out) => out,
        Err(_) => {
            let _ = child.kill();
            let _ = child.wait();
            return None;
        }
    };
    let status = child.wait().ok()?;
    status
        .success()
        .then(|| String::from_utf8_lossy(&out).into_owned())
}

// ---------------------------------------------------------------------------
// This PC's own mesh name (the owner's request, 2026-10-11)
// ---------------------------------------------------------------------------
//
// `tailscale status --json` is one mesh's own answer. The other mesh this
// project supports, NordVPN Meshnet, has no command to ask on Windows: it
// ships no CLI, its local service answers no HTTP, and nothing on disk names
// the device (all three measured on the owner's own PC, 2026-10-11). So a PC
// on Meshnet, logged out of Tailscale, asked the owner to type its name by
// hand - and the name is not derivable either: the computer is called
// EXAMPLE-PC, and `example-pc.nord` does not resolve at all.
//
// What that machine CAN prove, measured the same day:
//
//   * NordLynx carries 100.64.0.7/10, and Tailscale and NordVPN Meshnet
//     both hand out addresses from 100.64.0.0/10;
//   * the local resolver answers the reverse lookup for that address -
//     `100.64.0.7` -> `example-pc.nord` - and the forward lookup
//     gives that same address back.
//
// So a name is used only when it is proved BOTH ways: an address this PC
// really holds resolves to the name, and the name resolves back to that same
// address. Nothing is guessed from the computer's name and nothing is
// invented - when nothing proves, the owner is asked exactly as before,
// because a wrong name in a QR code would be worse than a typed one.

/// `100.64.0.0/10`, the range Tailscale and NordVPN Meshnet both use for the
/// addresses they hand a device.
fn is_mesh_address(address: Ipv4Addr) -> bool {
    (u32::from(address) & 0xffc0_0000) == 0x6440_0000
}

/// The name this PC's own mesh address proves, or `None`.
///
/// `reverse` turns one of this PC's own addresses into the name the local
/// resolver gives it; `forward` resolves a name back. A name is returned only
/// when it is one the phone may reach ([`phone_host_ok`]) AND `forward` really
/// gives this PC's own address back - so a resolver answering with somebody
/// else's name, or a name pointing somewhere else, is refused and the owner
/// is asked.
pub(crate) fn mesh_name_from(
    addresses: &[Ipv4Addr],
    reverse: &dyn Fn(Ipv4Addr) -> Option<String>,
    forward: &dyn Fn(&str) -> Vec<IpAddr>,
) -> Option<String> {
    for address in addresses {
        let Some(name) = reverse(*address) else {
            continue;
        };
        let name = name.trim().trim_end_matches('.').to_lowercase();
        if !phone_host_ok(&name) {
            continue;
        }
        if forward(&name).contains(&IpAddr::V4(*address)) {
            return Some(name);
        }
    }
    None
}

/// Runs `probe` on its own thread and gives up after `limit`, the way
/// [`run_briefly`] gives up on the Tailscale command: a resolver that never
/// answers must not hold the pairing panel open. The thread is left to finish
/// on its own; its answer is dropped.
fn within<T: Send + 'static>(
    limit: Duration,
    probe: impl FnOnce() -> T + Send + 'static,
) -> Option<T> {
    let (tx, rx) = std::sync::mpsc::channel();
    std::thread::spawn(move || {
        let _ = tx.send(probe());
    });
    rx.recv_timeout(limit).ok()
}

/// The addresses on this PC a mesh name could name: the one the owner chose
/// for the phone to reach (`bind_address`, when it is an address at all) and
/// every 100.64.0.0/10 address on an interface - which is all a fresh install
/// has, before the owner has chosen anything.
fn own_mesh_addresses(app: &AppHandle) -> Vec<Ipv4Addr> {
    let mut found: Vec<Ipv4Addr> = Vec::new();
    let keep = |address: Ipv4Addr, found: &mut Vec<Ipv4Addr>| {
        if !address.is_unspecified() && !address.is_loopback() && !found.contains(&address) {
            found.push(address);
        }
    };
    if let Some(bind) = crate::commands::supervised_bind_address(app) {
        if let Ok(address) = bind.trim().parse::<Ipv4Addr>() {
            keep(address, &mut found);
        }
    }
    let networks = sysinfo::Networks::new_with_refreshed_list();
    for data in networks.list().values() {
        for network in data.ip_networks() {
            if let IpAddr::V4(address) = network.addr {
                if is_mesh_address(address) {
                    keep(address, &mut found);
                }
            }
        }
    }
    found
}

/// The name `address` resolves back to, by the OS's own reverse lookup -
/// `None` when there is no answer (`NI_NAMEREQD`, so a missing PTR is never
/// read as a name).
#[cfg(windows)]
fn reverse_name(address: Ipv4Addr) -> Option<String> {
    use std::ffi::CStr;
    use windows_sys::Win32::Networking::WinSock::{
        getnameinfo, WSAStartup, AF_INET, NI_NAMEREQD, SOCKADDR, SOCKADDR_IN, WSADATA,
    };

    // ws2_32 has to be started before any of its calls; once per process is
    // enough, and std's own networking starts it too - this is the one path
    // that reaches the socket library first.
    static STARTED: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    let started = *STARTED.get_or_init(|| {
        let mut data = std::mem::MaybeUninit::<WSADATA>::uninit();
        // SAFETY: `data` is a writable WSADATA that lives for the call.
        unsafe { WSAStartup(0x0202, data.as_mut_ptr()) == 0 }
    });
    if !started {
        return None;
    }

    let mut sin: SOCKADDR_IN = unsafe { std::mem::zeroed() };
    sin.sin_family = AF_INET;
    // The bytes in memory have to be the address's own octets, which is what
    // a SOCKADDR_IN carries - hence native-endian bytes, not a host integer.
    sin.sin_addr.S_un.S_addr = u32::from_ne_bytes(address.octets());
    let mut buffer = [0u8; 256];
    // SAFETY: `sin` is a filled SOCKADDR_IN and `buffer` is ours; the two
    // service pointers are null, which getnameinfo documents as "no service
    // wanted".
    let answer = unsafe {
        getnameinfo(
            &sin as *const SOCKADDR_IN as *const SOCKADDR,
            std::mem::size_of::<SOCKADDR_IN>() as i32,
            buffer.as_mut_ptr(),
            buffer.len() as u32,
            std::ptr::null_mut(),
            0,
            NI_NAMEREQD as i32,
        )
    };
    if answer != 0 {
        return None;
    }
    // SAFETY: getnameinfo wrote a NUL-terminated name into `buffer`.
    unsafe { CStr::from_ptr(buffer.as_ptr() as *const std::os::raw::c_char) }
        .to_str()
        .ok()
        .map(str::to_string)
}

/// Only the owner's own PC has the mesh clients this project supports
/// (ARCHITECTURE section 8), so anywhere else there is nothing to ask: the
/// owner types the name once, exactly as before.
#[cfg(not(windows))]
fn reverse_name(_address: Ipv4Addr) -> Option<String> {
    None
}

/// Every address `name` resolves to, through the same resolver as above.
fn forward_addresses(name: &str) -> Vec<IpAddr> {
    (name, 0u16)
        .to_socket_addrs()
        .map(|it| it.map(|socket| socket.ip()).collect())
        .unwrap_or_default()
}

fn remembered_address(app: &AppHandle) -> Option<String> {
    use tauri_plugin_store::StoreExt;

    app.store(SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get(ADDRESS_KEY))
        .and_then(|v| v.as_str().map(str::to_string))
        .filter(|a| !a.trim().is_empty())
}

fn remember_address(app: &AppHandle, address: &str) {
    use tauri_plugin_store::StoreExt;

    if let Ok(store) = app.store(SETTINGS_STORE) {
        store.set(ADDRESS_KEY, serde_json::json!(address));
        if let Err(e) = store.save() {
            // Not remembered: the owner types it again next time. Nothing
            // else is lost. The address is not a secret, but it is not
            // printed either - the log needs only that it failed.
            eprintln!("[jarvis] the pairing address could not be remembered: {e}");
        }
    }
}

// ---------------------------------------------------------------------------
// Reading the answers (tested below without a network)
// ---------------------------------------------------------------------------

fn json_object(body: &str) -> Option<serde_json::Value> {
    serde_json::from_str::<serde_json::Value>(body)
        .ok()
        .filter(|v| v.is_object())
}

fn reason(body: &str) -> Option<String> {
    json_object(body)?
        .get("reason")?
        .as_str()
        .map(str::to_string)
}

/// The words for a key the backend refused with a reason (design 5.3), or
/// `None` for any other answer. Read wherever this app shows why Jarvis
/// refused it: the event stream's 401 and [`backend_refusal`].
pub(crate) fn refused_key_words(body: &str) -> Option<&'static str> {
    match json_object(body)?.get("key")?.as_str()? {
        "device_removed" => Some(KEY_REMOVED),
        "shared_retired" => Some(SHARED_RETIRED),
        _ => None,
    }
}

/// `GET /api/devices`: the PC's own answer, with any key or key hash taken
/// out defensively (the backend promises never to send one, design 6.4);
/// a PC without pairing is `{"available": false, "why": ...}`.
pub(crate) fn list_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if status == 404 {
        return Ok(serde_json::json!({ "available": false, "why": PAIRING_MISSING }));
    }
    if !(200..300).contains(&status) {
        return Err(backend_refusal(status, body));
    }
    let mut v = json_object(body)
        .filter(|v| v.get("devices").is_some_and(|d| d.is_array()))
        .ok_or_else(|| UNREADABLE.to_string())?;
    if let Some(rows) = v.get_mut("devices").and_then(|d| d.as_array_mut()) {
        for row in rows.iter_mut() {
            if let Some(row) = row.as_object_mut() {
                row.remove("token");
                row.remove("token_sha256");
            }
        }
    }
    v["available"] = serde_json::json!(true);
    Ok(v)
}

/// Whether `GET /api/version` says this backend has signed approvals
/// (`capabilities.pairing.signed_approvals` is `true`, docs/PAIRING-DESIGN.md
/// section 11). Anything else - an older backend, an unreadable answer, an
/// error status - is "no", so the page then shows nothing extra.
pub(crate) fn signed_approvals_in_version(status: u16, body: &str) -> bool {
    (200..300).contains(&status)
        && serde_json::from_str::<serde_json::Value>(body)
            .ok()
            .and_then(|v| v["capabilities"]["pairing"]["signed_approvals"].as_bool())
            .unwrap_or(false)
}

/// `GET /api/pair/session`, cut down to the design's fields.
pub(crate) fn session_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if status == 404 {
        return Ok(serde_json::json!({ "state": "none", "available": false,
                                      "why": PAIRING_MISSING }));
    }
    if !(200..300).contains(&status) {
        return Err(backend_refusal(status, body));
    }
    let v = json_object(body)
        .filter(|v| v.get("state").is_some_and(|s| s.is_string()))
        .ok_or_else(|| UNREADABLE.to_string())?;
    let mut out = serde_json::Map::new();
    for field in SESSION_FIELDS {
        if let Some(value) = v.get(field) {
            out.insert(field.to_string(), value.clone());
        }
    }
    Ok(serde_json::Value::Object(out))
}

/// Whether a session in `state` still shows a code or the words.
pub(crate) fn session_active(state: &str) -> bool {
    ACTIVE.contains(&state)
}

/// What [`pair_start`] keeps from the PC's answer: the QR text (drawn, then
/// dropped), the typed code, and the two numbers.
#[derive(Debug)]
pub(crate) struct Started {
    pub qr: String,
    pub code: String,
    pub expires_in: u64,
    pub tries_left: u64,
}

/// `POST /api/pair/start`'s answer. A 200 whose QR text or code does not
/// have the design's shape is refused (the caller then cancels the
/// session), rather than drawn or shown. A phone's answer, as the tests read it.
#[cfg(test)]
pub(crate) fn start_answer(status: u16, body: &str) -> Result<Started, String> {
    start_answer_for(status, body, false)
}

/// [`start_answer`] for a phone (`browser` false) or for "Sign in a browser",
/// whose QR code must be the web address [`browser_link_page`] reads.
pub(crate) fn start_answer_for(status: u16, body: &str, browser: bool) -> Result<Started, String> {
    if status == 404 {
        return Err(PAIRING_MISSING.to_string());
    }
    if !(200..300).contains(&status) {
        return Err(backend_refusal(status, body));
    }
    let v = json_object(body).ok_or_else(|| UNREADABLE.to_string())?;
    let qr = v.get("qr").and_then(|q| q.as_str()).unwrap_or("");
    let code = v.get("code").and_then(|c| c.as_str()).unwrap_or("");
    if v.get("ok").and_then(|o| o.as_bool()) != Some(true) {
        return Err(UNREADABLE.to_string());
    }
    if browser {
        if qr.starts_with("jarvis-pair:") {
            return Err(BROWSER_SIGN_IN_MISSING.to_string());
        }
        browser_link_page(qr).ok_or_else(|| UNREADABLE.to_string())?;
    } else {
        parse_pair_qr(qr).map_err(str::to_string)?;
    }
    if !code_ok(code) {
        return Err(UNREADABLE.to_string());
    }
    Ok(Started {
        qr: qr.to_string(),
        code: code.to_string(),
        expires_in: v.get("expires_in").and_then(|e| e.as_u64()).unwrap_or(600),
        tries_left: v.get("tries_left").and_then(|t| t.as_u64()).unwrap_or(3),
    })
}

/// A device's id as the design gives it (5.1): `d` and 8 lowercase hex
/// characters. `"pc"` is not removable and is refused here too.
pub(crate) fn device_id_ok(id: &str) -> bool {
    id.len() == 9
        && id.starts_with('d')
        && id[1..]
            .bytes()
            .all(|b| b.is_ascii_digit() || (b'a'..=b'f').contains(&b))
}

/// What the owner reads when a label could not be accepted (the PC's own
/// sentence, word for word: `jarvis_devices.DEVICES_WORDS["bad_label"]`).
/// Kept here so a label is refused before it makes a round trip, and checked
/// against the backend's copy by `backend/test_devices.py`.
pub(crate) const LABEL_BAD: &str = concat!(
    "Use a shorter label, with letters, numbers, spaces and - _ . ' ( ) only. ",
    "Leave it empty to go back to the name the device gave itself."
);

/// The owner's own label for a device: 0-40 characters, letters and digits of
/// any script, space, and `- _ . ' ( )`. The same rule the PC applies and the
/// same rule a paired device's name is held to (`jarvis_devices.name_ok`) -
/// a label is shown in both apps' device lists and inside a pairing card, so
/// it must not be able to fake a card's words. An empty label is valid: it
/// clears the label and the device goes back to the name it gave itself.
pub(crate) fn label_ok(label: &str) -> bool {
    if label.is_empty() {
        return true;
    }
    if label.chars().count() > 40 {
        return false;
    }
    label
        .chars()
        .all(|c| c.is_alphanumeric() || matches!(c, ' ' | '-' | '_' | '.' | '\'' | '(' | ')'))
}

/// A change's answer (remove, retire, bring back, cancel).
pub(crate) fn change_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        let mut v = json_object(body).ok_or_else(|| UNREADABLE.to_string())?;
        v["http"] = serde_json::json!(status);
        return Ok(v);
    }
    let why = reason(body);
    if status == 404 {
        return Err(match why.as_deref() {
            Some("no_such_device") => NO_SUCH_DEVICE.to_string(),
            _ => PAIRING_MISSING.to_string(),
        });
    }
    let said = json_object(body)
        .and_then(|v| v.get("error").and_then(|e| e.as_str()).map(str::to_string))
        .filter(|e| !e.trim().is_empty());
    if said.is_none() && why.as_deref() == Some("uses_it_yourself") {
        return Err(USES_IT_YOURSELF.to_string());
    }
    Err(backend_refusal(status, body))
}

/// A cleanup answer (Gemini ruling 5.6, 2026-11-21). Unlike a change's answer,
/// a 202 is NOT a failure: it is the confirm's own honest state - the PC has
/// raised the owner's `devices_cleanup` card and nothing has been removed yet.
/// The page says that in words and waits; the page never treats it as done.
/// A dry run is a read and answers 200 with the would-remove list. Anything
/// outside 2xx is the PC's refusal in the PC's own words, like every other door.
pub(crate) fn cleanup_answer(status: u16, body: &str) -> Result<serde_json::Value, String> {
    if (200..300).contains(&status) {
        let mut v = json_object(body).ok_or_else(|| UNREADABLE.to_string())?;
        v["http"] = serde_json::json!(status);
        return Ok(v);
    }
    Err(backend_refusal(status, body))
}

// ---------------------------------------------------------------------------
// The settings window's screen-capture guard (design 7.1)
// ---------------------------------------------------------------------------
//
// ON while a pairing code or the four words are on screen, OFF once the session
// ends or the panel closes - the design's own shape ("put back when the panel
// closes").
//
// Why this is not Tauri's `set_content_protected`, which is the obvious call:
// on Windows that reaches `SetWindowDisplayAffinity`, and tao applies it by
// RECREATING the window. Pressing "Pair a phone" therefore closed the Settings
// window exactly as the pairing succeeded - the code never appeared and nothing
// was logged, because the window was rebuilt rather than crashed. The owner's
// report, 2026-10-07: "when i go to devices in the settings to pair a phone and
// click pair it closes the settings on desktop".
//
// The first fix removed the toggle and set the guard once at window creation.
// The owner asked for the toggle back the same day, on condition that it cannot
// close the window - so the Win32 call is made directly, on the window this app
// already owns. `SetWindowDisplayAffinity` changes an attribute of an existing
// window; it does not touch how the window was created, so nothing is rebuilt
// and Settings stays open. `WDA_EXCLUDEFROMCAPTURE` needs Windows 10 2004 or
// newer; where it is refused the code is still shown, which is the same failure
// the old helper had (a cheap guard against the easiest copy, not a wall -
// ARCHITECTURE section 3).

// It is not a Win32 call made here any more, either. Since 2026-10-11 the same
// attribute is also what keeps every Jarvis window out of a capture while App
// lock is on (the owner's decision; see `lock.rs`'s own section), and the two
// features wrote it without knowing about each other. They fought: the unlock
// sweep put every window back as capturable, so a pairing code that was still
// live - 600 s of one - became capturable with the session still open, and
// nothing re-armed it (BUG-AUDIT-2026-10-24 RUST-1).
//
// So a pairing code is a reason inside `lock::capture_blocked` now, recorded
// through `lock::set_pairing_code_shown`, and `lock::sweep` is the only thing
// that touches the attribute. Same attribute, same Win32 call, one writer. A
// window Windows refuses to exclude is still shown the code - a cheap guard
// against the easiest copy, not a wall.

// ---------------------------------------------------------------------------
// The commands
// ---------------------------------------------------------------------------

fn stale(app: &AppHandle) -> bool {
    app.state::<crate::stream::StreamState>().link().stale
}

async fn get_raw(app: &AppHandle, path: &str) -> Result<(u16, String), String> {
    let base = jarvis_base(app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .get(format!("{base}{path}"))
        .headers(jarvis_headers(app)?)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    Ok((status, response.text().await.unwrap_or_default()))
}

async fn post_raw(
    app: &AppHandle,
    path: &str,
    body: serde_json::Value,
) -> Result<(u16, String), String> {
    let base = jarvis_base(app);
    let response = jarvis_client(Some(READ_TIMEOUT))?
        .post(format!("{base}{path}"))
        .headers(jarvis_headers(app)?)
        .json(&body)
        .send()
        .await
        .map_err(|e| backend_unreachable(&e, &base))?;
    let status = response.status().as_u16();
    Ok((status, response.text().await.unwrap_or_default()))
}

/// The name to put in the QR code: `{"address", "source"}`, source
/// `"remembered"`, `"tailscale"`, `"mesh"` or `null` (nothing found - typed
/// once).
#[tauri::command]
pub async fn pair_phone_address(app: AppHandle) -> serde_json::Value {
    let remembered = remembered_address(&app);
    // A remembered Meshnet (or other) name has nothing to do with Tailscale;
    // a remembered Tailscale name does, so its state is still worth a look.
    if let Some(address) = &remembered {
        if !address.contains(".ts.net") {
            return serde_json::json!({ "address": address, "source": "remembered" });
        }
    }
    let answer = tauri::async_runtime::spawn_blocking(ask_tailscale)
        .await
        .ok()
        .flatten();
    let note = answer.as_deref().and_then(tailscale_note);
    if let Some(address) = remembered {
        return serde_json::json!({ "address": address, "source": "remembered", "note": note });
    }
    if let Some(name) = answer.as_deref().and_then(tailscale_name) {
        return serde_json::json!({ "address": name, "source": "tailscale", "note": note });
    }
    // No Tailscale command answered, so ask this PC's own resolver instead -
    // which also covers NordVPN Meshnet, whose Windows app has no command to
    // ask. A name is used only when one of this PC's own addresses proves it
    // both ways; otherwise the answer stays exactly what it was (ask).
    let probing = app.clone();
    let mesh = tauri::async_runtime::spawn_blocking(move || {
        within(MESH_LIMIT, move || {
            mesh_name_from(
                &own_mesh_addresses(&probing),
                &reverse_name,
                &forward_addresses,
            )
        })
        .flatten()
    })
    .await
    .ok()
    .flatten();
    match mesh {
        Some(name) => serde_json::json!({ "address": name, "source": "mesh" }),
        None => serde_json::json!({ "address": null, "source": null, "note": note }),
    }
}

/// Starts a pairing session: `{"ok", "qr_svg", "code", "expires_in",
/// "tries_left"}`. The QR text itself never leaves this function.
#[tauri::command]
pub async fn pair_start(
    app: AppHandle,
    address: String,
    browser: Option<bool>,
) -> Result<serde_json::Value, String> {
    // "Sign in a browser" is the same session, with a web address in the code.
    let browser = browser.unwrap_or(false);
    // The very first line, 2026-12-03: a freeze on "Pair a phone" left none of
    // the later lines, so this one says whether the button's command reached
    // Rust at all. It names no address and no code.
    eprintln!("[jarvis] pairing: the page asked to start pairing");
    if stale(&app) {
        return Err(STALE.to_string());
    }
    let (host, port) = split_address(&address).map_err(str::to_string)?;
    let mut body = serde_json::json!({ "address": host });
    if let Some(port) = port {
        body["port"] = serde_json::json!(port);
    }
    if browser {
        body["for"] = serde_json::json!("browser");
    }
    // Log lines, 2026-12-03: "Pair a phone" froze Atlas and both logs were
    // silent, so nothing said which step stuck. Each line names a step and
    // never the address, the code or the picture.
    eprintln!("[jarvis] pairing: asking the PC to start a pairing code");
    let (status, text) = post_raw(&app, PAIR_START_PATH, body).await?;
    eprintln!("[jarvis] pairing: the PC answered HTTP {status}");
    let started = match start_answer_for(status, &text, browser) {
        Ok(started) => started,
        Err(problem) => {
            eprintln!("[jarvis] pairing: the answer could not be used: {problem}");
            if (200..300).contains(&status) {
                // The PC made a session this app cannot show: end it, so no
                // code is left working that nobody can see.
                let _ = post_raw(&app, PAIR_CANCEL_PATH, serde_json::json!({})).await;
            }
            return Err(problem);
        }
    };
    let picture = match qr_data_uri(&started.qr) {
        Ok(picture) => picture,
        Err(problem) => {
            let _ = post_raw(&app, PAIR_CANCEL_PATH, serde_json::json!({})).await;
            return Err(problem);
        }
    };
    remember_address(&app, &address_text(&host, port));
    eprintln!("[jarvis] pairing: code ready, hiding Atlas from screen capture");
    // Before the code reaches the page, never after (design 7.1). The flag is
    // the decision and the sweep is what puts it on the windows - the same
    // sweep an unlock runs, so it cannot clear a live code's guard.
    crate::lock::set_pairing_code_shown(true);
    crate::lock::sweep(&app);
    // The guard must not outlive its code (2026-12-02, the owner's "Pair a phone
    // ... Atlas won't open"). It used to come off ONLY when the Settings page
    // polled an ended session or pressed Cancel, so closing that page - or one
    // missed read - left every Atlas window hidden from screen capture until the
    // app restarted. This timer is the backstop: a code lives `expires_in`
    // seconds, so the guard is released a little after, unless a newer code has
    // started since.
    release_guard_after_code(&app, started.expires_in);
    eprintln!("[jarvis] pairing: code handed to the page");
    Ok(serde_json::json!({
        "ok": true,
        // Never the secret: only the page it is typed into instead.
        "page": browser_link_page(&started.qr),
        "qr_svg": picture,
        "code": started.code,
        "expires_in": started.expires_in,
        "tries_left": started.tries_left,
    }))
}

/// Which code the guard belongs to: bumped by every `pair_start`, so a timer
/// from an older code never releases the guard of a newer one.
static GUARD_GENERATION: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

/// Seconds added to a code's own lifetime before the guard is released, so the
/// guard never comes off while the code can still be typed.
pub(crate) const GUARD_GRACE_SECS: u64 = 20;

/// How long after a code starts its capture guard is released by the backstop.
pub(crate) fn guard_release_after(expires_in: u64) -> std::time::Duration {
    std::time::Duration::from_secs(expires_in.saturating_add(GUARD_GRACE_SECS))
}

fn release_guard_after_code(app: &AppHandle, expires_in: u64) {
    use std::sync::atomic::Ordering;
    let mine = GUARD_GENERATION.fetch_add(1, Ordering::SeqCst) + 1;
    let app = app.clone();
    let wait = guard_release_after(expires_in);
    tauri::async_runtime::spawn(async move {
        tokio::time::sleep(wait).await;
        if GUARD_GENERATION.load(Ordering::SeqCst) == mine {
            crate::lock::set_pairing_code_shown(false);
            crate::lock::sweep(&app);
        }
    });
}

/// The pairing session's state, for the panel's status line. The capture
/// guard comes off once the session has ended.
#[tauri::command]
pub async fn pair_session(app: AppHandle) -> Result<serde_json::Value, String> {
    let (status, text) = get_raw(&app, PAIR_SESSION_PATH).await?;
    let view = session_answer(status, &text)?;
    let state = view.get("state").and_then(|s| s.as_str()).unwrap_or("none");
    if !session_active(state) {
        // Ended or cancelled from the phone's side: the code cannot be typed
        // any more, so the guard is the lock's rule again.
        crate::lock::set_pairing_code_shown(false);
        crate::lock::sweep(&app);
    }
    Ok(view)
}

/// Ends the pairing session (and withdraws its card, if one waits). The
/// capture guard comes off whatever the PC answers.
#[tauri::command]
pub async fn pair_cancel(app: AppHandle) -> Result<serde_json::Value, String> {
    // Whatever the PC answers, this session's code is done: no window needs
    // guarding for it before the POST even leaves.
    crate::lock::set_pairing_code_shown(false);
    crate::lock::sweep(&app);
    let (status, text) = post_raw(&app, PAIR_CANCEL_PATH, serde_json::json!({})).await?;
    change_answer(status, &text)
}

/// The paired devices and the old shared key's state. A read.
#[tauri::command]
pub async fn devices_list(app: AppHandle) -> Result<serde_json::Value, String> {
    let (status, text) = get_raw(&app, LIST_PATH).await?;
    let mut out = list_answer(status, &text)?;
    // Whether the rows' `approval_key` means anything: asked of the version
    // page, best effort. A failed read is "no", never an error.
    let signed = match get_raw(&app, VERSION_PATH).await {
        Ok((code, body)) => signed_approvals_in_version(code, &body),
        Err(_) => false,
    };
    out["signed_approvals"] = serde_json::json!(signed);
    Ok(out)
}

/// Removes ONE device (never a list - there is no "remove all"). Immediate,
/// no card, not held on a stale link: it only takes access away.
#[tauri::command]
pub async fn devices_remove(app: AppHandle, id: String) -> Result<serde_json::Value, String> {
    if !device_id_ok(&id) {
        return Err("That is not a device this app can remove.".to_string());
    }
    let (status, text) = post_raw(&app, REMOVE_PATH, serde_json::json!({ "id": id })).await?;
    change_answer(status, &text)
}

/// A lost or stolen phone: removes every paired phone and retires the old
/// shared key, in one step on the PC (`jarvis_devices.cut_off`). Immediate,
/// no card and not held on a stale link, like Remove: it only takes access
/// away. The PC refuses it from any other computer.
#[tauri::command]
pub async fn devices_cut_off(app: AppHandle) -> Result<serde_json::Value, String> {
    let (status, text) = post_raw(&app, CUT_OFF_PATH, serde_json::json!({})).await?;
    change_answer(status, &text)
}

/// The owner's own name for a device (docs/MULTI-DEVICE-DESIGN.md, the first
/// slice, 2026-10-09). Immediate, no card and never held on a stale link: a
/// label grants nothing and revokes nothing - it is what the list calls a
/// device the owner already paired. An empty `label` clears it, and the
/// device goes back to the name it gave itself at pairing.
#[tauri::command]
pub async fn devices_label(
    app: AppHandle,
    id: String,
    label: String,
) -> Result<serde_json::Value, String> {
    if !device_id_ok(&id) {
        return Err("That is not a device this app can label.".to_string());
    }
    let label = label.trim().to_string();
    if !label_ok(&label) {
        // Refused here as well as on the PC: the PC's own sentence is the one
        // the owner reads, but a label that could never be accepted should
        // not make a round trip first.
        return Err(LABEL_BAD.to_string());
    }
    let (status, text) = post_raw(
        &app,
        LABEL_PATH,
        serde_json::json!({ "id": id, "label": label }),
    )
    .await?;
    change_answer(status, &text)
}

/// Switches ONE ability of ONE paired phone on or off (the per-phone
/// abilities page, 2026-12-11). Immediate, no card and never held on a stale
/// link, like Remove and Label: everything starts ON, and this is the owner at
/// the PC pressing a switch. The PC refuses it from any other device, so a
/// phone can never widen what it may do.
#[tauri::command]
pub async fn devices_abilities(
    app: AppHandle,
    id: String,
    ability: String,
    on: bool,
) -> Result<serde_json::Value, String> {
    if !device_id_ok(&id) {
        return Err("That is not a device this app can change.".to_string());
    }
    if ability.is_empty()
        || ability.len() > 40
        || !ability.chars().all(|c| c.is_ascii_lowercase() || c == '_')
    {
        return Err("That is not an ability this app can change.".to_string());
    }
    let (status, text) = post_raw(
        &app,
        ABILITIES_PATH,
        serde_json::json!({ "id": id, "ability": ability, "on": on }),
    )
    .await?;
    change_answer(status, &text)
}

/// The one-button clipboard push (2026-12-12). ONE command, five fixed actions,
/// so the text never has to pass through the page unless the owner asks to see
/// it:
///
/// * `send` - read THIS PC's clipboard now and hold it for the phone. Held on
///   a stale link (it is the one action that sends something out), and only
///   ever on a button press: nothing here runs by itself.
/// * `held` - what a phone sent, for the panel (the text is for "Show").
/// * `copy` - put what a phone sent on this PC's clipboard, as a private copy
///   (no Windows clipboard history or cloud sync). Never done without a press.
/// * `clear_held` / `clear_sent` - forget the one slot.
#[tauri::command]
pub async fn devices_clip(app: AppHandle, action: String) -> Result<serde_json::Value, String> {
    use tauri_plugin_clipboard_manager::ClipboardExt;
    match action.as_str() {
        "send" => {
            if stale(&app) {
                return Err(STALE.to_string());
            }
            let text = app
                .clipboard()
                .read_text()
                .map_err(|_| "This PC's clipboard has no text to send.".to_string())?;
            let (status, body) =
                post_raw(&app, CLIP_SEND_PATH, serde_json::json!({ "text": text })).await?;
            change_answer(status, &body)
        }
        "held" => {
            let (status, body) = get_raw(&app, CLIP_HELD_PATH).await?;
            change_answer(status, &body)
        }
        "copy" => {
            let (status, body) = get_raw(&app, CLIP_HELD_PATH).await?;
            let held = change_answer(status, &body)?;
            let text = held
                .get("text")
                .and_then(|t| t.as_str())
                .filter(|_| held.get("has").and_then(|h| h.as_bool()) == Some(true))
                .ok_or_else(|| "Nothing from a phone is waiting any more.".to_string())?;
            crate::clipboard_privacy::write_private(text)?;
            Ok(serde_json::json!({ "ok": true, "copied": true }))
        }
        "clear_held" | "clear_sent" => {
            let which = if action == "clear_held" {
                "from_phone"
            } else {
                "to_phone"
            };
            let (status, body) =
                post_raw(&app, CLIP_CLEAR_PATH, serde_json::json!({ "which": which })).await?;
            change_answer(status, &body)
        }
        _ => Err("That is not something this app can do with the clipboard.".to_string()),
    }
}

/// Retires the old shared key for other devices (`retired: true`,
/// immediate), or brings it back (`false`: one card with Windows Hello on
/// the PC, held on a stale link).
#[tauri::command]
pub async fn devices_shared(app: AppHandle, retired: bool) -> Result<serde_json::Value, String> {
    if !retired && stale(&app) {
        return Err(STALE.to_string());
    }
    let (status, text) =
        post_raw(&app, SHARED_PATH, serde_json::json!({ "retired": retired })).await?;
    change_answer(status, &text)
}

/// Cleans up duplicate/inactive devices (the owner's ruling 5.6, 2026-11-21:
/// *"dry-run-first"*). Two presses with two meanings:
///
/// - `dry_run: true` is a READ. It answers the PC's `would_remove` list (names
///   and how many days since each was last seen), `total` and
///   `keep_active_30d`, and removes nothing. A read is never held on a stale
///   link.
/// - `dry_run: false` is an ACTION. It ends in the PC's OWN `devices_cleanup`
///   approval card - 202 `{"waiting": true}` while that card waits, 200
///   `{"removed": N, "kept": N}` after the owner answers - so the press is held
///   on a live link, exactly like "Bring it back". `kept_last_active` says the
///   PC made the 30-day preservation decision itself: the page never prunes, on
///   load or on a timer, and never removes a device of its own accord.
#[tauri::command]
pub async fn devices_cleanup(app: AppHandle, dry_run: bool) -> Result<serde_json::Value, String> {
    if !dry_run && stale(&app) {
        return Err(STALE.to_string());
    }
    let (status, text) = post_raw(
        &app,
        CLEANUP_PATH,
        serde_json::json!({ "dry_run": dry_run }),
    )
    .await?;
    cleanup_answer(status, &text)
}

// ---------------------------------------------------------------------------
// The key button (the owner's choice of 2026-12-12)
// ---------------------------------------------------------------------------
//
// A browser or laptop key used to be made only at the PC's terminal. The owner
// chose a button in the PC's own Settings too, behind Windows Hello, with which
// ways are allowed as a setting that also needs Windows Hello to change. The
// PC itself answers both routes only for a request from the PC (jarvis_devices
// `mint_from_settings` / `set_mint_methods`); this side adds the person: Hello
// before either request leaves, and nothing at all from a satellite.

/// Windows Hello's sentence for making a key.
const MINT_HELLO: &str = "Windows Hello: making a new key that lets another computer or \
     browser use Atlas needs your confirmation.";

/// Windows Hello's sentence for changing which ways may make one.
const MINT_METHODS_HELLO: &str = "Windows Hello: changing how new device keys can be made \
     needs your confirmation.";

/// The button is pressed somewhere that is not the PC running Atlas.
pub(crate) const MINT_NOT_HERE: &str = "Make keys on the PC that runs Atlas. This app is \
     connected to Atlas on another computer.";

/// The kinds the button offers. A phone pairs by QR code instead.
pub(crate) fn mint_kind_ok(kind: &str) -> bool {
    matches!(kind, "laptop" | "tablet")
}

/// The key out of the PC's answer, checked to look like a device key, so the
/// page is never handed anything else. Pure.
pub(crate) fn minted_key(status: u16, body: &str) -> Result<serde_json::Value, String> {
    let v = change_answer(status, body)?;
    let token = v.get("token").and_then(|t| t.as_str()).unwrap_or("");
    let device = v.get("device_id").and_then(|d| d.as_str()).unwrap_or("");
    let parts: Vec<&str> = token.split('.').collect();
    if parts.len() != 3 || parts[0] != "jdk1" || parts[1] != device || !device_id_ok(device) {
        return Err(UNREADABLE.to_string());
    }
    Ok(serde_json::json!({ "device_id": device, "token": token }))
}

/// Makes a browser or laptop key from Settings: Windows Hello first, then the
/// PC's own route. The key is handed to the page once, to show and hide; it is
/// never stored or logged here.
#[tauri::command]
pub async fn devices_mint(
    app: AppHandle,
    window: tauri::WebviewWindow,
    name: String,
    kind: String,
) -> Result<serde_json::Value, String> {
    if !base_is_loopback(&jarvis_base(&app)) {
        return Err(MINT_NOT_HERE.to_string());
    }
    let name = name.trim().to_string();
    if !label_ok(&name) || name.is_empty() {
        return Err(LABEL_BAD.to_string());
    }
    if !mint_kind_ok(&kind) {
        return Err("Pick a laptop or a tablet. A phone pairs with its QR code.".to_string());
    }
    crate::lock::require_hello(&app, &window, MINT_HELLO).await?;
    let (status, text) = post_raw(
        &app,
        MINT_PATH,
        serde_json::json!({ "name": name, "kind": kind }),
    )
    .await?;
    minted_key(status, &text)
}

/// Changes which ways may make a key (the Settings button, PowerShell). Windows
/// Hello first, either direction, as the owner asked; the PC keeps at least one
/// way on.
#[tauri::command]
pub async fn devices_mint_methods(
    app: AppHandle,
    window: tauri::WebviewWindow,
    button: bool,
    terminal: bool,
    scan: Option<bool>,
) -> Result<serde_json::Value, String> {
    if !base_is_loopback(&jarvis_base(&app)) {
        return Err(MINT_NOT_HERE.to_string());
    }
    crate::lock::require_hello(&app, &window, MINT_METHODS_HELLO).await?;
    let mut wanted = serde_json::json!({ "button": button, "terminal": terminal });
    // Left out for a PC that has no scan switch, which would refuse the word.
    if let Some(scan) = scan {
        wanted["scan"] = serde_json::json!(scan);
    }
    let (status, text) = post_raw(&app, MINT_METHODS_PATH, wanted).await?;
    change_answer(status, &text)
}

#[cfg(test)]
mod tests {

    #[test]
    fn a_browser_sign_in_code_is_this_pcs_own_web_address_and_nothing_else() {
        let good = "http://my-pc.nord:4719/sign-in#1.0123456789abcdef.AAAAAAAAAAAAAAAAAAAAAA";
        assert_eq!(
            super::browser_link_page(good).as_deref(),
            Some("http://my-pc.nord:4719/sign-in")
        );
        for bad in [
            "https://my-pc.nord:4719/sign-in#1.0123456789abcdef.AAAAAAAAAAAAAAAAAAAAAA",
            "http://evil.example:4719/sign-in#1.0123456789abcdef.AAAAAAAAAAAAAAAAAAAAAA",
            "http://my-pc.nord:4719/other#1.0123456789abcdef.AAAAAAAAAAAAAAAAAAAAAA",
            "http://my-pc.nord:0/sign-in#1.0123456789abcdef.AAAAAAAAAAAAAAAAAAAAAA",
            "http://my-pc.nord:4719/sign-in#2.0123456789abcdef.AAAAAAAAAAAAAAAAAAAAAA",
            "http://my-pc.nord:4719/sign-in#1.0123456789abcdef.short",
            "jarvis-pair:1/my-pc.nord/4719/0123456789abcdef/AAAAAAAAAAAAAAAAAAAAAA/1790000000",
        ] {
            assert_eq!(super::browser_link_page(bad), None, "{bad}");
        }
        let answer = |qr: &str| format!(r#"{{"ok": true, "qr": "{qr}", "code": "K7QM-4TXD"}}"#);
        assert!(super::start_answer_for(200, &answer(good), true).is_ok());
        assert!(super::start_answer_for(200, &answer(good), false).is_err());
    }

    #[test]
    fn the_key_button_hands_over_only_a_real_device_key() {
        // A real id is `d` and eight hex digits (device_id_ok), as the PC makes it.
        let good = r#"{"ok": true, "device_id": "d1a2b3c4e", "token": "jdk1.d1a2b3c4e.abc_DEF-1234567890abcdefghijklmnopqrstuvwxy"}"#;
        let v = super::minted_key(200, good).unwrap();
        assert_eq!(
            v["token"],
            "jdk1.d1a2b3c4e.abc_DEF-1234567890abcdefghijklmnopqrstuvwxy"
        );
        assert_eq!(v["device_id"], "d1a2b3c4e");
        for bad in [
            r#"{"ok": true, "device_id": "d1a2b3c4e", "token": "jdk1.d9999999.x"}"#,
            r#"{"ok": true, "device_id": "d1a2b3c4e", "token": "something else"}"#,
            r#"{"ok": true, "device_id": "d1a2b3c4e"}"#,
        ] {
            assert!(super::minted_key(200, bad).is_err(), "{bad}");
        }
        let off = r#"{"ok": false, "error": "Making a key from Settings is switched off."}"#;
        assert!(super::minted_key(403, off).is_err());
    }

    #[test]
    fn the_key_button_offers_a_laptop_or_a_tablet_only() {
        assert!(super::mint_kind_ok("laptop") && super::mint_kind_ok("tablet"));
        for k in ["phone", "pc", "", "Laptop"] {
            assert!(!super::mint_kind_ok(k), "{k}");
        }
        for w in [
            super::MINT_HELLO,
            super::MINT_METHODS_HELLO,
            super::MINT_NOT_HERE,
        ] {
            assert!(!w.contains("Jarvis"), "{w}");
        }
    }

    /// 2026-12-02: the capture guard is released a little AFTER the code's own
    /// lifetime, never before it (while the code can still be typed it must stay
    /// hidden) and never later than a code's life plus the grace.
    #[test]
    fn the_guard_backstop_outlives_the_code_by_the_grace_and_no_more() {
        assert_eq!(guard_release_after(600).as_secs(), 600 + GUARD_GRACE_SECS);
        assert!(guard_release_after(600).as_secs() > 600);
        assert_eq!(guard_release_after(0).as_secs(), GUARD_GRACE_SECS);
        // A huge number from the PC cannot overflow the sum.
        assert_eq!(guard_release_after(u64::MAX).as_secs(), u64::MAX);
    }

    /// The backstop exists in `pair_start`, so a closed Settings page cannot
    /// leave every window hidden from capture until the app restarts.
    #[test]
    fn pair_start_arms_the_guard_backstop() {
        let src = include_str!("devices.rs");
        let start = src.find("pub async fn pair_start").expect("pair_start");
        let body = &src[start..start + 6000];
        assert!(body.contains("release_guard_after_code(&app, started.expires_in)"));
    }
    use super::*;

    const EXAMPLE: &str = "jarvis-pair:1/jarvis-pc.tail1234.ts.net/4719/00112233445566ff/\
                           AAECAwQFBgcICQoLDA0ODw/1790000600";

    #[test]
    fn the_designs_example_reads() {
        let qr = parse_pair_qr(EXAMPLE).unwrap();
        assert_eq!(
            qr,
            PairQr {
                host: "jarvis-pc.tail1234.ts.net",
                port: 4719,
                pair_id: "00112233445566ff",
                secret: "AAECAwQFBgcICQoLDA0ODw",
                expires: 1_790_000_600,
            }
        );
        assert!(parse_pair_qr(
            "jarvis-pair:1/my-pc.nord/1/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600"
        )
        .is_ok());
    }

    #[test]
    fn anything_off_the_shape_is_refused() {
        let bad = [
            "",
            "jarvis-pair:",
            "JARVIS-PAIR:1/jarvis-pc.tail1234.ts.net/4719/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600",
            // Six parts exactly - one more, one fewer.
            "jarvis-pair:1/jarvis-pc.tail1234.ts.net/4719/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600/x",
            "jarvis-pair:1/jarvis-pc.tail1234.ts.net/4719/00112233445566ff/AAECAwQFBgcICQoLDA0ODw",
            // Something before or after, or a space.
            " jarvis-pair:1/jarvis-pc.tail1234.ts.net/4719/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600",
            "jarvis-pair:1/jarvis-pc.tail1234.ts.net/4719/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600 ",
            // Host: upper case, not a mesh name, a number, the open internet.
            "jarvis-pair:1/Jarvis-PC.tail1234.ts.net/4719/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600",
            "jarvis-pair:1/example.com/4719/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600",
            "jarvis-pair:1/100.101.2.3/4719/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600",
            "jarvis-pair:1/pc.local/4719/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600",
            "jarvis-pair:1/evil.ts.net.example.com/4719/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600",
            // Port: zero, leading zero, too big, not a number.
            "jarvis-pair:1/jarvis-pc.tail1234.ts.net/0/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600",
            "jarvis-pair:1/jarvis-pc.tail1234.ts.net/04719/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600",
            "jarvis-pair:1/jarvis-pc.tail1234.ts.net/65536/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600",
            "jarvis-pair:1/jarvis-pc.tail1234.ts.net/+4719/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600",
            // pair_id: upper-case hex, too short.
            "jarvis-pair:1/jarvis-pc.tail1234.ts.net/4719/00112233445566FF/AAECAwQFBgcICQoLDA0ODw/1790000600",
            "jarvis-pair:1/jarvis-pc.tail1234.ts.net/4719/00112233445566f/AAECAwQFBgcICQoLDA0ODw/1790000600",
            // Secret: 21 characters, padding, a plus.
            "jarvis-pair:1/jarvis-pc.tail1234.ts.net/4719/00112233445566ff/AAECAwQFBgcICQoLDA0OD/1790000600",
            "jarvis-pair:1/jarvis-pc.tail1234.ts.net/4719/00112233445566ff/AAECAwQFBgcICQoLDA0OD=/1790000600",
            "jarvis-pair:1/jarvis-pc.tail1234.ts.net/4719/00112233445566ff/AAECAwQFBgcICQoLDA0OD+/1790000600",
            // Expires: 9 or 11 digits.
            "jarvis-pair:1/jarvis-pc.tail1234.ts.net/4719/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/179000060",
            "jarvis-pair:1/jarvis-pc.tail1234.ts.net/4719/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/17900006000",
        ];
        for text in bad {
            assert_eq!(parse_pair_qr(text), Err(NOT_A_CODE), "{text:?}");
        }
        let newer = "jarvis-pair:2/jarvis-pc.tail1234.ts.net/4719/00112233445566ff/\
                     AAECAwQFBgcICQoLDA0ODw/1790000600";
        assert_eq!(parse_pair_qr(newer), Err(NEWER_CODE));
        assert_eq!(parse_pair_qr("jarvis-pair:x/a"), Err(NOT_A_CODE));
    }

    #[test]
    fn the_typed_code_is_eight_crockford_characters() {
        assert!(code_ok("K7QM-4TXD"));
        assert!(code_ok("K7QM4TXD"));
        for bad in [
            "K7QM-4TX",
            "K7QM-4TXDD",
            "K7QM-4TXI",
            "k7qm-4txd",
            "K7QM 4TXD",
            "",
            "K7-QM-4T-XD",
        ] {
            assert!(!code_ok(bad), "{bad}");
        }
    }

    /// Reads the SVG back into a grid of dark squares, so the tests check
    /// the picture itself, not only that some text came out.
    fn modules(svg: &str) -> (i32, std::collections::HashSet<(i32, i32)>) {
        let dim: i32 = svg
            .split("viewBox=\"0 0 ")
            .nth(1)
            .and_then(|s| s.split(' ').next())
            .and_then(|s| s.parse().ok())
            .expect("viewBox");
        let d = svg
            .split(" d=\"")
            .nth(1)
            .unwrap()
            .split('"')
            .next()
            .unwrap();
        let mut dark = std::collections::HashSet::new();
        for cmd in d.split('M').filter(|c| !c.is_empty()) {
            let xy = cmd
                .strip_suffix("h1v1h-1z")
                .expect("one square per command");
            let (x, y) = xy.split_once(',').unwrap();
            dark.insert((x.parse().unwrap(), y.parse().unwrap()));
        }
        (dim, dark)
    }

    #[test]
    fn the_picture_is_well_formed_and_holds_the_code() {
        let (svg, version) = qr_svg(EXAMPLE).unwrap();
        assert!(svg.starts_with("<svg xmlns=\"http://www.w3.org/2000/svg\""));
        assert!(svg.ends_with("</svg>"));
        assert_eq!(
            svg.matches('<').count(),
            4,
            "svg, rect, path and the closing tag"
        );
        // Nothing in the picture but squares: the text itself is not in it.
        assert!(!svg.contains("jarvis-pair"));
        assert!(!svg.contains("AAECAwQFBgcICQoLDA0ODw"));
        assert!((1..=7).contains(&version), "version {version}");

        let qr = qrcodegen::QrCode::encode_text(EXAMPLE, qrcodegen::QrCodeEcc::Medium).unwrap();
        let (dim, dark) = modules(&svg);
        assert_eq!(dim, qr.size() + 8, "a 4-square quiet border on each side");
        for y in 0..qr.size() {
            for x in 0..qr.size() {
                assert_eq!(qr.get_module(x, y), dark.contains(&(x + 4, y + 4)));
            }
        }
        // The top-left finder pattern: a dark 7x7 ring.
        for i in 0..7 {
            assert!(dark.contains(&(4 + i, 4)) && dark.contains(&(4, 4 + i)));
        }
        let uri = qr_data_uri(EXAMPLE).unwrap();
        assert!(uri.starts_with("data:image/svg+xml;base64,"));
    }

    #[test]
    fn the_longest_valid_text_still_draws() {
        // A 253-character host is the longest the rule allows. The design
        // (section 10) hoped for "version 10 or less" even then, but at
        // level M a version-10 code holds only 213 bytes and this text is
        // 324 - so the check here is that it draws, at a size a phone
        // camera still reads. An ordinary Tailscale name stays at 7 or
        // under (the test above).
        let label = "a".repeat(63);
        let host = format!("{label}.{label}.{label}.{}.ts.net", "b".repeat(54));
        assert_eq!(host.len(), 253);
        let text = format!(
            "jarvis-pair:1/{host}/65535/00112233445566ff/AAECAwQFBgcICQoLDA0ODw/1790000600"
        );
        assert!(parse_pair_qr(&text).is_ok());
        let (_, version) = qr_svg(&text).unwrap();
        assert!(version <= 14, "version {version}");
    }

    #[test]
    fn the_typed_address_is_made_into_a_name_and_a_port() {
        assert_eq!(
            split_address(" Jarvis-PC.tail1234.ts.net ").unwrap(),
            ("jarvis-pc.tail1234.ts.net".to_string(), None)
        );
        assert_eq!(
            split_address("http://jarvis-pc.tail1234.ts.net:4719/").unwrap(),
            ("jarvis-pc.tail1234.ts.net".to_string(), Some(4719))
        );
        assert_eq!(
            split_address("my-pc.nord.").unwrap(),
            ("my-pc.nord".to_string(), None)
        );
        for bad in [
            "",
            "   ",
            "my pc.ts.net",
            "me@pc.ts.net",
            "pc.ts.net:0",
            "pc.ts.net:x",
            "a/b",
        ] {
            assert!(split_address(bad).is_err(), "{bad:?}");
        }
        assert_eq!(address_text("pc.ts.net", Some(80)), "pc.ts.net:80");
    }

    #[test]
    fn a_tailscale_that_cannot_carry_the_phone_says_so() {
        let out = |state: &str| tailscale_note(&format!(r#"{{"BackendState":"{state}"}}"#));
        assert!(out("NeedsLogin").unwrap().contains("logged out"));
        assert!(out("Stopped").unwrap().contains("switched off"));
        assert!(out("NeedsMachineAuth").unwrap().contains("approved"));
        assert_eq!(out("Running"), None);
        assert_eq!(out("Starting"), None);
        assert_eq!(tailscale_note("not json"), None);
        assert_eq!(tailscale_note("{}"), None);
    }

    #[test]
    fn the_tailscale_name_is_read_from_self() {
        let out = r#"{"Version":"1.80.0","Self":{"DNSName":"Jarvis-PC.tail1234.ts.net.","TailscaleIPs":["100.101.2.3"]}}"#;
        assert_eq!(
            tailscale_name(out).as_deref(),
            Some("jarvis-pc.tail1234.ts.net")
        );
        assert_eq!(tailscale_name(r#"{"Self":{"DNSName":""}}"#), None);
        assert_eq!(
            tailscale_name(r#"{"Self":{"DNSName":"pc.example.com."}}"#),
            None
        );
        assert_eq!(tailscale_name(r#"{"BackendState":"Stopped"}"#), None);
        assert_eq!(tailscale_name("not json"), None);
    }

    #[test]
    fn a_mesh_name_is_used_only_when_this_pc_proves_it_both_ways() {
        // The owner's own PC, 2026-10-11: NordLynx holds 100.64.0.7 and the
        // local resolver answers `example-pc.nord` for it, forwards
        // and backwards. That name is what a QR code on that PC carries now,
        // with no typing.
        let address = Ipv4Addr::new(100, 64, 0, 7);
        let real_reverse = |ip: Ipv4Addr| (ip == address).then(|| "Example-Pc.NORD.".to_string());
        let real_forward = |name: &str| {
            if name == "example-pc.nord" {
                vec![IpAddr::V4(address)]
            } else {
                Vec::new()
            }
        };
        assert_eq!(
            mesh_name_from(&[address], &real_reverse, &real_forward).as_deref(),
            Some("example-pc.nord"),
        );

        // A resolver that names this address, but whose name does NOT resolve
        // back to it, is not proof: somebody else's name (or a stale record)
        // must never reach a QR code. This is "garbage Jarvis cannot verify".
        let elsewhere = |_: &str| vec![IpAddr::V4(Ipv4Addr::new(203, 0, 113, 7))];
        assert_eq!(mesh_name_from(&[address], &real_reverse, &elsewhere), None);
        let nothing_at_all = |_: &str| Vec::new();
        assert_eq!(
            mesh_name_from(&[address], &real_reverse, &nothing_at_all),
            None
        );

        // No reverse answer at all (no PTR): asked, exactly as before.
        let no_reverse = |_: Ipv4Addr| None;
        assert_eq!(mesh_name_from(&[address], &no_reverse, &real_forward), None);

        // A name the phone may not reach is refused however well it resolves:
        // the phone's own host rule is the last word (design 8.4).
        let not_our_kind = |_: Ipv4Addr| Some("jarvis-pc.example.com".to_string());
        let hits_our_address = |_: &str| vec![IpAddr::V4(address)];
        assert_eq!(
            mesh_name_from(&[address], &not_our_kind, &hits_our_address),
            None
        );

        // Nothing on this PC to prove: no interface, no bind address.
        assert_eq!(mesh_name_from(&[], &real_reverse, &real_forward), None);
    }

    #[test]
    fn only_the_two_meshes_address_ranges_are_probed() {
        // 100.64.0.0/10 is what Tailscale AND NordVPN Meshnet hand a device.
        for inside in ["100.64.0.0", "100.64.0.7", "100.127.255.255"] {
            assert!(
                is_mesh_address(inside.parse().unwrap()),
                "{inside} is a mesh address"
            );
        }
        // Everything else is not: the home network, a link-local address, and
        // the two addresses just outside the range - probing those would ask
        // the resolver about names that can never be the phone's way in.
        for outside in [
            "100.63.255.255",
            "100.128.0.0",
            "192.168.0.191",
            "169.254.83.107",
            "10.0.0.5",
            "0.0.0.0",
            "127.0.0.1",
        ] {
            assert!(
                !is_mesh_address(outside.parse().unwrap()),
                "{outside} is not a mesh address"
            );
        }
    }

    #[test]
    fn a_probe_that_never_answers_gives_up() {
        // The pairing panel must not wait on a resolver: the probe is given a
        // limit, and a slow one simply proves nothing (the owner is asked).
        assert_eq!(
            within(Duration::from_millis(20), || {
                std::thread::sleep(Duration::from_millis(300));
                "too late"
            }),
            None
        );
        assert_eq!(
            within(Duration::from_secs(2), || "in time"),
            Some("in time")
        );
    }

    #[test]
    fn a_refused_key_is_explained() {
        let removed = r#"{"error": "bad or missing X-Jarvis-Token", "key": "device_removed"}"#;
        let retired = r#"{"error": "bad or missing X-Jarvis-Token", "key": "shared_retired"}"#;
        assert_eq!(refused_key_words(removed), Some(KEY_REMOVED));
        assert_eq!(refused_key_words(retired), Some(SHARED_RETIRED));
        assert_eq!(
            refused_key_words(r#"{"error": "bad or missing X-Jarvis-Token"}"#),
            None
        );
        assert_eq!(refused_key_words(r#"{"key": "something_new"}"#), None);
        assert_eq!(refused_key_words(""), None);
    }

    #[test]
    fn the_device_list_never_passes_a_key_on() {
        let body = r#"{"you": "pc", "devices": [
            {"id": "pc", "name": "This PC", "kind": "pc", "removable": false},
            {"id": "d3f9a1c2e", "name": "Pixel 9", "kind": "phone", "created": 1790000000,
             "last_seen": 1790003600, "removable": true, "approval_key": false,
             "token": "jdk1.oops", "token_sha256": "c26f"}],
            "shared": {"retired": false, "retired_at": null, "last_other_seen": null,
                       "last_other_address": null, "can_bring_back_here": true},
            "pairing": {"available": true, "why_not": null}}"#;
        let v = list_answer(200, body).unwrap();
        assert_eq!(v["available"], true);
        assert_eq!(v["devices"][1]["name"], "Pixel 9");
        assert!(v["devices"][1].get("token").is_none());
        assert!(v["devices"][1].get("token_sha256").is_none());
        let missing = list_answer(404, "").unwrap();
        assert_eq!(missing["available"], false);
        assert_eq!(missing["why"], PAIRING_MISSING);
        assert!(list_answer(200, "{}").is_err());
        assert!(list_answer(500, r#"{"error": "boom"}"#).is_err());
    }

    #[test]
    fn signed_approvals_are_read_from_the_version_only_when_true() {
        let yes = r#"{"capabilities": {"pairing": {"signed_approvals": true}}}"#;
        assert!(signed_approvals_in_version(200, yes));
        for body in [
            r#"{"capabilities": {"pairing": {"signed_approvals": false}}}"#,
            r#"{"capabilities": {"pairing": {"signed_approvals": "true"}}}"#,
            r#"{"capabilities": {"pairing": {}}}"#,
            r#"{"capabilities": {"pairing": true}}"#,
            r#"{"capabilities": {}}"#,
            "not json",
        ] {
            assert!(!signed_approvals_in_version(200, body), "{body}");
        }
        assert!(!signed_approvals_in_version(500, yes));
    }

    #[test]
    fn the_approval_key_state_reaches_the_page_untouched() {
        let body = r#"{"devices": [
            {"id": "a", "name": "A", "kind": "phone", "approval_key": true},
            {"id": "b", "name": "B", "kind": "phone", "approval_key": "waiting"},
            {"id": "c", "name": "C", "kind": "phone", "approval_key": false},
            {"id": "d", "name": "D", "kind": "phone"}]}"#;
        let v = list_answer(200, body).unwrap();
        assert_eq!(v["devices"][0]["approval_key"], true);
        assert_eq!(v["devices"][1]["approval_key"], "waiting");
        assert_eq!(v["devices"][2]["approval_key"], false);
        assert!(v["devices"][3].get("approval_key").is_none());
    }

    #[test]
    fn the_session_is_cut_down_to_the_designs_fields() {
        let body = r#"{"state": "waiting_for_card", "expires_in": 512, "tries_left": 3,
            "device_name": "Pixel 9", "words": ["tulip", "anchor", "mellow", "crane"],
            "wrong_tries_from": [], "message": "Your phone asked.",
            "code": "K7QM-4TXD", "qr": "jarvis-pair:1/x", "secret": "AAEC"}"#;
        let v = session_answer(200, body).unwrap();
        assert_eq!(v["words"][3], "crane");
        assert_eq!(v["message"], "Your phone asked.");
        for leak in ["code", "qr", "secret"] {
            assert!(v.get(leak).is_none(), "{leak}");
        }
        assert_eq!(
            session_answer(200, r#"{"state": "none"}"#).unwrap()["state"],
            "none"
        );
        assert_eq!(session_answer(404, "").unwrap()["state"], "none");
        assert!(session_answer(200, "[]").is_err());
        assert!(session_active("waiting_for_phone"));
        assert!(session_active("waiting_for_card"));
        assert!(session_active("approved"));
        for ended in [
            "none",
            "done",
            "denied",
            "timed_out",
            "expired",
            "burnt",
            "cancelled",
            "refused",
        ] {
            assert!(!session_active(ended), "{ended}");
        }
    }

    #[test]
    fn a_start_answer_is_only_used_when_it_has_the_designs_shape() {
        let good = format!(
            r#"{{"ok": true, "pair_id": "00112233445566ff", "qr": "{EXAMPLE}",
                 "code": "K7QM-4TXD", "expires_in": 600, "tries_left": 3}}"#
        );
        let s = start_answer(200, &good).unwrap();
        assert_eq!(s.code, "K7QM-4TXD");
        assert_eq!((s.expires_in, s.tries_left), (600, 3));
        assert_eq!(s.qr, EXAMPLE);
        let bad_qr = good.replace("jarvis-pair:1/", "jarvis-pair:1/example.com/");
        assert!(start_answer(200, &bad_qr).is_err());
        let bad_code = good.replace("K7QM-4TXD", "K7QM-4TXI");
        assert!(start_answer(200, &bad_code).is_err());
        assert_eq!(start_answer(404, "").unwrap_err(), PAIRING_MISSING);
        let pc_only =
            r#"{"ok": false, "pc_only": true, "error": "This can only be done on the PC itself."}"#;
        assert_eq!(
            start_answer(403, pc_only).unwrap_err(),
            "This can only be done on the PC itself."
        );
    }

    #[test]
    fn only_one_real_device_id_can_be_removed() {
        assert!(device_id_ok("d3f9a1c2e"));
        for bad in [
            "pc",
            "",
            "d3f9a1c2",
            "d3f9a1c2e0",
            "D3f9a1c2e",
            "d3F9a1c2e",
            "x3f9a1c2e",
            "d3f9a1c2g",
        ] {
            assert!(!device_id_ok(bad), "{bad}");
        }
    }

    #[test]
    fn only_a_label_the_pc_would_take_is_sent() {
        // docs/MULTI-DEVICE-DESIGN.md, the first slice: the same rule the PC
        // applies (jarvis_devices.label_ok), refused here first so a label
        // that could never be accepted does not make a round trip. The empty
        // label IS valid: it is how a label is cleared, and the device goes
        // back to the name it gave itself at pairing.
        assert!(label_ok(""));
        assert!(label_ok("Garden phone"));
        assert!(label_ok("Sam's (old) phone"));
        assert!(label_ok("Zoë's tablet"));
        assert!(label_ok(&"A".repeat(40)));
        for bad in [
            &"A".repeat(41),
            "Phone\nsecond line",
            "Phone | Fake card",
            "<b>Phone</b>",
            "Phone\u{202e}gnihs",
            "Phone\ttab",
        ] {
            assert!(!label_ok(bad), "{bad:?}");
        }
    }

    #[test]
    fn a_change_says_what_happened_in_words() {
        let ok =
            change_answer(200, r#"{"ok": true, "id": "d3f9a1c2e", "name": "Pixel 9"}"#).unwrap();
        assert_eq!(ok["http"], 200);
        assert_eq!(
            change_answer(202, r#"{"waiting": true}"#).unwrap()["waiting"],
            true
        );
        assert_eq!(
            change_answer(404, r#"{"reason": "no_such_device"}"#).unwrap_err(),
            NO_SUCH_DEVICE
        );
        assert_eq!(change_answer(404, "").unwrap_err(), PAIRING_MISSING);
        assert_eq!(
            change_answer(409, r#"{"reason": "uses_it_yourself"}"#).unwrap_err(),
            USES_IT_YOURSELF
        );
        assert_eq!(
            change_answer(
                409,
                r#"{"reason": "uses_it_yourself", "error": "Pair it first."}"#
            )
            .unwrap_err(),
            "Pair it first."
        );
    }

    /// THE CLEANUP CONTRACT (Gemini ruling 5.6, 2026-11-21). The dry run and the
    /// confirm are two different answers, and 202 is a real answer for the
    /// confirm - the PC's own card is waiting and NOTHING has been removed yet.
    /// The page must be able to tell those apart, so both are held here.
    #[test]
    fn a_cleanup_answers_the_dry_run_and_the_waiting_card_separately() {
        // The dry run: a READ that says exactly what would go and why the rest
        // is kept. Nothing in this answer says a device was removed.
        let dry = cleanup_answer(
            200,
            r#"{"ok": true, "dry_run": true, "total": 4, "keep_active_30d": 2,
                "would_remove": [{"name": "Old phone", "last_seen_days": 42},
                                 {"name": "Tablet", "last_seen_days": 91}],
                "kept_last_active": true}"#,
        )
        .unwrap();
        assert_eq!(dry["http"], 200);
        assert_eq!(dry["dry_run"], true);
        assert_eq!(dry["total"], 4);
        assert_eq!(dry["keep_active_30d"], 2);
        assert_eq!(dry["kept_last_active"], true);
        assert_eq!(dry["would_remove"][0]["name"], "Old phone");
        assert_eq!(dry["would_remove"][0]["last_seen_days"], 42);
        assert_eq!(dry["would_remove"].as_array().unwrap().len(), 2);
        assert!(dry.get("removed").is_none(), "a dry run claimed a removal");
        // The confirm: 202 is the owner's card waiting - not a failure, not a
        // completion - and the page says so in words.
        let waiting = cleanup_answer(202, r#"{"ok": true, "waiting": true}"#).unwrap();
        assert_eq!(waiting["http"], 202);
        assert_eq!(waiting["waiting"], true);
        assert!(
            waiting.get("removed").is_none(),
            "a waiting card claimed a removal"
        );
        // ...and after the owner answers, the counts.
        let done = cleanup_answer(200, r#"{"ok": true, "removed": 2, "kept": 2}"#).unwrap();
        assert_eq!(done["removed"], 2);
        assert_eq!(done["kept"], 2);
        // A refusal is the PC's own words, never invented here.
        assert!(!cleanup_answer(400, r#"{"reason": "bad_request"}"#)
            .unwrap_err()
            .is_empty());
        assert_eq!(
            cleanup_answer(409, r#"{"error": "The device list is busy right now."}"#).unwrap_err(),
            "The device list is busy right now."
        );
        // A 2xx whose body is not a JSON object is unreadable, not a success.
        assert_eq!(cleanup_answer(200, "not json").unwrap_err(), UNREADABLE);
    }
}
