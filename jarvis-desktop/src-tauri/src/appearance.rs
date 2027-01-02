//! Which face Atlas wears, and how each state looks — stored where both
//! clients can reach it.
//!
//! ## Why this is not just a local setting
//!
//! The visual spec's own first sentence is that Android and the desktop cannot
//! share drawing code — one is Compose, one is a webview — so what they share
//! is DATA. A choice of face is exactly that data, and a choice that lives only
//! on the desktop is half a feature: the owner picks `orbit` on the laptop and
//! the phone carries on wearing `arc`.
//!
//! So the server is the truth when it is reachable, and the local store is a
//! cache and an offline fallback. Whichever client writes last wins, which is
//! the right rule for a single-owner machine and the wrong one for a team —
//! there is one owner here.
//!
//! ## The route exists once `appearance.patch` is applied
//!
//! `GET /api/appearance` and `POST /api/appearance` were first a proposal,
//! written up in `docs/APPEARANCE-API.md`. `backend/appearance.patch` now adds
//! both to `jarvis_hud.py` (tested by `backend/test_appearance.py`): the
//! document lives in `appearance.json` beside `config.toml`, a save publishes
//! an `appearance` event, and the write carries the same origin and token
//! checks as the other desktop-only routes. It needs no approval: it is
//! cosmetic, and `backend/README.md` says why it should stay that way.
//!
//! The backend lives on the owner's machine, not in this repo, so whether a
//! given backend has the patch is only known at run time. One without it
//! answers 404 or 501, and then every read falls back to the local store and
//! every write reports that it stayed local. That is deliberately visible in
//! the UI rather than silent: a picker that claims to have changed the phone
//! when it has not is worse than one that says it could not.
//!
//! `/api/config` was the obvious existing home and is not one — it is a read on
//! this side and a 501 on the server, so there is no write path to borrow.

use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter, Manager};
use tauri_plugin_store::StoreExt;

use crate::commands;

/// Key in the settings store.
const STORE_KEY: &str = "appearance";

/// The route this module reads and writes (`backend/appearance.patch`).
const ROUTE: &str = "/api/appearance";

/// Short: this is read on the way into a window the user is already looking at,
/// and a stalled request would leave the editor blank.
const TIMEOUT: std::time::Duration = std::time::Duration::from_millis(2_500);

/// How one state should look: a pattern, a colour, and the pattern's own knobs.
///
/// Deliberately the same shape the kit's `BIND` already uses and the same shape
/// `resolve()` takes in both renderers, so nothing has to translate.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct Binding {
    pub pattern: String,
    /// Absent for the patterns whose `kind` is `hue_sweep` — `rainbow` and
    /// `sweep` generate their own hues and ignore it, so storing a colour
    /// there would imply it does something.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub color: Option<String>,
    #[serde(default, skip_serializing_if = "serde_json::Map::is_empty")]
    pub params: serde_json::Map<String, serde_json::Value>,
}

/// The whole appearance document.
#[derive(Debug, Clone, Default, Serialize, Deserialize)]
pub struct Appearance {
    /// The face id, or `None` to leave the client's own default alone.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub face: Option<String>,
    /// State id to binding. A state that is absent keeps the spec's default,
    /// so a client that has never been edited is not a client with no face.
    #[serde(default)]
    pub bindings: BTreeMap<String, Binding>,
    /// The Galaxy's look (2026-10-28, the owner's "galaxy models"), or `None`
    /// to leave each client on its own default.
    ///
    /// One of [`GALAXY_LOOKS`]. It lives in this document rather than in each
    /// page's `localStorage` so that the HUD, the Brain window and the phone
    /// draw the same Galaxy - the phone could not see a `localStorage` key on
    /// the PC at all, which is the gap the owner reported.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub galaxy: Option<String>,
    /// Unix seconds at the last write. The tie-break between two clients.
    #[serde(default)]
    pub updated: f64,
    /// "Keep the animal still" and the animal's behaviour switches
    /// (animal.patch, 2026-09-28): the PC puts them in this document so every
    /// window, and the HUD, learns them from the one read it already makes on
    /// each `appearance` event (jarvis-link.js keeps them for the face
    /// frames, animal-shared.js). Read only: the PC ignores it in a
    /// `POST /api/appearance` - they change through `set_animal` (animal.rs).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub animal: Option<serde_json::Map<String, serde_json::Value>>,
}

