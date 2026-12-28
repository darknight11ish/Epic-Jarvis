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
 * Pure apart from what it is handed, so node runs it (tests/motion.mjs).
 */

export const MOTION_KEY = "jarvis.motion";

export const MOTION_STYLES = Object.freeze(
  ["still", "calm", "standard", "lively", "liquid", "scifi", "custom"]);

export const MOTION_DEFAULT = "standard";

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
  return { style, off };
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
  return write({ style: "custom", off: MOTION_AREAS.filter((a) => off.has(a)) }, storage, root);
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
  return () => {
    win.removeEventListener("storage", onStorage);
    win.removeEventListener("focus", repaint);
  };
}
