/**
 * The start-up animation (2026-12-31, the owner: "Let me switch between
 * them"): which one plays, kept by this computer, and its drawings. The
 * phone's copy is StartupAnimation.kt, with the same names, words and shapes.
 * splash.js plays it in its own small window, so nothing else waits for it.
 */
export const STARTUP_KEY = "jarvis.startupAnimation";
export const STARTUP_STYLES = Object.freeze(["sky", "map", "pleiades", "off"]);
export const STARTUP_DEFAULT = "sky";
export const STARTUP_LABELS = Object.freeze({
  sky: "Holding the sky",
  map: "The map book",
  pleiades: "His daughters",
  off: "Off",
});
/** The whole thing, fade included. Under one second, whatever Animation speed says. */
export const STARTUP_MS = 900;

export function readStartup(storage = globalThis.localStorage) {
  try {
    const value = storage ? storage.getItem(STARTUP_KEY) : null;
    return STARTUP_STYLES.includes(value) ? value : STARTUP_DEFAULT;
  } catch {
    return STARTUP_DEFAULT;
  }
}

export function saveStartup(value, storage = globalThis.localStorage) {
  if (!STARTUP_STYLES.includes(value) || !storage) return false;
  try {
    storage.setItem(STARTUP_KEY, value);
    return true;
  } catch {
    return false;
  }
}

/** The drawings, in a 200 x 200 box (the sketch the owner approved). */
export const STARTUP_ART = Object.freeze({
  sky: '<g class="up"><circle class="ring" cx="100" cy="80" r="46"/><ellipse class="tilt" cx="100" cy="80" rx="46" ry="15" transform="rotate(-20 100 80)"/><circle class="st" cx="82" cy="62" r="3"/><circle class="st" cx="122" cy="74" r="2.5"/><circle class="st" cx="96" cy="100" r="3.5"/></g><path class="ln" pathLength="100" d="M40 118q20 30 60 24q40 6 60-24"/>',
  map: '<path class="ln" pathLength="100" d="M45 50l37 12 36-12 37 12v80l-37-12-36 12-37-12z"/><path class="ln" pathLength="100" d="M82 62v80M118 50v80"/><path class="ln route" pathLength="100" d="M58 110q25-30 45-12t38-14"/><circle class="st" cx="141" cy="84" r="7"/>',
  pleiades: '<circle class="st" cx="55" cy="80" r="3.5"/><circle class="st" cx="78" cy="62" r="3"/><circle class="st" cx="92" cy="92" r="4"/><circle class="st" cx="112" cy="70" r="3"/><circle class="st" cx="108" cy="112" r="3"/><circle class="st" cx="132" cy="98" r="3.5"/><path class="ln" pathLength="100" d="M55 80L78 62L92 92L112 70L132 98L108 112L92 92"/><circle class="st atlas" cx="152" cy="86" r="8"/>',
});
