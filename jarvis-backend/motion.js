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
 * 60, endless loops too. Faces are not touched here: they have their own
 * settings.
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

/** For a loop drawn in script: whether to hold it to 60 a second right now. */
export function heldTo60(win = globalThis.window, storage = globalThis.localStorage) {
  return capsAt60(readMotion(storage), Boolean(win?.__atlasEnergySaver));
}

/** A loop's own pacer: given the frame's time, whether to draw on this one. */
export function makePacer(win = globalThis.window, storage = globalThis.localStorage) {
  let due = 0;
  return (now) => {
    if (!heldTo60(win, storage)) return true;
    const pace = pace60(due, now);
    due = pace.due;
    return pace.step;
  };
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
  if (m.speed === SPEED_DEFAULT) root.removeAttribute("data-anim-speed");
  else root.setAttribute("data-anim-speed", m.speed);
  // The clock applies it to animations already running.
  const view = root.ownerDocument?.defaultView;
  view?.dispatchEvent?.(new view.Event("atlas-motion"));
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

/**
 * Where an Atlas face is drawn. The face is already animation, so nothing of
 * ours is drawn on or over it (the owner, 2026-12-30), and speed leaves its own
 * movement alone.
 */
export const FACE_SELECTOR =
  "#reactor, .reactor-orb, #reactor-face, .face-wrap, #face-frame, .now-face, #studio-face";

/** True when `box` would put anything on or over a face that is on show. */
export function touchesFace(box, faces) {
  return faces.some((f) => f.width > 0 && f.height > 0
    && box.left < f.left + f.width && f.left < box.left + box.width
    && box.top < f.top + f.height && f.top < box.top + box.height);
}

/** The boxes of the faces in this page. */
export function faceRects(doc) {
  return [...(doc.querySelectorAll?.(FACE_SELECTOR) ?? [])].map((el) => el.getBoundingClientRect());
}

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
  // Never a line round the whole screen: that is not a group (the owner).
  if (right - left >= width * 0.95 && bottom - top >= height * 0.95) return null;
  return { left, top, width: right - left, height: bottom - top };
}

/**
 * Should this screen refresh step a capped animation? `due` is when the next
 * of the 60 is owed; it moves by exactly 1/60 s, so 75, 90 or 144 Hz screens
 * average 60 rather than rounding down to every second or third refresh.
 */
export function pace60(due, now) {
  if (now < due - 1) return { step: false, due };
  const next = due + 1000 / 60;
  return { step: true, due: next > now ? next : now + 1000 / 60 };
}

/** The groups of boxes a page is made of. */
export const GROUP_SELECTOR =
  "#approvals, #rail-waiting, .rail-section, fieldset, details, section:not(.view):not(.tabpanel)";

/**
 * Which changed group gets the line: the one the owner acted on (the innermost
 * if there are several). Otherwise only one that changes alone and may do so
 * unasked. Several changing by themselves get nothing, to stay calm.
 */
export function pickGroup(changed, acted) {
  const holds = (a, b) => a !== b && a.el.contains(b.el);
  if (acted) {
    const mine = changed.filter((c) => c.el.contains(acted));
    if (mine.length) return mine.find((c) => !mine.some((o) => holds(c, o))) ?? mine[0];
  }
  const open = changed.filter((c) => acted || c.always);
  return open.length === 1 ? open[0] : null;
}

/** What makes a group "changed": shown or not, open or not, how many boxes. */
export function groupSignature(el) {
  if (el.hidden || el.closest?.("[hidden]")) return "off";
  return `${el.open === false ? "shut" : "on"} ${el.children?.length ?? 0}`;
}

/**
 * Is this event the owner acting on something? A click, or Enter or Space on a
 * control. Typing is not.
 */