/// Every Galaxy look the desktop can draw, in `galaxy-presets.js`'s own order:
/// the default first, then `BUILT_PRESETS`.
///
/// A frozen list rather than a runtime parse of the page module, because this
/// is Rust and the module is JavaScript - and a test below reads the module and
/// fails when the two disagree, which is what keeps a frozen list honest.
pub const GALAXY_LOOKS: [&str; 9] = [
    "constellation",
    "planetary-orbit",
    "neural-arbor",
    "nebula",
    "dna-helix",
    "radar-dome",
    "star-map",
    "clean-tree",
    "zen-ring",
];

/// Is `look` one this app can draw? The same shape as [`crate::spec::has_face`]:
/// a typo must be refused and named, never stored and then drawn as the
/// default, because that looks like "the choice was ignored".
pub fn has_galaxy_look(look: &str) -> bool {
    GALAXY_LOOKS.contains(&look)
}

/// The appearance as the rest of the process sees it.
///
/// Cached in memory because the tray asks for a binding on every repaint —
/// twice a second while a pattern animates — and neither a disk read nor a
/// network round trip belongs on that path.
#[derive(Default)]
pub struct AppearanceState(std::sync::Mutex<Appearance>);

impl AppearanceState {
    fn put(&self, doc: &Appearance) {
        *self
            .0
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner()) = doc.clone();
    }

    /// A copy of the whole document, for the HUD window.
    ///
    /// That window cannot ask for it (`capabilities/hud.json` grants it one
    /// command, the mic button's, and no read), so `lib.rs` pushes this into
    /// it when its page loads.
    pub fn snapshot(&self) -> Appearance {
        self.0
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner())
            .clone()
    }

    /// The owner's binding for a state, if they have set one.
    ///
    /// Returns `None` for a state they have not touched, so the caller falls
    /// through to the spec's default — a document that binds `idle` and
    /// nothing else must not blank the other seven.
    pub fn binding(&self, state_id: &str) -> Option<crate::spec::Binding> {
        let doc = self
            .0
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        let bound = doc.bindings.get(state_id)?;
        if bound.pattern.trim().is_empty() {
            return None;
        }
        Some(crate::spec::Binding {
            pattern: bound.pattern.clone(),
            color: bound.color.clone(),
            // `to`, `family` and `colors` are pattern-level slots the editor
            // does not expose. Leaving them None means `resolve` takes them
            // from the pattern, which is what an unedited binding does too.
            to: None,
            family: None,
            colors: None,
            params: bound.params.clone(),
        })
    }
}

/// Where the document that is being shown came from, so the UI can say.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Loaded {
    #[serde(flatten)]
    pub appearance: Appearance,
    /// `"server"`, `"local"`, or `"default"` when nothing has ever been saved.
    pub source: String,
    /// True when the server holds this, so the phone sees it too.
    pub shared: bool,
    /// Why it is not shared, when it is not.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub note: Option<String>,
}

/// Puts a document into the cache and repaints whatever renders from it.
///
/// Without this the Faces window edited a document nothing else read: the tray
/// carried on drawing the spec defaults while the editor said "saved". Every
/// path that learns a new document calls this.
fn adopt(app: &AppHandle, doc: &Appearance) {
    app.state::<AppearanceState>().put(doc);
    crate::tray::on_appearance_changed(app);
    let _ = app.emit(crate::events::APPEARANCE_CHANGED, ());
    // The HUD cannot hear that event - its page's own CSP refuses Tauri's
    // IPC - so its reactor, which wears this same face, is handed the
    // document directly. See `push_to_hud`.
    crate::push_to_hud(app, "appearance", doc);
}

/// Loads the stored document at startup so the tray wears it immediately.
///
/// Local only, and deliberately: this runs during `setup`, and a network read
/// there would hold the tray's first paint behind a socket timeout.
pub fn adopt_at_startup(app: &AppHandle) {
    if let Some(doc) = local(app) {
        adopt(app, &doc);
    }
}

