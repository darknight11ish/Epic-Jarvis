/**
 * The glass look on this computer (2026-12-19, the owner: "I really like the
 * glass widgets on ios. Can we integrate the full glass widgets as an option
 * into atlas").
 *
 * WHAT IT IS. An optional style for the two things that float
 * over other windows: the Atlas bar and the widget window. How see-through they
 * are is Low, Medium (the default) or High. Their panels go
 * see-through with a soft blur and a light catch along the top edge. Settings,
 * the Brain and approval cards stay solid (the owner's choice, 2026-12-22:
 * "Floating things", a simple Off or On). A "full" or "lite" saved by an
 * older version reads as "on".
 *
 * High Contrast ignores it on purpose: that theme exists to be flat and
 * strong, and see-through panels would spend exactly the contrast it is for.
 *
 * ON BY DEFAULT since 2026-12-24 (the owner: "integrate them being default as
 * on (especially the visual)"). A computer where Off or On was ever picked
 * keeps that; storage that cannot be read shows solid panels.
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

/** The two choices. */
export const GLASS_MODES = Object.freeze(["off", "on"]);

export const GLASS_DEFAULT = "on";

/** What the Settings buttons say. */
export const GLASS_INFO = Object.freeze({
  off: Object.freeze({ label: "Off", line: "Solid panels." }),
  on: Object.freeze({
    label: "On",
    line: "The bar and the widget are see-through, with a soft blur and a light edge.",
  }),
});

/** How see-through a glass panel is (2026-12-23), the default in the middle. */
export const GLASS_LEVEL_KEY = "jarvis.glassLevel";
export const GLASS_LEVELS = Object.freeze(["low", "medium", "high"]);
export const GLASS_LEVEL_DEFAULT = "medium";
export const GLASS_LEVEL_LABELS = Object.freeze({ low: "Low", medium: "Medium", high: "High" });

/** Any value read from storage or the wire, as one of the three. */
export function normaliseGlassLevel(value) {
  return GLASS_LEVELS.includes(value) ? value : GLASS_LEVEL_DEFAULT;
}

/** This computer's strength. Unreadable storage is the default. */
export function readGlassLevel(storage = globalThis.localStorage) {
  try {
    return normaliseGlassLevel(storage ? storage.getItem(GLASS_LEVEL_KEY) : null);
  } catch {
    return GLASS_LEVEL_DEFAULT;
  }
}

/** The level after "low", "medium", "high", or one step "more" or "less". */
export function nextGlassLevel(value, now = GLASS_LEVEL_DEFAULT) {
  if (GLASS_LEVELS.includes(value)) return value;
  const at = GLASS_LEVELS.indexOf(normaliseGlassLevel(now));
  const step = value === "more" ? 1 : value === "less" ? -1 : 0;
  return GLASS_LEVELS[Math.min(GLASS_LEVELS.length - 1, Math.max(0, at + step))];
}

/** Saves a strength and paints it on this window; an unknown one is refused. */
export function saveGlassLevel(level, storage = globalThis.localStorage, root = globalThis.document?.documentElement) {
  if (!GLASS_LEVELS.includes(level)) return false;
  try {
    if (!storage) return false;
    storage.setItem(GLASS_LEVEL_KEY, level);
  } catch {
    return false;
  }
  paintGlassLevel(level, root);
  return true;
}

/** Sets `data-glass-level` on <html>; medium is the stylesheet's default. */
export function paintGlassLevel(level, root = globalThis.document?.documentElement) {
  const l = normaliseGlassLevel(level);
  if (!root) return l;
  if (l === GLASS_LEVEL_DEFAULT) {
    if (root.hasAttribute && root.hasAttribute("data-glass-level")) root.removeAttribute("data-glass-level");
  } else if (!root.getAttribute || root.getAttribute("data-glass-level") !== l) {
    root.setAttribute("data-glass-level", l);
  }
  return l;
}

/** Said under the buttons while High Contrast is the theme. */
export const HIGH_CONTRAST_NOTE =
  "High Contrast keeps solid panels, so the glass look waits until you pick another theme.";

/** Any value read from storage or the wire, as one of the two. */
export function normaliseGlass(value) {
  if (value === "full" || value === "lite") return "on";
  return GLASS_MODES.includes(value) ? value : GLASS_DEFAULT;
}

/** This computer's choice. Unreadable storage is solid panels. */
export function readGlass(storage = globalThis.localStorage) {
  try {
    return storage ? normaliseGlass(storage.getItem(GLASS_KEY)) : "off";
  } catch {
    return "off";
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
  if (m === "off") {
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
  const repaint = () => {
    paintGlass(readGlass(storage), root);
    paintGlassLevel(readGlassLevel(storage), root);
  };
  const onStorage = (event) => {
    if (!event || event.key === null || event.key === GLASS_KEY || event.key === GLASS_LEVEL_KEY) repaint();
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
 * two agree). Each figure is how much of a panel's own colour is kept.
 *
 * `board` is the widget's card, which sits on the widget window's own ground.
 * `bar` is the bar, which sits straight on the Windows desktop: text there has
 * to stay readable over a white screen, so it can only go a little see-through,
 * and less so on Daylight (a light panel over a dark desktop turns grey).
 */
export const GLASS_NUMBERS = Object.freeze({
  board: Object.freeze({ low: 0.85, medium: 0.72, high: 0.6 }),
  bar: Object.freeze({ low: 0.94, medium: 0.88, high: 0.82 }),
  barDaylight: Object.freeze({ low: 0.96, medium: 0.93, high: 0.89 }),
  blurPx: 16,
});
