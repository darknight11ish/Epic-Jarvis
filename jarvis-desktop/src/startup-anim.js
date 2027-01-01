/**
 * The start-up animation (2026-12-31, the owner: "Let me switch between
 * them"): which one plays, how fast and in what colour, kept by this computer,
 * and its drawings. The default is the Atlas icon drawing itself in as a ribbon. The
 * phone's copy is StartupAnimation.kt, with the same names, words and shapes.
 * splash.js plays it in its own small window, so nothing else waits for it.
 */
export const STARTUP_KEY = "jarvis.startupAnimation";
export const SPEED_KEY = "jarvis.startupSpeed";
export const COLOUR_KEY = "jarvis.startupColour";
export const LAST_COLOUR_KEY = "jarvis.startupColourLast";
export const STARTUP_STYLES = Object.freeze(["ribbon", "sky", "map", "pleiades", "off"]);
export const STARTUP_DEFAULT = "ribbon";
export const STARTUP_LABELS = Object.freeze({
  ribbon: "Atlas icon",
  sky: "Holding the sky",
  map: "The map book",
  pleiades: "His daughters",
  off: "Off",
});

/** At 1x the whole thing, fade included, takes this long. */
export const STARTUP_BASE_MS = 900;
export const SPEED_MIN = 0.25;
export const SPEED_MAX = 2;
/** Where the picture is finished and the fade begins: it holds here until Atlas is ready. */
export const HOLD_AT = 0.88;
/** The longest it waits for Atlas to be ready (the PC program off or slow). */
export const GIVE_UP_MS = 6000;
/** The share of the whole after `dt` more ms: it stops at HOLD_AT while not `ready`. */
export function advance(share, dt, ms, ready) {
  const next = Math.min(1, share + dt / ms);
  return ready || share > HOLD_AT ? next : Math.min(next, HOLD_AT);
}
/** The speed each picture plays at until the owner picks one. */
export const themeSpeed = (style) => (style === "ribbon" ? 0.3 : 0.5);
/** What "slower" and "faster" step through, and the chat's ids for them. */
export const SPEED_STEPS = Object.freeze([0.25, 0.3, 0.5, 0.75, 1, 1.25, 1.5, 1.75, 2]);
export const speedId = (speed) => `x${String(Math.round(speed * 100)).padStart(3, "0")}`;

export const COLOURS = Object.freeze(["theme", "change"]);
export const COLOUR_LABELS = Object.freeze({ theme: "Theme colour", change: "New colour each time" });
/** "New colour each time": the theme's own colours, and the icon's turn for each. */
export const CYCLE = Object.freeze([
  Object.freeze({ token: "--accent", hue: 0 }),
  Object.freeze({ token: "--warn", hue: 150 }),
  Object.freeze({ token: "--ok", hue: -100 }),
  Object.freeze({ token: "--info", hue: 30 }),
  Object.freeze({ token: "--bad", hue: 95 }),
]);

function get(storage, key) {
  try {
    return storage ? storage.getItem(key) : null;
  } catch {
    return null;
  }
}

function put(storage, key, value) {
  try {
    if (!storage) return false;
    if (value === null) storage.removeItem(key);
    else storage.setItem(key, value);
    return true;
  } catch {
    return false;
  }
}

export function readStartup(storage = globalThis.localStorage) {
  const value = get(storage, STARTUP_KEY);
  return STARTUP_STYLES.includes(value) ? value : STARTUP_DEFAULT;
}

export function saveStartup(value, storage = globalThis.localStorage) {
  return STARTUP_STYLES.includes(value) && put(storage, STARTUP_KEY, value);
}

/** The speed in use: the owner's, or the picture's own. */
export function readSpeed(storage = globalThis.localStorage, style = readStartup(storage)) {
  const n = Number(get(storage, SPEED_KEY));
  return n >= SPEED_MIN && n <= SPEED_MAX ? n : themeSpeed(style);
}

/** A number, a chat id ("x050"), "faster", "slower" or "default". */
export function saveSpeed(value, storage = globalThis.localStorage) {
  if (value === "default") return put(storage, SPEED_KEY, null);
  let n = typeof value === "number" ? value : SPEED_STEPS.find((s) => speedId(s) === value);
  if (value === "faster" || value === "slower") {
    const now = readSpeed(storage);
    n = value === "faster"
      ? SPEED_STEPS.find((s) => s > now + 0.001) ?? SPEED_MAX
      : [...SPEED_STEPS].reverse().find((s) => s < now - 0.001) ?? SPEED_MIN;
  }
  if (!(n >= SPEED_MIN && n <= SPEED_MAX)) return false;
  return put(storage, SPEED_KEY, String(n));
}

