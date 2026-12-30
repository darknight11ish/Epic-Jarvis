//! Which code a published release is made of, and whether an update may run
//! without a press.
//!
//! The updater's signature covers the installer's bytes only. The backend half
//! is patched from the Atlas program folder, moved to the commit the release
//! names, so that commit is signed too (2026-12-30): CI signs
//! [`signed_text`] with the same key as the installer and puts the signature in
//! `latest.json` as `source_signature`. No signature, or a wrong one, means the
//! folder is not moved.
//!
//! What this does **not** protect against: someone who can get a change merged
//! into `main` gets it built and signed like any other release.
//!
//! Every function here is pure.

use base64::Engine as _;
use minisign_verify::{PublicKey, Signature};

/// The exact text CI signs (`scripts/updater-manifest.mjs`, `signedSourceText`,
/// and `backend/jarvis_update.py`, `_signed_source_text`).
pub fn signed_text(version: &str, commit: &str) -> String {
    format!("atlas-source-v1\nversion={version}\ncommit={commit}\n")
}

/// A base64 minisign file (the form Tauri writes keys and signatures in).
fn decoded(b64: &str) -> Option<String> {
    let bytes = base64::engine::general_purpose::STANDARD
        .decode(b64.trim())
        .ok()?;
    String::from_utf8(bytes).ok()
}

/// The commit a release was built from, only when its signature proves it for
/// this version. `pubkey` is `plugins.updater.pubkey` from `tauri.conf.json`.
pub fn verified_commit(
    pubkey: &str,
    version: &str,
    commit: Option<&str>,
    signature: Option<&str>,
) -> Result<String, &'static str> {
    let commit = commit
        .map(str::trim)
        .filter(|c| c.len() == 40 && c.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f')))
        .ok_or("the release does not say which code it was built from")?;
    let signature = signature
        .filter(|s| !s.trim().is_empty())
        .ok_or("the release has no signed record of its code")?;
    let bad = "the release's signed record of its code does not check out";
    let key = decoded(pubkey)
        .and_then(|text| PublicKey::decode(&text).ok())
        .ok_or(bad)?;
    let signature = decoded(signature)
        .and_then(|text| Signature::decode(&text).ok())
        .ok_or(bad)?;
    key.verify(signed_text(version, commit).as_bytes(), &signature, true)
        .map_err(|_| bad)?;
    Ok(commit.to_string())
}

/// Parts of a path that make a change wait for a press: approvals, the gate,
/// what may leave the PC, the updater itself, permissions, dependencies and the
/// scripts that change the owner's files.
const ASK_PATHS: &[&str] = &[
    ".github/",
    "jarvis_rules",
    "jarvis_gate",
    "jarvis_asks_first",
    "jarvis_preapproval",
    "jarvis_agent",
    "jarvis_mcp",
    "jarvis_token",
    "jarvis_owner_check",
    "egress",
    "outside_log",
    "jarvis_update",
    "release_source",
    "src/update.rs",
    "backend_update.rs",
    "tauri.conf.json",
    "capabilities/",
    "permissions/",
    "Cargo.toml",
    "Cargo.lock",
    "package.json",
    "package-lock.json",
    "requirements",
    "jarvis-framework.toml",
    "build.rs",
    ".gitattributes",
    "src/commands.rs",
    "src/lock.rs",
    ".patch",
    "tools/",
    "scripts/",
    "plugins/",
];

/// Code whose new files, or new lines, are looked at.
const CODE_ROOTS: &[&str] = &[
    "backend/",
    "jarvis-backend/",
    "jarvis-desktop/src-tauri/src/",
    "jarvis-desktop/src/",
];

/// Words in an added line that may mean new network, program or code loading.
const ASK_WORDS: &[&str] = &[
    // Split so the plain-words check does not read this search pattern as
    // something shown to the owner.
    concat!("sock", "et"),
    "urlopen",
    "urllib.request",
    "requests.",
    "http://",
    "https://",
    "subprocess",
    "ctypes",
    "__import__",
    "importlib",
    "eval(",
    "exec(",
    "reqwest",
    "TcpStream",
    "Command::new",
    "std::process",
    "fetch(",
    "XMLHttpRequest",
    "WebSocket",
];

/// Tests that never run on the owner's PC. The backend's suites DO run there
/// during an update, so they are looked at like any other code.
fn is_test(path: &str) -> bool {
    path.starts_with("jarvis-desktop/tests/")
}

fn is_doc(path: &str) -> bool {
    path.starts_with("docs/") || path.ends_with(".md")
}