export function isAction(event) {
  if (event.type !== "keydown") return true;
  if (event.key !== "Enter" && event.key !== " ") return false;
  return !event.target?.closest?.("textarea, [contenteditable], input:not([type=checkbox], [type=radio], [type=button])");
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
  const held = new Map(); // animation -> speed factor (only while capped)
  let frame = 0;
  let last = 0;
  let due = 0;
  let changed = [];

  // Hidden, or the page has put itself to sleep: nothing is stepped by hand.
  const resting = () => doc.hidden === true
    || Boolean(doc.documentElement?.classList?.contains("jarvis-asleep"));
  // Loops that never end are left to CSS, so its own pauses keep working.
  const ends = (a) => Number.isFinite(a.effect?.getComputedTiming?.().endTime);
  const rate = (a, factor) => {
    if (a.updatePlaybackRate) a.updatePlaybackRate(factor);
    else a.playbackRate = factor;
  };

  // Loops held to 60: their own rate is 0, so CSS can still pause them.
  const loops = new Set();
  const release = (a, factor) => {
    held.delete(a);
    rate(a, factor);
    if (!loops.delete(a)) a.play();
  };

  const step = (now) => {
    frame = 0;
    if (resting()) {
      // Unseen: end the short ones, hand the loops back to CSS, and stop
      // asking for frames. The next retune holds the loops again.
      for (const [a, factor] of held) {
        if (loops.delete(a)) rate(a, factor);
        else if (a.playState !== "idle") a.finish();
      }
      held.clear();
      seen = "";
    } else {
      const pace = pace60(due, now);
      if (pace.step) {
        const gone = last ? now - last : 0;
        last = now;
        due = pace.due;
        for (const [a, factor] of held) {
          if (a.playState === "idle" || a.playState === "finished") {
            held.delete(a);
            loops.delete(a);
            continue;
          }
          if (loops.has(a) && a.playState !== "running") continue;
          const end = a.effect.getComputedTiming().endTime;
          const next = (a.currentTime ?? 0) + gone * factor;
          if (next >= end) { held.delete(a); a.finish(); } else a.currentTime = next;
        }
      }
    }
    if (held.size) frame = win.requestAnimationFrame(step);
    else { last = 0; due = 0; }
  };

  const tune = (a, factor, cap) => {
    if (cap && a.playState === "running" && !resting()) {
      if (ends(a)) a.pause();
      else {
        rate(a, 0);
        loops.add(a);
      }
      held.set(a, factor);
      if (!frame) frame = win.requestAnimationFrame(step);
    } else rate(a, factor);
  };

  // A change of speed, rate or battery saver reaches what is already running.
  let seen = "";
  const retune = () => {
    const motion = readMotion(storage);
    const factor = SPEED_FACTOR[motion.speed];
    const cap = capsAt60(motion, Boolean(win.__atlasEnergySaver));
    const now = `${factor} ${cap}`;
    if (now === seen) return;
    seen = now;
    for (const a of doc.getAnimations?.() ?? []) {
      const el = a.effect?.target;
      if (!el || el.closest?.(FACE_SELECTOR)) continue;
      if (!held.has(a)) tune(a, factor, cap);
      else if (cap) held.set(a, factor);
      else release(a, factor);
    }
  };
  win.addEventListener?.("atlas-motion", retune);
  // For the loops drawn in script (the HUD's map, the story tree).
  win.__atlasPacer = () => makePacer(win, storage);

  // Groups that change without a page change: cards arriving, a panel opened.
  const seenGroups = new WeakMap();
  let acted = null;
  let actedAt = 0;
  let pageDrewAt = -Infinity;
  let pending = new Set();
  let watcher = null;
  const clock = () => (win.performance?.now ? win.performance.now() : Date.now());
  const onAct = (event) => {
    if (isAction(event)) { acted = event.target; actedAt = clock(); }
    else actedAt = 0; // typing ends it
  };
  const sciFi = () => {
    const motion = readMotion(storage);
    return motion.style === "scifi" && !systemAsksStill(win) && !areaStill(motion, "pages");
  };
  const drawGroup = () => {
    const groups = [...pending].filter((el) => el.isConnected);
    pending = new Set();
    const changed = [];
    for (const el of groups) {
      const now = groupSignature(el);
      const before = seenGroups.get(el);
      seenGroups.set(el, now);
      if (now === "off" || before === now) continue;
      changed.push({ el, always: el.matches("#approvals, #rail-waiting") });
    }
    // A page change draws its own line; it wins.
    if (!changed.length || !sciFi() || clock() - pageDrewAt < 500) return;
    const win1 = pickGroup(changed, clock() - actedAt < 1500 ? acted : null);
    if (!win1 || win1.el.querySelector?.(FACE_SELECTOR)) return;
    const box = groupBox([win1.el.getBoundingClientRect()], win.innerWidth, win.innerHeight);
    if (box && !touchesFace(box, faceRects(doc))) trace(doc, box, speedNow(storage));
  };
  if (win.MutationObserver && doc.body) {
    for (const el of doc.querySelectorAll(GROUP_SELECTOR)) seenGroups.set(el, groupSignature(el));
    watcher = new win.MutationObserver((records) => {
      const fresh = !pending.size;
      for (const r of records) {
        const nodes = [r.target, ...(r.addedNodes ?? [])];
        for (const n of nodes) {
          if (n.nodeType !== 1) continue;
          const group = n.closest(GROUP_SELECTOR);
          if (group) pending.add(group);
          if (r.type === "attributes") for (const g of n.querySelectorAll(GROUP_SELECTOR)) pending.add(g);
        }
      }
      if (fresh && pending.size) win.requestAnimationFrame(() => win.requestAnimationFrame(drawGroup));
    });
    watcher.observe(doc.body, {
      subtree: true, childList: true, attributes: true, attributeFilter: ["hidden", "open"],
    });
    doc.addEventListener("pointerdown", onAct, true);
    doc.addEventListener("keydown", onAct, true);
  }

  const flush = () => {
    const rects = changed.filter((el) => el.isConnected).map((el) => el.getBoundingClientRect());
    changed = [];
    const box = groupBox(rects, win.innerWidth, win.innerHeight);
    // No line at all when the part that changed holds a face.
    if (box && !touchesFace(box, faceRects(doc))) {
      pageDrewAt = clock();
      trace(doc, box, speedNow(storage));
    }
  };

  const onStart = (event) => {
    const el = event.target;
    if (!el?.getAnimations || el.closest?.(FACE_SELECTOR)) return;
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
    win.removeEventListener?.("atlas-motion", retune);
    watcher?.disconnect();
    doc.removeEventListener("pointerdown", onAct, true);
    doc.removeEventListener("keydown", onAct, true);
    if (frame) win.cancelAnimationFrame(frame);
    for (const a of [...loops]) release(a, SPEED_FACTOR[readMotion(storage).speed]);
    held.clear();
    clocks.delete(doc);
  };
  clocks.set(doc, stop);
  return stop;
}
