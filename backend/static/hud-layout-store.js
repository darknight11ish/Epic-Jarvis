/**
 * hud-layout-store.js - where the desktop HUD's layout is kept (H1 of the
 * editable-HUD design; Gemini rulings 23-28, 2026-10-21).
 *
 * ONE STORE, ONE COMMAND. The layout is saved through the desktop settings
 * store (`jarvis-desktop.json`) with the Rust commands `get_hud_layout` /
 * `set_hud_layout`, the same appearance-class surface as `theme`: no backend
 * call, no pairing token, no approval card. The Settings picker uses this
 * module, and the HUD's injected bootstrap reads through it.
 *
 * THE OLD THREE-WAY SETTING IS MIGRATED, NOT RESET. Before this model, the
 * choice lived in this origin's `localStorage` under `jarvis.hud.layout` as
 * one of `cockpit`/`studio`/`ambient`. The first time the shell has no saved
 * document, that value is read once and saved here; a browser-served page (no
 * shell, no command) keeps reading the old key exactly as before, so nothing
 * regresses where the command does not exist.
 *
 * A SAVE THAT DID NOT HAPPEN IS REPORTED AS SUCH. The picker's status line is
 * painted from the answer, never from the click: `saved: false` is shown as
 * not saved. That is the difference between a cosmetic setting and a lying one.
 *
 * NO NEW DEPENDENCY. Plain ES module, same as the rest of the pages.
 *
 * @module hud-layout-store
 */

import {
  DEFAULT_PRESET_ID,
  LAYOUT_VERSION,
  PRESETS,
  describeLayout,
  migrateLegacyLayout,
  normalizeLayout,
  presetInfo,
  presetLayout,
  userLayouts,
} from "./hud-layout.js";

/** The old localStorage key (src/hud-window.js HUD_LAYOUT_KEY keeps it too). */
export const LEGACY_KEY = "jarvis.hud.layout";

/**
 * PWA slice 2 (2026-10-23): the per-DEVICE layout of a browser-served HUD.
 *
 * A plain browser has no Tauri command and therefore no desktop settings
 * store; each browser keeps its OWN layout document under this key, which is
 * a different store from the host PC's `jarvis-desktop.json`. The desktop
 * shell never reaches the branch that reads or writes it, so this can never
 * overwrite the PC's layout - and a browser can never read the PC's.
 */
export const WEB_KEY = "jarvis.web.hud_layout.v1";

/** True in a browser page served by the backend with hud-web-bridge.js. */
function browserWebMode() {
  return Boolean(globalThis.__JARVIS_WEB_MODE);
}

