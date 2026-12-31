/**
 * The one Motion setting on this computer (2026-12-21, the owner: "one Motion
 * setting", "styles all of the above"). Still, Calm, Standard, Lively, Liquid,
 * Sci-fi, or a custom mix where each area moves or stays put.
 *
 * IT CAN ONLY REDUCE what Windows allows: with Windows "Animation effects"
 * off, everything is Still whatever is picked here (`effectiveStyle`).
 *
 * Stop buttons and "Atlas is at work" signs stay visible in every style: only
 * their movement stops.
 *
 * WHERE IT IS KEPT. This computer's own choice, localStorage `jarvis.motion`,
 * like the glass look. By chat the PC names it in X-Jarvis-Route's
 * `app_setting` (keys `motion`, `motion_faces`, ...) and app-settings-route.js
 * calls `saveMotionStyle` / `saveMotionArea` here. motion.css reads
 * `data-motion` and `data-motion-off` on <html>. faces.html reads the same
 * storage with its own few lines, being a plain page.
 *
 * ANIMATION SPEED, FRAME RATE, COLOURS (2026-12-30, the owner: "Half speed
 * looks like a good default, but make it so the user can adjust the speed
 * easily"). Stored beside the style. Speed is applied to every CSS animation
 * and transition as it starts (its playbackRate), so no stylesheet has to
 * carry a second number. Windows' and Atlas's own "less motion" still win.
 * The frame rate is the screen's own unless "60 a second" is picked or
 * Windows' battery (energy) saver is on; then CSS animations are stepped at
 * 60. Faces are not touched here: they have their own settings.
 *
 * Pure apart from what it is handed, so node runs it (tests/motion.mjs).
 */

export const MOTION_KEY = "jarvis.motion";

export const MOTION_STYLES = Object.freeze(
  ["still", "calm", "standard", "lively", "liquid", "scifi", "custom"]);

export const MOTION_DEFAULT = "standard";

/** Animation speed: how fast everything that moves plays. Half to start. */
export const ANIMATION_SPEEDS = Object.freeze(["half", "three_quarters", "full"]);
export const SPEED_DEFAULT = "half";
export const SPEED_FACTOR = Object.freeze({ half: 0.5, three_quarters: 0.75, full: 1 });
export const SPEED_INFO = Object.freeze({
  half: Object.freeze({ label: "Half speed" }),
  three_quarters: Object.freeze({ label: "Three quarters" }),
  full: Object.freeze({ label: "Full speed" }),
});

/** Animation frame rate: the screen's own, or held to 60 a second. */
export const ANIMATION_RATES = Object.freeze(["screen", "60"]);
export const ANIMATION_RATE_DEFAULT = "screen";
export const ANIMATION_RATE_INFO = Object.freeze({
  screen: Object.freeze({ label: "Screen's full rate" }),
  "60": Object.freeze({ label: "60 a second" }),
});

/** "Atlas blue", used for animation highlights when theme colours are off. */
export const ATLAS_BLUE_RGB = "56 240 255";

/** The parts that can be switched one by one, in Custom. */
export const MOTION_AREAS = Object.freeze(["faces", "switches", "pages", "cards",
  // The six status pictures (status-art.js, the owner, 2026-12-27).
  "hourglass", "checkmark", "plane", "fill", "padlock", "moon"]);

export const MOTION_INFO = Object.freeze({
  still: Object.freeze({ label: "Still", line: "Nothing moves. Stop and working signs stay on screen." }),
  calm: Object.freeze({ label: "Calm", line: "Short, soft changes. Plain switches and slower faces." }),
  standard: Object.freeze({ label: "Standard", line: "Atlas as it has always moved." }),
  lively: Object.freeze({ label: "Lively", line: "Springier, with a little bounce." }),
  liquid: Object.freeze({ label: "Liquid", line: "Soft flowing curves, and liquid-drop switches." }),
  scifi: Object.freeze({ label: "Sci-fi", line: "Quick and sharp, and switches charge up with sparks." }),
  custom: Object.freeze({ label: "Custom", line: "Standard, with the parts you turn off held still." }),
});

