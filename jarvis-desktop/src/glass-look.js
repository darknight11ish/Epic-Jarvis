/**
 * The glass look on this computer (2026-12-19, the owner: "I really like the
 * glass widgets on ios. Can we integrate the full glass widgets as an option
 * into atlas").
 *
 * WHAT IT IS. An optional style, OFF by default, for the two things that float
 * over other windows: the Atlas bar and the widget window. Their panels go
 * see-through with a soft blur and a light catch along the top edge. Settings,
 * the Brain and approval cards stay solid (the owner's choice, 2026-12-22:
 * "Floating things", a simple Off or On). A "full" or "lite" saved by an
 * older version reads as "on".
 *
 * High Contrast ignores it on purpose: that theme exists to be flat and
 * strong, and see-through panels would spend exactly the contrast it is for.
 *
 * WHERE IT IS KEPT. This computer's own choice, in localStorage under
 * `jarvis.glass`, like the "I heard you" sound - not on the PC's Atlas, and not
 * shared with the phone (the phone keeps its own). Both pages set
 * `data-glass` on <html> before first paint (the same inline bootstrap the
 * theme uses), and `followGlass` repaints an open window when another window
 * changes it, so the bar and the widget agree with Settings.
 *
 * BY CHAT. "Turn on the glass look", "turn off the glass look" - the PC
 * names it in X-Jarvis-Route's `app_setting` (key `glass`,
 * backend/jarvis_settings_registry.py APP_SETTINGS) and app-settings-route.js
 * calls `saveGlass` here, the same function the Settings buttons call.
 *
 * Pure apart from the storage and the root element it is handed, so node runs
 * it (tests/glass-look.mjs).
 */

/** The localStorage key every window reads. */
export const GLASS_KEY = "jarvis.glass";

/** The two choices, the default first. */
export const GLASS_MODES = Object.freeze(["off", "on"]);

export const GLASS_DEFAULT = "off";

/** What the Settings buttons say. */
export const GLASS_INFO = Object.freeze({
  off: Object.freeze({ label: "Off", line: "Solid panels, as Atlas has always looked." }),
  on: Object.freeze({
    label: "On",
    line: "The bar and the widget are see-through, with a soft blur and a light edge.",
  }),
});

/** Said under the buttons while High Contrast is the theme. */
export const HIGH_CONTRAST_NOTE =
  "High Contrast keeps solid panels, so the glass look waits until you pick another theme.";

/** Any value read from storage or the wire, as one of the two. */
export function normaliseGlass(value) {
  if (value === "full" || value === "lite") return "on";
  return GLASS_MODES.includes(value) ? value : GLASS_DEFAULT;
}

/** This computer's choice. Unreadable storage is the default. */
export function readGlass(storage = globalThis.localStorage) {
  try {
    return normaliseGlass(storage ? storage.getItem(GLASS_KEY) : null);
  } catch {
    return GLASS_DEFAULT;
  }
}

/**
 * Saves a choice and paints it on this window. Returns whether it was saved,
 * so a caller can say so when storage refused (private mode, a full disk).
 * An unknown value is refused, never stored.
 */
export function saveGlass(mode, storage = globalThis.localStorage, root = globalThis.document?.documentElement) {
  if (!GLASS_MODES.includes(mode)) return false;
  try {
    if (!storage) return false;
    storage.setItem(GLASS_KEY, mode);
  } catch {
    return false;
  }
  paintGlass(mode, root);
  return true;
}

/**
 * Sets or clears `data-glass` on <html>. "off" removes the attribute, so a
 * window with glass off is byte-for-byte the page it always was. Returns the
 * mode painted.
 */
export function paintGlass(mode, root = globalThis.document?.documentElement) {
  const m = normaliseGlass(mode);
  if (!root) return m;
  if (m === GLASS_DEFAULT) {
    if (root.hasAttribute && root.hasAttribute("data-glass")) root.removeAttribute("data-glass");
  } else if (!root.getAttribute || root.getAttribute("data-glass") !== m) {
    root.setAttribute("data-glass", m);
  }
  return m;
}

/**
 * Keeps an open window in step with the others. Another window's save fires a
 * `storage` event here; a window that missed it (asleep, or a shell where the
 * event does not cross windows) catches up when it is focused again. Returns a
 * function that stops following.
 */
export function followGlass(win = globalThis.window, storage = globalThis.localStorage,
  root = globalThis.document?.documentElement) {
  if (!win || typeof win.addEventListener !== "function") return () => {};
  const repaint = () => paintGlass(readGlass(storage), root);
  const onStorage = (event) => {
    if (!event || event.key === null || event.key === GLASS_KEY) repaint();
  };
  win.addEventListener("storage", onStorage);
  win.addEventListener("focus", repaint);
  repaint();
  return () => {
    win.removeEventListener("storage", onStorage);
    win.removeEventListener("focus", repaint);
  };
}

/**
 * The see-through numbers glass.css uses, kept here too so the contrast test
 * reads the same figures the stylesheet does (tests/glass-look.mjs checks the
 * two agree). `panelMix` is how much of a panel's own colour is kept.
 */
export const GLASS_NUMBERS = Object.freeze({
  panelMix: 0.72,
  blurPx: 16,
});
