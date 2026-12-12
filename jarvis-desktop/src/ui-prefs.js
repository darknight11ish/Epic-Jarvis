/**
 * The chat helpers' switches on this computer (2026-12-12, the owner's
 * "everything throughout atlas adjustable in settings and through the chat or
 * atlas live").
 *
 * Each helper is drawn by the app, so its switch lives here, in this
 * computer's own storage: no route, no approval card, nothing sent anywhere.
 * Settings -> "Chat helpers" draws one row per entry (ui-prefs-settings.js),
 * and a sentence like "turn off the plan preview" comes back from the PC as
 * `ui_pref` in the answer's route, which `fromRoute` reads and the window that
 * asked applies with `savePref`.
 *
 * The keys, titles and words are `backend/jarvis_ui_prefs.py`'s `PREFS`; the
 * phone's copy is `data/UiPrefs.kt`. `backend/test_ui_prefs.py` fails when a
 * key is missing from any of the three. The main window reads the same storage
 * key directly (`uiPref` in jarvis_hud.html), since it may be served by the PC
 * where this file is not.
 *
 * @module ui-prefs
 */

export const STORAGE_KEY = "jarvis.ui.prefs";

/** key -> { title, detail, on (the default) }, in the order Settings lists them. */
export const PREFS = {
  answer_buttons: {
    title: "Buttons inside answers",
    detail: "When an answer asks you to pick, shows the choices as buttons under it.",
    on: true,
  },
  plan_preview: {
    title: "Plan preview",
    detail: "When you ask for several things in one message, shows the steps first so you can change, reorder or remove them before Atlas starts.",
    on: true,
  },
};

function readAll(storage) {
  try {
    const raw = JSON.parse(storage.getItem(STORAGE_KEY) || "{}");
    return raw && typeof raw === "object" && !Array.isArray(raw) ? raw : {};
  } catch {
    return {};
  }
}

/** Is this helper on here? An unknown key is off; a missing value is the default. */
export function readPref(key, storage = globalThis.localStorage) {
  const row = PREFS[key];
  if (!row) return false;
  const v = storage ? readAll(storage)[key] : undefined;
  return typeof v === "boolean" ? v : row.on;
}

/** Saves one switch and answers with what was really saved. */
export function savePref(key, on, storage = globalThis.localStorage) {
  if (!PREFS[key]) return false;
  const all = storage ? readAll(storage) : {};
  all[key] = Boolean(on);
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify(all));
  } catch {
    /* no storage: the default stands next time */
  }
  return Boolean(on);
}

/** `{ key, on }` from an answer's route, or null for anything else. */
export function fromRoute(route) {
  const p = route && route.ui_pref;
  if (!p || typeof p !== "object") return null;
  if (!PREFS[p.key] || typeof p.on !== "boolean") return null;
  return { key: p.key, on: p.on };
}