export const AREA_LABELS = Object.freeze({
  faces: "Faces", switches: "Switches", pages: "Pages and tabs", cards: "Cards",
  hourglass: "Waiting hourglass", checkmark: "Done checkmark", plane: "Sending plane",
  fill: "Download fill", padlock: "Approval padlock", moon: "Quiet-hours moon",
});

/** Said under the buttons while Windows has animation turned off. */
export const SYSTEM_NOTE =
  "Windows \"Animation effects\" is off, so everything is Still, whatever is picked here.";

export function normaliseMotion(value) {
  const style = MOTION_STYLES.includes(value?.style) ? value.style : MOTION_DEFAULT;
  const off = Array.isArray(value?.off) ? MOTION_AREAS.filter((a) => value.off.includes(a)) : [];
  const speed = ANIMATION_SPEEDS.includes(value?.speed) ? value.speed : SPEED_DEFAULT;
  const rate = ANIMATION_RATES.includes(value?.rate) ? value.rate : ANIMATION_RATE_DEFAULT;
  const themeColours = value?.themeColours !== false;
  return { style, off, speed, rate, themeColours };
}

export function readMotion(storage = globalThis.localStorage) {
  try {
    const raw = storage ? storage.getItem(MOTION_KEY) : null;
    return normaliseMotion(raw ? JSON.parse(raw) : null);
  } catch {
    return normaliseMotion(null);
  }
}

function write(motion, storage, root) {
  try {
    if (!storage) return false;
    storage.setItem(MOTION_KEY, JSON.stringify(motion));
  } catch {
    return false;
  }
  paintMotion(motion, root);
  return true;
}

/** Saves a style. The custom mix keeps its areas for next time. */
export function saveMotionStyle(style, storage = globalThis.localStorage,
  root = globalThis.document?.documentElement) {
  if (!MOTION_STYLES.includes(style)) return false;
  return write({ ...readMotion(storage), style }, storage, root);
}

/**
 * Turns one area on or off. That only means something in Custom, so it picks
 * Custom, starting from nothing turned off unless Custom was already on.
 */
export function saveMotionArea(area, on, storage = globalThis.localStorage,
  root = globalThis.document?.documentElement) {
  if (!MOTION_AREAS.includes(area)) return false;
  const now = readMotion(storage);
  const off = new Set(now.style === "custom" ? now.off : []);
  if (on) off.delete(area);
  else off.add(area);
  return write({ ...now, style: "custom", off: MOTION_AREAS.filter((a) => off.has(a)) },
    storage, root);
}

/** Saves a speed. "faster" and "slower" move one step and stop at the ends. */
export function saveAnimationSpeed(speed, storage = globalThis.localStorage,
  root = globalThis.document?.documentElement) {
  const now = readMotion(storage);
  let next = speed;
  if (speed === "faster" || speed === "slower") {
    const at = ANIMATION_SPEEDS.indexOf(now.speed) + (speed === "faster" ? 1 : -1);
    next = ANIMATION_SPEEDS[Math.max(0, Math.min(ANIMATION_SPEEDS.length - 1, at))];
  }
  if (!ANIMATION_SPEEDS.includes(next)) return false;
  return write({ ...now, speed: next }, storage, root);
}

export function saveFrameRate(rate, storage = globalThis.localStorage,
  root = globalThis.document?.documentElement) {
  if (!ANIMATION_RATES.includes(rate)) return false;
  return write({ ...readMotion(storage), rate }, storage, root);
}

export function saveThemeColours(on, storage = globalThis.localStorage,
  root = globalThis.document?.documentElement) {
  return write({ ...readMotion(storage), themeColours: Boolean(on) }, storage, root);
}

/** Whether CSS animations are held to 60 a second. */
export function capsAt60(motion, energySaver = false) {
  return energySaver || motion.rate === "60";
}

/** True when Windows asks for less motion. */
export function systemAsksStill(win = globalThis.window) {
  try {
    return Boolean(win?.matchMedia?.("(prefers-reduced-motion: reduce)").matches);
  } catch {
    return false;
  }
}

