/**
 * A mode's own look (jarvis_modes.py, 2026-12-23): "start school mode" asks for
 * calm movement, "start evening mode" for calm and dark. The PC cannot set this
 * computer's Motion or theme, so it names them in X-Jarvis-Route's `mode_look`
 * ({"apply": {motion?, theme?}} or {"undo": true}) and this app applies them.
 *
 * Two promises:
 *  - the owner's accessibility choices win: still movement and the high contrast
 *    theme, once chosen, are never replaced;
 *  - undoing puts back only what the mode set and is still set: a change the
 *    owner made while the mode was on stays.
 */

import { readMotion, saveMotionStyle, MOTION_STYLES } from "./motion.js";
import { THEME_IDS } from "./app-settings-route.js";

export const MODE_LOOK_KEY = "atlas.mode.look";

/** The instruction, or null. Only the fixed values are acted on. */
export function parseModeLook(route) {
  const raw = route && typeof route === "object" ? route.mode_look : null;
  if (!raw || typeof raw !== "object") return null;
  if (raw.undo === true) return { undo: true };
  const want = raw.apply;
  if (!want || typeof want !== "object") return null;
  const look = {};
  if (MOTION_STYLES.includes(want.motion) && want.motion !== "custom") look.motion = want.motion;
  if (Object.prototype.hasOwnProperty.call(THEME_IDS, want.theme)) look.theme = THEME_IDS[want.theme];
  return { apply: look };
}

function load(storage) {
  try {
    const got = JSON.parse(storage.getItem(MODE_LOOK_KEY) || "null");
    return got && typeof got === "object" ? got : null;
  } catch {
    return null;
  }
}

async function restore(saved, deps) {
  const { storage, invoke } = deps;
  const save = deps.saveMotionStyle || saveMotionStyle;
  const read = deps.readMotion || readMotion;
  if (saved.motion && read(storage).style === saved.motion.set) {
    save(saved.motion.before, storage);
  }
  if (saved.theme) {
    const now = (await invoke("get_theme_prefs")) || {};
    if (now.theme === saved.theme.set && !now.follow_system) {
      await invoke("set_theme", { theme: saved.theme.before });
      if (saved.theme.follow) await invoke("set_theme_follow_system", { follow: true });
    }
  }
}

/**
 * Applies one instruction. `deps`: `invoke` (rejects on failure), `storage`,
 * and optionally readMotion / saveMotionStyle for tests. Resolves to "" or to
 * the line to announce when it did not work.
 */
export async function applyModeLook(change, deps) {
  if (!change) return "";
  const storage = deps.storage || globalThis.localStorage;
  const d = { ...deps, storage };
  try {
    const old = load(storage);
    if (old) await restore(old, d);
    storage.removeItem(MODE_LOOK_KEY);
    if (change.undo) return "";
    const want = change.apply;
    const kept = {};
    if (want.motion) {
      const now = (deps.readMotion || readMotion)(storage).style;
      if (now !== "still" && now !== want.motion) {
        (deps.saveMotionStyle || saveMotionStyle)(want.motion, storage);
        kept.motion = { before: now, set: want.motion };
      }
    }
    if (want.theme) {
      const prefs = (await deps.invoke("get_theme_prefs")) || {};
      if (prefs.theme !== "high-contrast" && (prefs.theme !== want.theme || prefs.follow_system)) {
        if (prefs.follow_system) await deps.invoke("set_theme_follow_system", { follow: false });
        await deps.invoke("set_theme", { theme: want.theme });
        kept.theme = { before: prefs.theme, set: want.theme, follow: Boolean(prefs.follow_system) };
      }
    }
    if (kept.motion || kept.theme) storage.setItem(MODE_LOOK_KEY, JSON.stringify(kept));
    return "";
  } catch (error) {
    const why = error && error.message ? error.message : String(error || "");
    return `This computer could not change the mode's look${why ? `: ${why}` : ""}.`;
  }
}