/** This browser's saved layout document, or null. Never touches the host. */
function readWebDocument(storage) {
  try {
    const raw = storage ? storage.getItem(WEB_KEY) : null;
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}

/**
 * The first-paint preview mirror (H3, 2026-10-22). The layout document in the
 * shell store is the ONLY truth; this localStorage key exists so the next HUD
 * window can paint the right shell/density before the async store read lands.
 * It is written after every successful save and read only for the first frame
 * (`hud_bootstrap.js` writes it; `jarvis_hud.html` reads it). Never authority.
 */
export const PREVIEW_KEY = "jarvis.hud.preview";

const PREVIEW_SHELLS = ["three-column", "split-stage", "center-core",
  "two-column-left", "two-column-right", "single-stage-bento"];
const PREVIEW_DENSITIES = ["comfortable", "compact", "spacious"];
const PREVIEW_TABS = ["talk", "galaxy", "today", "reminders", "memory", "telemetry"];

/** The preview facts for one layout document, or null. */
export function previewOf(layout) {
  if (!layout || typeof layout !== "object") return null;
  return {
    shell_template: PREVIEW_SHELLS.includes(layout.shell_template)
      ? layout.shell_template : "three-column",
    density: PREVIEW_DENSITIES.includes(layout.density)
      ? layout.density : "comfortable",
    default_stage_tab: PREVIEW_TABS.includes(layout.default_stage_tab)
      ? layout.default_stage_tab : "talk",
  };
}

/** Remember the first-paint facts of a saved document (best effort). */
export function writePreview(layout, storage = globalThis.localStorage) {
  const preview = previewOf(layout);
  if (!preview) return false;
  try {
    if (storage) storage.setItem(PREVIEW_KEY, JSON.stringify(preview));
    return true;
  } catch {
    return false;
  }
}

/** The shell's invoke, or null in a plain browser (the page served alone). */
function shellInvoke() {
  const tauri = globalThis.__TAURI__;
  return tauri && tauri.core && typeof tauri.core.invoke === "function"
    ? tauri.core.invoke.bind(tauri.core)
    : null;
}

/**
 * Read the saved layout for a page or a picker.
 *
 * Returns `{layout, saved, source, migrated}`:
 *  - inside the shell: the command's answer, normalized here as well (the
 *    Rust side validates too; a bad document can never reach the renderer);
 *    no saved document means the old three-way value is migrated and saved;
 *  - in a plain browser: the old value, which is all that page ever had.
 */
export async function loadLayout(storage = globalThis.localStorage) {
  const invoke = shellInvoke();
  const legacy = () => {
    try {
      return storage ? storage.getItem(LEGACY_KEY) : null;
    } catch {
      return null;
    }
  };
  if (!invoke) {
    // PWA slice 2: a browser keeps its OWN layout (the host PC's store is
    // unreachable from here by design - there is no Tauri command). A saved
    // document wins; the retired three-way value is only a first-run seed.
    if (browserWebMode()) {
      const saved = readWebDocument(storage);
      if (saved) {
        return { layout: normalizeLayout(saved), saved: true,
                 source: "browser", migrated: false };
      }
      return { layout: migrateLegacyLayout(legacy()), saved: false,
               source: "browser-first-run", migrated: false };
    }
    return {
      layout: migrateLegacyLayout(legacy()),
      saved: false,
      source: "browser",
      migrated: false,
    };
  }
  let answer = null;
  try {
    answer = await invoke("get_hud_layout");
  } catch {
    answer = null;
  }
  const stored = answer && answer.layout;
  if (stored) {
    return {
      layout: normalizeLayout(stored),
      saved: true,
      source: String(answer.source || "saved"),
      migrated: false,
    };
  }
  const layout = migrateLegacyLayout(legacy());
  const sealed = await saveLayout(layout, storage);
  return { layout, saved: sealed.saved, source: "migrated", migrated: true };
}

/**
 * Save one layout document. Returns `{layout, saved, source}`; `saved: false`
 * carries the Rust refusal sentence when there is one, so a caller can show it
 * rather than pretend.
 */
export async function saveLayout(layout, storage = globalThis.localStorage) {
  const clean = normalizeLayout(layout);
  const invoke = shellInvoke();
  if (!invoke) {
    // PWA slice 2: this browser's own layout, in this browser's storage. The
    // document is normalized by the same function the desktop store uses, so
    // the protected cards and the closed-world shape are identical here.
    if (browserWebMode()) {
      try {
        if (storage) storage.setItem(WEB_KEY, JSON.stringify(clean));
        return { layout: clean, saved: true, source: "browser" };
      } catch (e) {
        return { layout: clean, saved: false, source: "browser",
          error: "This browser refused to store the layout." };
      }
    }
    return { layout: clean, saved: false, source: "browser",
      error: "Saved on this PC only when the desktop app is running." };
  }
  try {
    const answer = await invoke("set_hud_layout", { layout: clean });
    if (answer && answer.layout) {
      const stored = normalizeLayout(answer.layout);
      writePreview(stored, storage);
      return { layout: stored, saved: true,
        source: String(answer.source || "saved") };
    }
    return { layout: clean, saved: false, source: "saved",
      error: "The layout was not saved." };
  } catch (e) {
    return { layout: clean, saved: false, source: "saved",
      error: String(e && e.message ? e.message : e) };
  }
}

/**
 * Choose one built-in HUD layout. The document in the settings store is the
 * ONLY saved truth since F1 of the 2026-10-22 coherence slice; the retired
 * three-way localStorage key is not written any more (the HUD page no longer
 * reads it either). A page that is already open follows through the shell's
 * layout event, not through this function.
 *
 * H3-PM-1 (post-merge audit, 2026-10-22): a preset choice replaces the ACTIVE
 * arrangement, never the owner's library. The current document is passed in so
 * "My layouts" survives exactly as it does through Reset (hud-window-settings)
 * and the Presets menu of the time; without it this save used to write `user_presets: []`
 * and silently delete up to 20 saved layouts. `currentDoc` is optional for the
 * old two-argument test calls, but every product caller passes it.
 */
export async function choosePreset(presetId, currentDoc = null) {
  const base = presetLayout(presetId);
  // Normalized first, so the saved layout being left keeps its latest
  // arrangement in the library (see `normalizeLayout`).
  const current = currentDoc && typeof currentDoc === "object" && currentDoc.version === LAYOUT_VERSION
    ? normalizeLayout(currentDoc) : currentDoc;
  const library = current && typeof current === "object" ? userLayouts(current) : [];
  return saveLayout(normalizeLayout({ ...base, user_presets: library }));
}

/** One line for the picker's status: what is chosen and whether it was kept. */
export function layoutStatus(answer) {
  if (!answer || !answer.layout) return "No HUD layout is saved yet.";
  const line = describeLayout(answer.layout);
  if (answer.saved) return line;
  const why = answer.error || "It could not be saved on this PC.";
  return `${line} (Not saved: ${why})`;
}

/** The preset rows the Settings picker draws, with the saved one selected. */
export function presetRows(answer) {
  const chosen = answer && answer.layout ? answer.layout.base_preset : null;
  return PRESETS.map((preset) => ({
    ...presetInfo(preset.id),
    chosen: preset.id === chosen,
  }));
}

/** A fresh default preset document (cockpit), for a picker's first paint. */
export function defaultLayout() {
  return presetLayout(DEFAULT_PRESET_ID);
}