/** Whether nothing in `area` (or anywhere) should move. */
export function areaStill(motion, area, systemStill = false) {
  if (systemStill || motion.style === "still") return true;
  return motion.style === "custom" && motion.off.includes(area);
}

/** The switch animation to use, given the owner's Switch animation choice. */
export function switchModeFor(motion, chosen) {
  if (chosen === "plain") return "plain";
  if (motion.style === "calm") return "plain";
  if (motion.style === "liquid") return "drop";
  if (motion.style === "scifi") return "charge";
  return chosen;
}

/** Whether the face should be drawn calm. */
export function faceCalm(motion, systemStill = false) {
  return motion.style === "calm" || areaStill(motion, "faces", systemStill);
}

/** Sets `data-motion` and `data-motion-off` on <html>; Standard adds nothing. */
export function paintMotion(motion, root = globalThis.document?.documentElement) {
  if (!root?.setAttribute) return;
  const m = normaliseMotion(motion);
  if (m.style === MOTION_DEFAULT) root.removeAttribute("data-motion");
  else root.setAttribute("data-motion", m.style);
  if (m.style === "custom" && m.off.length) root.setAttribute("data-motion-off", m.off.join(" "));
  else root.removeAttribute("data-motion-off");
  if (m.themeColours) root.removeAttribute("data-anim-colours");
  else root.setAttribute("data-anim-colours", "atlas");
}

/** Keeps an open window in step with the others. Returns a stop function. */
export function followMotion(win = globalThis.window, storage = globalThis.localStorage,
  root = globalThis.document?.documentElement) {
  if (!win || typeof win.addEventListener !== "function") return () => {};
  const repaint = () => paintMotion(readMotion(storage), root);
  const onStorage = (event) => {
    if (!event || event.key === null || event.key === MOTION_KEY) repaint();
  };
  win.addEventListener("storage", onStorage);
  win.addEventListener("focus", repaint);
  repaint();
  const stopClock = startClock(win, storage);
  return () => {
    stopClock();
    win.removeEventListener("storage", onStorage);
    win.removeEventListener("focus", repaint);
  };
}

/* ==========================================================================
   The clock: speed, the 60 a second cap, and Sci-fi's one edge line
   ========================================================================== */

/** Faces keep their own pace (their own settings), so speed leaves them be. */
const NOT_SCALED = ".reactor-orb, [class*='face']";

const clocks = new WeakMap();

/** The speed factor for right now. */
export function speedNow(storage = globalThis.localStorage) {
  return SPEED_FACTOR[readMotion(storage).speed];
}

/** A wait in JavaScript that has to outlast a CSS animation. */
export function scaledMs(ms, storage = globalThis.localStorage) {
  return Math.round(ms / speedNow(storage));
}

/**
 * The one outline round everything that changed: the smallest box holding all
 * of them, clipped to the window. One line for the group, never one per box
 * (the owner, 2026-12-30).
 */
export function groupBox(rects, width, height) {
  const seen = rects.filter((r) => r.width > 0 && r.height > 0);
  if (!seen.length) return null;
  const left = Math.max(0, Math.min(...seen.map((r) => r.left)));
  const top = Math.max(0, Math.min(...seen.map((r) => r.top)));
  const right = Math.min(width, Math.max(...seen.map((r) => r.left + r.width)));
  const bottom = Math.min(height, Math.max(...seen.map((r) => r.top + r.height)));
  if (right - left < 8 || bottom - top < 8) return null;
  return { left, top, width: right - left, height: bottom - top };
}