fn now() -> f64 {
    std::time::SystemTime::now()
        .duration_since(std::time::UNIX_EPOCH)
        .map(|d| d.as_secs_f64())
        .unwrap_or_default()
}

fn client() -> Option<reqwest::Client> {
    reqwest::Client::builder()
        .connect_timeout(TIMEOUT)
        .timeout(TIMEOUT)
        .no_proxy()
        // Never follow a redirect: reqwest would carry X-Jarvis-Token to
        // wherever it points (apps security audit L1).
        .redirect(reqwest::redirect::Policy::none())
        .build()
        .ok()
}

fn local(app: &AppHandle) -> Option<Appearance> {
    app.store(commands::SETTINGS_STORE)
        .ok()
        .and_then(|store| store.get(STORE_KEY))
        .and_then(|v| serde_json::from_value(v).ok())
}

fn save_local(app: &AppHandle, doc: &Appearance) -> Result<(), String> {
    let store = app
        .store(commands::SETTINGS_STORE)
        .map_err(|e| format!("settings store unavailable: {e}"))?;
    store.set(
        STORE_KEY,
        serde_json::to_value(doc).map_err(|e| e.to_string())?,
    );
    store
        .save()
        .map_err(|e| format!("could not write the settings store: {e}"))
}

/// Reads the server's copy, or `Err` with a reason worth showing.
async fn from_server(app: &AppHandle) -> Result<Appearance, String> {
    let base = commands::jarvis_base(app);
    let client = client().ok_or("could not build an HTTP client")?;
    let headers = commands::jarvis_headers(app)?;
    let response = client
        .get(format!("{base}{ROUTE}"))
        .headers(headers)
        .send()
        .await
        .map_err(|e| {
            if e.is_connect() {
                format!("Atlas is not answering at {base}")
            } else {
                format!("{ROUTE}: {e}")
            }
        })?;

    let status = response.status();
    if status.as_u16() == 404 || status.as_u16() == 501 {
        // The expected answer today, and not an error worth alarming about.
        return Err(format!(
            "This backend has no {ROUTE} yet, so the choice stays on this machine."
        ));
    }
    if !status.is_success() {
        return Err(format!("{ROUTE} answered HTTP {}", status.as_u16()));
    }
    let body: serde_json::Value = response
        .json()
        .await
        .map_err(|e| format!("{ROUTE} returned something unreadable: {e}"))?;
    // `{"available": false}` is the API's way of saying a capability is absent,
    // and §7 says hide the feature rather than show an empty one.
    if body.get("available").and_then(|v| v.as_bool()) == Some(false) {
        return Err(format!("{ROUTE} reports the capability is not installed."));
    }
    serde_json::from_value(body).map_err(|e| format!("{ROUTE} returned an unexpected shape: {e}"))
}

// ---------------------------------------------------------------------------
// Commands
// ---------------------------------------------------------------------------

/// The appearance to show, and an honest account of where it came from.
///
/// Server first. It is the only copy the phone can also see, so a disagreement
/// between the two is resolved in favour of the one that is shared — otherwise
/// opening the editor on the desktop would quietly overwrite the phone's choice
/// with a stale local cache the next time anything was saved.
#[tauri::command]
pub async fn get_appearance(app: AppHandle) -> Loaded {
    match from_server(&app).await {
        Ok(appearance) => {
            // Mirror it locally so the next cold start has something to show
            // before the network answers.
            let _ = save_local(&app, &appearance);
            adopt(&app, &appearance);
            Loaded {
                appearance,
                source: "server".into(),
                shared: true,
                note: None,
            }
        }
        Err(why) => match local(&app) {
            Some(appearance) => {
                adopt(&app, &appearance);
                Loaded {
                    appearance,
                    source: "local".into(),
                    shared: false,
                    note: Some(why),
                }
            }
            None => Loaded {
                appearance: Appearance::default(),
                source: "default".into(),
                shared: false,
                note: Some(why),
            },
        },
    }
}

/// Re-reads the server's copy after an `appearance` event (stream.rs) and
/// wears it. Read-only towards the server - it never posts - so a save made
/// here, which the server announces back as an event, does not loop. A
/// failure keeps what is already worn: the event is a convenience, and the
/// next window that opens asks again anyway.
pub async fn refresh_from_server(app: &AppHandle) {
    if let Ok(doc) = from_server(app).await {
        let _ = save_local(app, &doc);
        adopt(app, &doc);
    }
}

