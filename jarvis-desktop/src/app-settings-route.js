/**
 * "Turn off the floating face", "switch to the light theme", "turn on the
 * sound when I finish speaking" - asked in the Jarvis bar, typed or in Live.
 *
 * These settings are kept by THIS computer, not by the PC's Atlas, so the PC
 * changes nothing: it names the change in X-Jarvis-Route's `app_setting`
 * (backend/jarvis_settings_registry.py `APP_SETTINGS`, docs/JARVIS-API.md) and
 * the app that asked applies it - the same shape as `face_tuning` and
 * `menu_visibility`. The PC's own answer already says what changed and how to
 * undo it, so this file says nothing unless applying FAILS.
 *
 * Only a fixed list of keys and values is acted on. A key this app does not
 * keep (the phone's App lock, the phone's floating bubble) is ignored here: the
 * PC never sends one to the PC app, and a route that did would change nothing.
 */

/** The PC app's own keys, and what each may be set to. */
export const PC_KEYS = Object.freeze({
  floating_face: ["on", "off"],
  floating_click_through: ["on", "off"],
  progress_box: ["on", "off"],
  follow_system: ["on", "off"],
  heard_sound: ["on", "off"],
  open_bar_button: ["on", "off"],
  theme: ["reactor", "daylight", "contrast"],
});

/** The theme names the PC uses (the phone's ids) to this app's own ids. */
export const THEME_IDS = Object.freeze({
  reactor: "deep-space",
  daylight: "paper",
  contrast: "high-contrast",
});

/**
 * The change the route asks for, or null. Anything outside the fixed list -
 * a key the PC app does not keep, an odd value, a non-object - is null.
 */
export function parseAppSetting(route) {
  const raw = route && typeof route === "object" ? route.app_setting : null;
  if (!raw || typeof raw !== "object") return null;
  const key = typeof raw.key === "string" ? raw.key : "";
  const value = typeof raw.value === "string" ? raw.value : "";
  const allowed = Object.prototype.hasOwnProperty.call(PC_KEYS, key) ? PC_KEYS[key] : null;
  if (!allowed || !allowed.includes(value)) return null;
  return { key, value };
}

/** The line said when the change could not be made. */
export function failedLine(error) {
  const why = error && error.message ? error.message : String(error || "");
  return `That setting could not be changed on this computer${why ? `: ${why}` : ""}. `
    + "Nothing changed - you can change it in Settings.";
}

/**
 * Applies one parsed change. `deps`:
 *   invoke(command, args) - a Tauri call that REJECTS on failure;
 *   saveHeard(on), saveOpenBarShown(on) - return whether they saved.
 * Resolves to "" when it worked, or to the line to announce when it did not.
 */
export async function applyAppSetting(change, deps) {
  if (!change) return "";
  const on = change.value === "on";
  try {
    switch (change.key) {
      case "floating_face":
      case "floating_click_through": {
        // set_floating takes both halves; the one not asked about goes back as it was.
        const prefs = (await deps.invoke("get_floating")) || {};
        const next = {
          enabled: Boolean(prefs.enabled),
          clickThrough: Boolean(prefs.clickThrough),
        };
        if (change.key === "floating_face") next.enabled = on;
        else next.clickThrough = on;
        await deps.invoke("set_floating", next);
        return "";
      }
      case "progress_box":
        await deps.invoke("set_progress_box", { on });
        return "";
      case "follow_system":
        await deps.invoke("set_theme_follow_system", { follow: on });
        return "";
      case "theme": {
        // A theme you name stops following Windows' light or dark mode, the
        // same way picking one in Settings would have shown nothing otherwise.
        const prefs = (await deps.invoke("get_theme_prefs")) || {};
        if (prefs.follow_system) await deps.invoke("set_theme_follow_system", { follow: false });
        await deps.invoke("set_theme", { theme: THEME_IDS[change.value] });
        return "";
      }
      case "heard_sound":
        return deps.saveHeard(on) ? "" : failedLine(new Error("this computer would not save it"));
      case "open_bar_button":
        return deps.saveOpenBarShown(on) ? "" : failedLine(new Error("this computer would not save it"));
      default:
        return "";
    }
  } catch (error) {
    return failedLine(error);
  }
}
