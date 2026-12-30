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

/// Parts of a path that make a change wait for a press. The owner chose "only
/// rule changes" (2026-12-30): approval rules and permissions, the updater, and
/// the add-ons Atlas depends on wait; new features install by themselves.
const ASK_PATHS: &[&str] = &[
    // Approval rules and permissions.
    "jarvis_rules",
    "jarvis_gate",
    "jarvis_asks_first",
    "jarvis_preapproval",
    "jarvis_agent",
    "jarvis_token",
    "jarvis_owner_check",
    "jarvis-framework.toml",
    "tauri.conf.json",
    "capabilities/",
    "permissions/",
    "src/commands.rs",
    "src/lock.rs",
    // What may leave the PC.
    "egress",
    "outside_log",
    // The updater, and the scripts and tools it runs on this PC.
    "jarvis_update",
    "release_source",
    "src/update.rs",
    "backend_update.rs",
    "update_backend.py",
    "update_checks.py",
    "update_rollback.py",
    "reconcile_live_backend",
    "repair_live_backend",
    "enable_new_tools",
    "hud-deltas",
    "scripts/",
    ".patch",
    "desktop-release.yml",
    // Add-ons: other people's code Atlas runs or depends on.
    "jarvis_mcp",
    "jarvis_packs",
    "jarvis_plugins",
    "plugins/loader",
    "Cargo.toml",
    "Cargo.lock",
    "package.json",
    "package-lock.json",
    "requirements",
    "build.rs",
];

/// Tests and documents change no rule.
fn is_test_or_doc(path: &str) -> bool {
    path.starts_with("jarvis-desktop/tests/")
        || path.starts_with("backend/test_")
        || path.starts_with("jarvis-backend/test_")
        || path.starts_with("docs/")
        || path.ends_with(".md")
}

/// Why this change needs the owner's press, or `None` when nothing listed was
/// found. `None` is not "safe": it only means no listed file changed.
///
/// `name_status` is `git diff --name-status --no-renames`.
pub fn needs_a_press(name_status: &str) -> Option<String> {
    name_status
        .lines()
        .filter_map(|line| line.split_once('\t').map(|(_, path)| path))
        .filter(|path| !is_test_or_doc(path))
        .find(|path| ASK_PATHS.iter().any(|part| path.contains(part)))
        .map(|path| format!("it changes {path}"))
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
    fn only_rule_updater_and_add_on_changes_wait_for_a_press() {
        // New features, even ones that add files or reach the internet, install.
        for row in [
            "A\tbackend/jarvis_new.py",
            "M\tbackend/jarvis_quick.py",
            "A\tplugins/ready/new/plugin.json",
            "M\tdocs/a.md",
            "M\tbackend/test_jarvis_gate.py",
        ] {
            assert_eq!(needs_a_press(row), None, "{row}");
        }
        for row in [
            "M\tbackend/jarvis_rules.py",
            "M\tjarvis-desktop/src-tauri/capabilities/default.json",
            "M\ttools/repair_live_backend_gaps.py",
            "M\tbackend/requirements.lock",
            "M\tjarvis-desktop/src-tauri/src/update.rs",
        ] {
            assert!(needs_a_press(row).is_some(), "{row}");
        }
    }
}