/// The appearance document this process is already wearing, from memory.
///
/// For a window that only needs to DRAW the owner's face - the Widget's live
/// face - rather than show where it came from. Unlike [`get_appearance`] it
/// makes no network call and broadcasts nothing, so a window may call it
/// from its own `appearance-changed` listener without starting a loop (that
/// command re-broadcasts the event every time it is called).
#[tauri::command]
pub fn appearance_snapshot(app: AppHandle) -> Appearance {
    app.state::<AppearanceState>().snapshot()
}

/// One state's colour for the window chrome - see [`appearance_colours`].
#[derive(Debug, Clone, Serialize)]
pub struct ChromeColour {
    /// `#rrggbb`.
    pub hex: String,
    /// The colour's palette family, deep to mist, when it has one.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub ramp: Option<Vec<String>>,
    /// This colour's index in `ramp`.
    #[serde(skip_serializing_if = "Option::is_none")]
    pub step: Option<usize>,
}

/// The owner's state colours, as fixed values the window chrome can use: the
/// Brain's state dots and the accent (jarvis-link.js `followAppearance`).
///
/// Only the states the owner has bound. An unbound state keeps the colour
/// theme.css tuned for it, because those were measured against every theme's
/// surfaces and a spec default re-derived here would undo that. From memory,
/// like [`appearance_snapshot`]: no network, no broadcast.
#[tauri::command]
pub fn appearance_colours(app: AppHandle) -> BTreeMap<String, ChromeColour> {
    let state = app.state::<AppearanceState>();
    let mut out = BTreeMap::new();
    for id in [
        "idle",
        "listening",
        "thinking",
        "speaking",
        "approval",
        "standby",
        "error",
        "banked",
    ] {
        let Some(bind) = state.binding(id) else {
            continue;
        };
        let rgb = crate::spec::static_colour(&bind);
        let (ramp, step) = match crate::spec::family_ramp_of(rgb) {
            Some((ramp, i)) => (
                Some(ramp.into_iter().map(crate::spec::rgb_hex).collect()),
                Some(i),
            ),
            None => (None, None),
        };
        out.insert(
            id.to_string(),
            ChromeColour {
                hex: crate::spec::rgb_hex(rgb),
                ramp,
                step,
            },
        );
    }
    out
}

/// Saves. Always locally; to the server too when there is one.
///
/// The local write happens FIRST and unconditionally. A save that only
/// succeeded when the backend was up would lose the owner's work every time
/// they edited with Atlas stopped, which is exactly when someone sits down to
/// fiddle with how it looks.
#[tauri::command]
pub async fn set_appearance(app: AppHandle, appearance: Appearance) -> Result<Loaded, String> {
    let mut doc = appearance;
    doc.updated = now();
    save_local(&app, &doc)?;
    // Before the network, not after: the desktop must obey a save even when
    // the backend is unreachable, and the editor's own window is the last
    // place that should be the only one that changed.
    adopt(&app, &doc);

    let base = commands::jarvis_base(&app);
    let Some(client) = client() else {
        return Ok(Loaded {
            appearance: doc,
            source: "local".into(),
            shared: false,
            note: Some("could not build an HTTP client".into()),
        });
    };
    let headers = match commands::jarvis_headers(&app) {
        Ok(headers) => headers,
        Err(err) => {
            return Ok(Loaded {
                appearance: doc,
                source: "local".into(),
                shared: false,
                note: Some(err),
            })
        }
    };

    let sent = client
        .post(format!("{base}{ROUTE}"))
        .headers(headers)
        .json(&doc)
        .send()
        .await;

    let note = match sent {
        Ok(response) if response.status().is_success() => None,
        Ok(response) => Some(match response.status().as_u16() {
            404 | 501 => format!(
                "Saved on this machine. This backend has no {ROUTE}, so the phone \
                 will not see it."
            ),
            code => format!("Saved on this machine. {ROUTE} answered HTTP {code}."),
        }),
        Err(err) if err.is_connect() => Some(format!(
            "Saved on this machine. Atlas is not answering at {base}, so the phone \
             will not see it yet."
        )),
        Err(err) => Some(format!("Saved on this machine. {ROUTE}: {err}")),
    };

    // Each face keeps its own colours, and the PC is what knows them: after a
    // change of face it holds different colours from the ones just sent. Read
    // its copy back so every window wears those.
    if note.is_none() {
        if let Ok(kept) = from_server(&app).await {
            let _ = save_local(&app, &kept);
            adopt(&app, &kept);
            doc = kept;
        }
    }

    Ok(Loaded {
        appearance: doc,
        shared: note.is_none(),
        source: if note.is_none() {
            "server".into()
        } else {
            "local".into()
        },
        note,
    })
}