export const durationMs = (speed) => Math.round(STARTUP_BASE_MS / speed);
export const speedText = (speed) =>
  `${speed.toFixed(2)}x, about ${(durationMs(speed) / 1000).toFixed(1)} s`;

export function readColour(storage = globalThis.localStorage) {
  return get(storage, COLOUR_KEY) === "change" ? "change" : "theme";
}

export function saveColour(value, storage = globalThis.localStorage) {
  return COLOURS.includes(value) && put(storage, COLOUR_KEY, value);
}

/** This start's colour: never the same as the last one. Remembers it. */
export function nextColour(storage = globalThis.localStorage) {
  const last = Number(get(storage, LAST_COLOUR_KEY) ?? -1);
  const next = (Number.isInteger(last) ? last + 1 : 0) % CYCLE.length;
  put(storage, LAST_COLOUR_KEY, String(next));
  return CYCLE[next];
}

/* --- the Atlas icon ribbon (the approved sketch's timing, shares of the whole) */

/** A CSS cubic-bezier as a function of time, 0..1. */
export function bezier(x1, y1, x2, y2) {
  const at = (a, b, u) => 3 * a * u * (1 - u) ** 2 + 3 * b * u * u * (1 - u) + u ** 3;
  return (t) => {
    if (t <= 0) return 0;
    if (t >= 1) return 1;
    let lo = 0;
    let hi = 1;
    for (let i = 0; i < 24; i += 1) {
      const mid = (lo + hi) / 2;
      if (at(x1, x2, mid) < t) lo = mid;
      else hi = mid;
    }
    return at(y1, y2, lo);
  };
}

const share = (t, delay, length) => Math.min(1, Math.max(0, (t - delay) / length));
const WIPE = bezier(0.45, 0, 0.25, 1);
const SETTLE = bezier(0.2, 0.7, 0.2, 1);
const IN_OUT = bezier(0.42, 0, 0.58, 1);
const IN = bezier(0.42, 0, 1, 1);

/** The pieces, bottom one first: when each wipes in, and which way (CSS degrees). */
export const RIBBON_LAYERS = Object.freeze([
  Object.freeze({ name: "right", delay: 0.2, angle: 160 }),
  Object.freeze({ name: "left", delay: 0, angle: 20 }),
  Object.freeze({ name: "bar", delay: 0.42, angle: 90 }),
]);

/** Everything the ribbon looks like at `t`, a share (0..1) of the whole. */
export function ribbonAt(t) {
  return {
    wipes: RIBBON_LAYERS.map((l) => 1.12 * WIPE(share(t, l.delay, 0.4))),
    scale: 0.95 + 0.05 * SETTLE(share(t, 0, 0.85)),
    word: IN_OUT(share(t, 0.55, 0.25)),
    alpha: 1 - IN(share(t, 0.88, 0.12)),
  };
}

/** The drawings, in a 200 x 200 box (the sketch the owner approved). */
export const STARTUP_ART = Object.freeze({
  sky: '<g class="up"><circle class="ring" cx="100" cy="80" r="46"/><ellipse class="tilt" cx="100" cy="80" rx="46" ry="15" transform="rotate(-20 100 80)"/><circle class="st" cx="82" cy="62" r="3"/><circle class="st" cx="122" cy="74" r="2.5"/><circle class="st" cx="96" cy="100" r="3.5"/></g><path class="ln" pathLength="100" d="M40 118q20 30 60 24q40 6 60-24"/>',
  map: '<path class="ln" pathLength="100" d="M45 50l37 12 36-12 37 12v80l-37-12-36 12-37-12z"/><path class="ln" pathLength="100" d="M82 62v80M118 50v80"/><path class="ln route" pathLength="100" d="M58 110q25-30 45-12t38-14"/><circle class="st" cx="141" cy="84" r="7"/>',
  pleiades: '<circle class="st" cx="55" cy="80" r="3.5"/><circle class="st" cx="78" cy="62" r="3"/><circle class="st" cx="92" cy="92" r="4"/><circle class="st" cx="112" cy="70" r="3"/><circle class="st" cx="108" cy="112" r="3"/><circle class="st" cx="132" cy="98" r="3.5"/><path class="ln" pathLength="100" d="M55 80L78 62L92 92L112 70L132 98L108 112L92 92"/><circle class="st atlas" cx="152" cy="86" r="8"/>',
});