/// Why this change needs the owner's press, or `None` when nothing listed was
/// found. `None` is not "safe": it only means no listed change.
///
/// `name_status` is `git diff --name-status --no-renames` and `added` is
/// `git diff --unified=0` over [`CODE_ROOTS`].
pub fn needs_a_press(name_status: &str, added: &str) -> Option<String> {
    for line in name_status.lines() {
        let Some((status, path)) = line.split_once('\t') else {
            continue;
        };
        if is_test(path) || is_doc(path) {
            continue;
        }
        if ASK_PATHS.iter().any(|part| path.contains(part)) {
            return Some(format!("it changes {path}"));
        }
        if status == "A" && CODE_ROOTS.iter().any(|root| path.starts_with(root)) {
            return Some(format!("it adds a new program file, {path}"));
        }
    }
    let mut file = "";
    // File headers are read only outside a hunk: an added line can look like one.
    let mut in_hunk = false;
    for line in added.lines() {
        if line.starts_with("diff --git ") {
            in_hunk = false;
            continue;
        }
        if line.starts_with("@@") {
            in_hunk = true;
            continue;
        }
        if !in_hunk {
            if let Some(path) = line.strip_prefix("+++ b/") {
                file = path;
            }
            continue;
        }
        let Some(code) = line.strip_prefix('+') else {
            continue;
        };
        if is_test(file) || is_doc(file) || !CODE_ROOTS.iter().any(|r| file.starts_with(r)) {
            continue;
        }
        if ASK_WORDS.iter().any(|word| code.contains(word)) {
            return Some(format!(
                "it adds code to {file} that can reach the network or run programs"
            ));
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::{needs_a_press, verified_commit};

    // A throwaway test key, made only for these vectors. The same ones are in
    // backend/test_phone_authorized_update.py.
    const PUB: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IG1pbmlzaWduIHB1YmxpYyBrZXk6IHRlc3QKUldSQlZFeEJVMVJUVkFPaEI3L3p6aEMrSFhEZEdPZEx3SmxuNU5Zd202VU5YeDNjaG1RU1ZURzQK";
    const SIG: &str = "dW50cnVzdGVkIGNvbW1lbnQ6IHNpZ25hdHVyZSBmcm9tIHRhdXJpIHNlY3JldCBrZXkKUlVSQlZFeEJVMVJUVkxIOFg5Y3hqYmhjRTNrOHNJbkNiRVRRVDc2THRsK1VacVdrcTIyNk1BSWQ1Z2wyUGRFbktxVHVOeGM5RGxGWTlHMWYyMUIzZndKSXZXR2MxR0l1VXc4PQp0cnVzdGVkIGNvbW1lbnQ6IHRpbWVzdGFtcDoxNzk4NjAwMDAwCWZpbGU6c291cmNlLnR4dApLTzZZazd0cW1HOEJUWEtBbDYwQ1Jrd3YzS0hGazZFb1JBMFBrdllDYlJiaFJHSXR4bVErU1ZialdwNlB2dDFVK05ZUmthdHNWTmVaZHhoVmtkMldCQT09Cg==";
    const COMMIT: &str = "0123456789abcdef0123456789abcdef01234567";

    #[test]
    fn only_a_signed_commit_for_this_version_is_accepted() {
        let ok = verified_commit(PUB, "0.2.900", Some(COMMIT), Some(SIG));
        assert_eq!(ok.as_deref(), Ok(COMMIT));
        let other = "1123456789abcdef0123456789abcdef01234567";
        for (version, commit, signature) in [
            ("0.2.901", Some(COMMIT), Some(SIG)),
            ("0.2.900", Some(other), Some(SIG)),
            ("0.2.900", Some("0123456"), Some(SIG)),
            ("0.2.900", None, Some(SIG)),
            ("0.2.900", Some(COMMIT), None),
            ("0.2.900", Some(COMMIT), Some("bm90IGEgc2lnbmF0dXJl")),
        ] {
            assert!(
                verified_commit(PUB, version, commit, signature).is_err(),
                "{version} {commit:?}"
            );
        }
    }

    #[test]
    fn listed_changes_wait_for_a_press() {
        assert_eq!(
            needs_a_press("M\tdocs/a.md\nM\tjarvis-desktop/tests/x.mjs", ""),
            None
        );
        assert_eq!(needs_a_press("M\tbackend/jarvis_quick.py", ""), None);
        for row in [
            "M\tbackend/jarvis_rules.py",
            "M\tjarvis-desktop/src-tauri/capabilities/default.json",
            "M\ttools/repair_live_backend_gaps.py",
            "M\tbackend/requirements.lock",
            "A\tbackend/jarvis_new.py",
        ] {
            assert!(needs_a_press(row, "").is_some(), "{row}");
        }
        let diff = "+++ b/backend/jarvis_quick.py\n@@ -1 +1 @@\n+import socket\n";
        assert!(needs_a_press("M\tbackend/jarvis_quick.py", diff).is_some());
        let test_only = "+++ b/jarvis-desktop/tests/x.mjs\n@@ -1 +1 @@\n+fetch(x)\n";
        assert_eq!(needs_a_press("", test_only), None);
        // An added line that looks like a file header does not change the file.
        let spoof = "+++ b/backend/a.py\n@@ -1 +2 @@\n+++ b/docs/x.md\n+import socket\n";
        assert!(needs_a_press("", spoof).is_some());
    }
}