/// The stored document with `face` replaced, and nothing else touched.
///
/// The HUD's face models icon is the caller (`hud_set_face`): it may change
/// WHICH face Atlas wears and nothing else - not one binding, colour, pattern
/// or animal switch - so this is the owner's document with one field set. An
/// id the spec does not define is REFUSED rather than stored: `faces.html`
/// draws its first face for an unknown id, so a typo would look like "the
/// choice was ignored" instead of saying so.
pub fn with_face(doc: &Appearance, face: &str) -> Result<Appearance, String> {
    let face = face.trim();
    if face.is_empty() {
        return Err("A face needs a name.".into());
    }
    if !crate::spec::has_face(face) {
        return Err(format!("{face} is not one of Atlas's faces."));
    }
    let mut next = doc.clone();
    next.face = Some(face.to_string());
    Ok(next)
}

/// The HUD's face models icon: ONE face id, saved through the SAME path the
/// Faces window's own save uses ([`set_appearance`] - this PC's store first,
/// then `POST /api/appearance`), so a reload keeps it and the phone wears it
/// too.
///
/// The document to change is READ FIRST ([`get_appearance`]), not taken from
/// this process's cache. The server is the truth (`appearance.rs`'s own rule),
/// and saving a document built from a stale or empty cache would post an
/// appearance with no bindings - wiping the colours the owner set in the
/// Faces window or on the phone. `get_appearance` already falls back to this
/// machine's store and then to the default, so an unreachable PC costs one
/// short timeout, never a lost setting.
///
/// Cosmetic, so no approval card: `backend/README.md` says why the appearance
/// route needs none.
#[tauri::command]
pub async fn hud_set_face(app: AppHandle, face: String) -> Result<Loaded, String> {
    let current = get_appearance(app.clone()).await;
    let doc = with_face(&current.appearance, &face)?;
    set_appearance(app, doc).await
}

/// The stored document with `galaxy` replaced, and nothing else touched.
///
/// The HUD's Look switch is the caller (`hud_set_galaxy_look`): it may change
/// WHICH Galaxy the owner is looking at and nothing else - not one binding,
/// colour, pattern, face or animal switch - so this is the owner's document
/// with one field set. An id the app cannot draw is REFUSED rather than
/// stored: `galaxy-presets.js`'s own `storedPreset` would draw the constellation
/// for it, which looks exactly like "the choice was ignored".
pub fn with_galaxy(doc: &Appearance, look: &str) -> Result<Appearance, String> {
    let look = look.trim();
    if look.is_empty() {
        return Err("A Galaxy look needs a name.".into());
    }
    if !has_galaxy_look(look) {
        return Err(format!("{look} is not one of the Galaxy's looks."));
    }
    let mut next = doc.clone();
    next.galaxy = Some(look.to_string());
    Ok(next)
}