/** Draws the line once round `box`, then fades it away. */
function trace(doc, box, factor) {
  const NS = "http://www.w3.org/2000/svg";
  doc.querySelector(".scifi-trace")?.remove();
  const svg = doc.createElementNS(NS, "svg");
  svg.setAttribute("class", "scifi-trace");
  svg.setAttribute("aria-hidden", "true");
  Object.assign(svg.style, {
    position: "fixed", left: `${box.left}px`, top: `${box.top}px`,
    width: `${box.width}px`, height: `${box.height}px`,
    pointerEvents: "none", zIndex: "9998", overflow: "visible",
  });
  const line = doc.createElementNS(NS, "rect");
  for (const [k, v] of Object.entries({
    x: 1, y: 1, width: box.width - 2, height: box.height - 2, rx: 10, fill: "none",
    "stroke-width": 2, pathLength: 100, "stroke-dasharray": 100,
  })) line.setAttribute(k, String(v));
  line.style.stroke = "rgb(var(--anim-rgb, var(--accent-rgb)))";
  svg.append(line);
  doc.body.append(svg);
  const draw = 300 / factor;
  const fade = 200 / factor;
  line.animate?.([{ strokeDashoffset: 100 }, { strokeDashoffset: 0 }], { duration: draw, fill: "both" });
  const gone = svg.animate?.([{ opacity: 1 }, { opacity: 0 }], { duration: fade, delay: draw + 40, fill: "forwards" });
  if (gone) gone.onfinish = () => svg.remove();
  else svg.remove();
}

/**
 * Watches the page: every CSS animation and transition gets the chosen speed
 * as it starts; with a 60 cap on, it is also stepped by hand at 60 a second.
 * Returns a stop function. One per document.
 */
export function startClock(win = globalThis.window, storage = globalThis.localStorage) {
  const doc = win?.document;
  if (!doc?.addEventListener) return () => {};
  if (clocks.has(doc)) return clocks.get(doc);
  const held = new Map(); // animation -> speed factor
  let frame = 0;
  let last = 0;
  let changed = [];

  const step = (now) => {
    frame = 0;
    if (now - last >= 1000 / 60 - 1) {
      const gone = last ? now - last : 0;
      last = now;
      for (const [a, factor] of held) {
        if (a.playState === "idle" || a.playState === "finished") { held.delete(a); continue; }
        const end = a.effect?.getComputedTiming?.().endTime;
        const next = (a.currentTime ?? 0) + gone * factor;
        if (Number.isFinite(end) && next >= end) { held.delete(a); a.finish(); } else a.currentTime = next;
      }
    }
    if (held.size) frame = win.requestAnimationFrame(step);
    else last = 0;
  };

  const tune = (animation, factor, cap) => {
    if (cap) {
      animation.pause();
      held.set(animation, factor);
      if (!frame) frame = win.requestAnimationFrame(step);
    } else if (animation.updatePlaybackRate) animation.updatePlaybackRate(factor);
    else animation.playbackRate = factor;
  };

  const flush = () => {
    const rects = changed.filter((el) => el.isConnected).map((el) => el.getBoundingClientRect());
    changed = [];
    const box = groupBox(rects, win.innerWidth, win.innerHeight);
    if (box) trace(doc, box, speedNow(storage));
  };

  const onStart = (event) => {
    const el = event.target;
    if (!el?.getAnimations || el.matches?.(NOT_SCALED)) return;
    const motion = readMotion(storage);
    const factor = SPEED_FACTOR[motion.speed];
    const cap = capsAt60(motion, Boolean(win.__atlasEnergySaver));
    for (const a of el.getAnimations({ subtree: Boolean(event.pseudoElement) })) {
      if (a.effect?.target === el && !held.has(a)) tune(a, factor, cap);
    }
    if (event.animationName === "page-fade" && motion.style === "scifi"
        && !systemAsksStill(win) && !areaStill(motion, "pages")) {
      if (!changed.length) win.requestAnimationFrame(flush);
      changed.push(el);
    }
  };
  doc.addEventListener("animationstart", onStart, true);
  doc.addEventListener("transitionrun", onStart, true);

  const stop = () => {
    doc.removeEventListener("animationstart", onStart, true);
    doc.removeEventListener("transitionrun", onStart, true);
    if (frame) win.cancelAnimationFrame(frame);
    held.clear();
    clocks.delete(doc);
  };
  clocks.set(doc, stop);
  return stop;
}