/// The HUD's Look switch: ONE look id, saved through the SAME path the Faces
/// window's own save uses ([`set_appearance`] - this PC's store first, then
/// `POST /api/appearance`), so the phone draws it too and a reload keeps it.
///
/// The document to change is READ FIRST ([`get_appearance`]), not taken from
/// this process's cache - the same reason [`hud_set_face`] does: posting a
/// document built from a stale cache would wipe the face or the colours the
/// owner set on the other device.
///
/// Cosmetic, so no approval card: a look changes nothing but the picture.
#[tauri::command]
pub async fn hud_set_galaxy_look(app: AppHandle, look: String) -> Result<Loaded, String> {
    let current = get_appearance(app.clone()).await;
    let doc = with_galaxy(&current.appearance, &look)?;
    set_appearance(app, doc).await
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A document that binds one state must not blank the other seven.
    ///
    /// This is the bug the cache exists to make impossible in the other
    /// direction, and the one it could easily introduce in this one: a lookup
    /// that returned `Some(default)` for an unbound state would override the
    /// spec with an empty pattern everywhere.
    #[test]
    fn an_unbound_state_falls_through_to_the_spec() {
        let state = AppearanceState::default();
        state.put(&Appearance {
            galaxy: None,
            face: None,
            bindings: [(
                "idle".to_string(),
                Binding {
                    pattern: "pulse".into(),
                    color: Some("violet-4".into()),
                    params: Default::default(),
                },
            )]
            .into_iter()
            .collect(),
            updated: 1.0,
            animal: None,
        });
        assert!(state.binding("idle").is_some(), "the bound state was lost");
        assert!(
            state.binding("thinking").is_none(),
            "an unbound state overrode the spec instead of falling through"
        );
        assert!(state.binding("banked").is_none());
    }

    /// An empty pattern is not a binding. It would resolve to the fallback
    /// colour on every surface, which looks like the icon breaking.
    #[test]
    fn a_blank_pattern_is_not_treated_as_a_choice() {
        let state = AppearanceState::default();
        state.put(&Appearance {
            galaxy: None,
            face: None,
            bindings: [(
                "idle".to_string(),
                Binding {
                    pattern: "   ".into(),
                    color: None,
                    params: Default::default(),
                },
            )]
            .into_iter()
            .collect(),
            updated: 1.0,
            animal: None,
        });
        assert!(state.binding("idle").is_none());
    }

    /// The editor's per-binding params are where three of the eight states
    /// actually live — `thinking` is `sweep` narrowed to a 58° band. Dropping
    /// them renders the pattern's generic default instead.
    #[test]
    fn params_survive_the_conversion() {
        let state = AppearanceState::default();
        let mut params = serde_json::Map::new();
        params.insert("span_deg".into(), serde_json::json!(58));
        state.put(&Appearance {
            galaxy: None,
            face: None,
            bindings: [(
                "thinking".to_string(),
                Binding {
                    pattern: "sweep".into(),
                    color: None,
                    params,
                },
            )]
            .into_iter()
            .collect(),
            updated: 1.0,
            animal: None,
        });
        let bound = state.binding("thinking").expect("binding lost");
        assert_eq!(bound.params.get("span_deg"), Some(&serde_json::json!(58)));
    }

    #[test]
    fn the_hud_snapshot_is_the_whole_document() {
        // The HUD's reactor picks its face from `face` and its colours from
        // `bindings`, so the push has to carry both, as the page will read
        // them: the same field names the Faces window saves.
        let state = AppearanceState::default();
        let mut doc = Appearance {
            face: Some("orbit".into()),
            ..Default::default()
        };
        doc.bindings.insert(
            "thinking".into(),
            Binding {
                pattern: "breathe".into(),
                color: Some("amber-4".into()),
                params: serde_json::Map::new(),
            },
        );
        state.put(&doc);
        let pushed = serde_json::to_value(state.snapshot()).unwrap();
        assert_eq!(pushed["face"], "orbit");
        assert_eq!(pushed["bindings"]["thinking"]["pattern"], "breathe");
        assert_eq!(pushed["bindings"]["thinking"]["color"], "amber-4");
    }

    #[test]
    fn a_binding_round_trips() {
        let json = r#"{"pattern":"breathe","color":"ice-3"}"#;
        let b: Binding = serde_json::from_str(json).unwrap();
        assert_eq!(b.pattern, "breathe");
        assert_eq!(b.color.as_deref(), Some("ice-3"));
        // `params` is absent rather than an empty object, so the document the
        // phone receives is the document the desktop meant.
        assert_eq!(serde_json::to_string(&b).unwrap(), json);
    }

    #[test]
    fn a_hue_generating_pattern_stores_no_colour() {
        // `rainbow` and `sweep` are `hue_sweep`: they generate their own hues
        // and ignore the colour. Writing one anyway would imply it does
        // something.
        let b: Binding = serde_json::from_str(r#"{"pattern":"rainbow"}"#).unwrap();
        assert!(b.color.is_none());
        assert_eq!(
            serde_json::to_string(&b).unwrap(),
            r#"{"pattern":"rainbow"}"#
        );
    }

    #[test]
    fn an_empty_document_is_not_a_document_with_no_face() {
        // A state that is absent keeps the spec's default. A client that has
        // never been edited must not render as unbound.
        let a: Appearance = serde_json::from_str("{}").unwrap();
        assert!(a.face.is_none());
        assert!(a.bindings.is_empty());
    }

    #[test]
    fn the_animal_switches_ride_along_and_reach_the_hud() {
        // animal.patch puts them in GET /api/appearance; the HUD and every
        // window read them from this same document.
        let json = r#"{"face":"redpanda","bindings":{},"updated":1.0,"animal":{"still":true,"nods":false}}"#;
        let a: Appearance = serde_json::from_str(json).unwrap();
        let state = AppearanceState::default();
        state.put(&a);
        let pushed = serde_json::to_value(state.snapshot()).unwrap();
        assert_eq!(pushed["animal"]["still"], true);
        assert_eq!(pushed["animal"]["nods"], false);
        // An older PC sends none, and none is written back.
        let old: Appearance = serde_json::from_str(r#"{"face":"orbit"}"#).unwrap();
        assert!(old.animal.is_none());
        assert!(serde_json::to_value(&old).unwrap().get("animal").is_none());
    }

    #[test]
    fn unknown_fields_from_a_newer_client_do_not_break_the_read() {
        // The phone may write a field this build has never heard of. Refusing
        // the whole document over it would make the older client unusable.
        let json = r#"{"face":"orbit","bindings":{},"updated":1.0,"mood":"calm"}"#;
        let a: Appearance = serde_json::from_str(json).unwrap();
        assert_eq!(a.face.as_deref(), Some("orbit"));
    }

    /// The HUD's face picker changes WHICH face is worn and nothing else.
    ///
    /// This is the bug the feature could introduce, and it would be silent:
    /// `set_appearance` posts the WHOLE document, so a face change built on an
    /// empty document would save `bindings: {}` and wipe every colour the
    /// owner set in the Faces window or on the phone. `with_face` must carry
    /// the document through untouched apart from `face`.
    #[test]
    fn a_face_change_keeps_every_binding_and_the_animal_switches() {
        let mut animal = serde_json::Map::new();
        animal.insert("still".into(), serde_json::json!(true));
        animal.insert("nods".into(), serde_json::json!(false));
        let mut doc = Appearance {
            face: Some("arc".into()),
            updated: 42.0,
            animal: Some(animal),
            ..Default::default()
        };
        doc.bindings.insert(
            "thinking".into(),
            Binding {
                pattern: "sweep".into(),
                color: Some("ice-3".into()),
                params: serde_json::Map::new(),
            },
        );
        let next = with_face(&doc, "redpanda").expect("red panda is a spec face");
        assert_eq!(next.face.as_deref(), Some("redpanda"));
        assert_eq!(
            next.updated, 42.0,
            "the timestamp was rewritten before the save"
        );
        assert_eq!(next.bindings.len(), 1, "a binding was dropped");
        assert_eq!(next.bindings["thinking"].pattern, "sweep");
        assert_eq!(next.bindings["thinking"].color.as_deref(), Some("ice-3"));
        assert_eq!(
            next.animal.as_ref().and_then(|a| a.get("still")),
            Some(&serde_json::json!(true)),
            "the animal switches were dropped"
        );
        // The document the picker started from is untouched: the caller may
        // still be holding it.
        assert_eq!(doc.face.as_deref(), Some("arc"));
    }

    /// An id the renderer cannot draw is refused, never stored.
    ///
    /// `faces.html` falls back to its first face for an unknown id, so a
    /// stored typo looks exactly like "the choice was ignored" - the one
    /// failure this feature must not have.
    #[test]
    fn a_face_the_spec_does_not_have_is_refused() {
        let doc = Appearance::default();
        for bad in ["", "   ", "not-a-face", "Arc", "../arc"] {
            let refused = with_face(&doc, bad);
            assert!(refused.is_err(), "{bad:?} was accepted as a face");
        }
        // And the error is the PC's own sentence, not an empty string.
        let message = with_face(&doc, "not-a-face").unwrap_err();
        assert!(
            message.contains("not-a-face"),
            "the refusal does not say what was refused"
        );
    }

    /// A Galaxy look change keeps the face, every binding and the animal
    /// switches - it sets ONE field.
    #[test]
    fn a_look_change_keeps_the_face_the_bindings_and_the_animal_switches() {
        let mut animal = serde_json::Map::new();
        animal.insert("still".into(), serde_json::json!(true));
        let mut doc = Appearance {
            face: Some("redpanda".into()),
            galaxy: Some("nebula".into()),
            updated: 42.0,
            animal: Some(animal),
            ..Default::default()
        };
        doc.bindings.insert(
            "idle".into(),
            Binding {
                pattern: "breathe".into(),
                color: Some("ice-3".into()),
                params: serde_json::Map::new(),
            },
        );
        let next = with_galaxy(&doc, "dna-helix").expect("the DNA helix is a built look");
        assert_eq!(next.galaxy.as_deref(), Some("dna-helix"));
        assert_eq!(
            next.face.as_deref(),
            Some("redpanda"),
            "choosing a Galaxy look changed the face"
        );
        assert_eq!(next.bindings.len(), 1, "a binding was dropped");
        assert_eq!(next.bindings["idle"].pattern, "breathe");
        assert_eq!(next.updated, 42.0, "the timestamp was rewritten");
        assert_eq!(
            next.animal.as_ref().and_then(|a| a.get("still")),
            Some(&serde_json::json!(true)),
        );
        // The caller's document is untouched.
        assert_eq!(doc.galaxy.as_deref(), Some("nebula"));
    }

    /// A look the page module does not build is refused, never stored.
    #[test]
    fn a_galaxy_look_the_module_does_not_build_is_refused() {
        let doc = Appearance::default();
        for bad in ["", "   ", "not-a-look", "Nebula", "../nebula"] {
            let refused = with_galaxy(&doc, bad);
            assert!(refused.is_err(), "{bad:?} was accepted as a Galaxy look");
        }
        let message = with_galaxy(&doc, "not-a-look").unwrap_err();
        assert!(
            message.contains("not-a-look"),
            "the refusal does not say what was refused"
        );
    }

    /// The frozen list IS `galaxy-presets.js`'s own list.
    ///
    /// A source-text pin, the same guard the tray's and the HUD's own pins use:
    /// this is Rust and that list is JavaScript, so the only honest check is
    /// reading the module. A look added there must be added here; a look renamed
    /// there must be renamed here, or this fails.
    #[test]
    fn the_look_list_is_the_page_modules_own() {
        let path = std::path::Path::new(env!("CARGO_MANIFEST_DIR"))
            .join("..")
            .join("src")
            .join("galaxy-presets.js");
        let js = std::fs::read_to_string(&path)
            .unwrap_or_else(|e| panic!("could not read {}: {e}", path.display()));

        // The default look, from the module's own `DEFAULT_PRESET`.
        let said = js
            .split("DEFAULT_PRESET = \"")
            .nth(1)
            .and_then(|rest| rest.split('"').next())
            .expect("galaxy-presets.js no longer names a DEFAULT_PRESET");
        assert_eq!(
            GALAXY_LOOKS[0], said,
            "the default look is not the module's default any more"
        );

        // Every built look in the module is in this list, and nothing else.
        let built = js
            .split("BUILT_PRESETS = Object.freeze([")
            .nth(1)
            .and_then(|rest| rest.split("])").next())
            .expect("galaxy-presets.js no longer lists BUILT_PRESETS");
        let mut ids: Vec<&str> = built
            .split("id: \"")
            .skip(1)
            .filter_map(|rest| rest.split('"').next())
            .collect();
        ids.sort_unstable();
        let mut mine: Vec<&str> = GALAXY_LOOKS.iter().skip(1).copied().collect();
        mine.sort_unstable();
        assert_eq!(
            ids, mine,
            "the looks this app offers are not the looks galaxy-presets.js builds"
        );
    }
}
