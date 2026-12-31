/**
 * The switch animation on this computer (2026-12-20, the owner: "All, by
 * importance", changeable in Settings and by chat).
 *
 *   importance  big switches charge up when turned on (the knob winds up,
 *               snaps over, a ring and sparks, a sweep of colour across the
 *               row); everyday switches are a liquid drop (the knob stretches
 *               and squishes). The default.
 *   charge      every switch charges up when turned on.
 *   drop        every switch is a liquid drop.
 *   plain       a plain slide, nothing extra.
 *
 * Turning a switch OFF is quiet: no ring, sparks or sweep, ever.
 *
 * WHAT "BIG" IS. The switches that let Atlas hear, see or do something new:
 * the hands-free wake phrase, the browser it may drive, the scripts it may
 * run, and picture mode on the screen; and in the bar, the Live, Watch and
 * wake-phrase buttons. The phone's own list is in SwitchStyle.kt.
 *
 * ONLY WHAT IS TRUE IS CELEBRATED. Several of these switches raise an
 * approval card: the tick is not on until a person says yes. So the charge
 * plays when the switch is really on (ticked, not a dash, not held), which may
 * be some time after the click. A card that is denied plays nothing.
 *
 * MOTION. Windows "Animation effects" off, or the Motion setting at Still (or
 * Switches held still in Custom), makes every switch move instantly with
 * nothing extra. Calm makes them plain, Liquid drops, Sci-fi charge-ups
 * (motion.js `switchModeFor`); Plain picked here stays plain.
 *
 * WHERE IT IS KEPT. This computer's own choice, localStorage `jarvis.switches`,
 * like the glass look. By chat the PC names it in X-Jarvis-Route's
 * `app_setting` (key `toggle_style`) and app-settings-route.js calls
 * `saveSwitchStyle` here.
 *
 * The switches stay `input type="checkbox"`: switches.css draws them, and
 * this file only adds the movement. Pure apart from what it is handed, so
 * node runs it (tests/switch-style.mjs).
 */

import { areaStill, readMotion, switchModeFor, systemAsksStill, scaledMs, faceRects, touchesFace } from "./motion.js";

export const SWITCH_KEY = "jarvis.switches";

/** The four choices. The default is "plain" (the owner, 2026-12-28). */
export const SWITCH_MODES = Object.freeze(["importance", "charge", "drop", "plain"]);

export const SWITCH_DEFAULT = "plain";

/** What the Settings buttons say. */
export const SWITCH_INFO = Object.freeze({
  importance: Object.freeze({
    label: "By importance",
    line: "Big switches charge up when you turn them on; everyday ones move like a liquid drop.",
  }),
  charge: Object.freeze({
    label: "Charge up everywhere",
    line: "Every switch charges up, with sparks, when you turn it on.",
  }),
  drop: Object.freeze({
    label: "Liquid drop everywhere",
    line: "Every knob stretches and squishes like a drop.",
  }),
  plain: Object.freeze({ label: "Plain", line: "A simple slide, nothing extra." }),
});

/** Said under the buttons while Windows has animation turned off. */
export const STILL_NOTE =
  "Windows \"Animation effects\" or the Motion setting is holding switches still, whatever is picked here.";

/** The big switches of this app, by element id. */
export const BIG_SWITCHES = Object.freeze(["hf-enabled", "be-switch", "sbx-switch", "sp-switch"]);

/** The bar's buttons that are switches of the same weight. */
export const BIG_BUTTONS = Object.freeze(["jarvis-live-toggle", "watch-toggle", "voice-auto"]);

/**
 * Which checkboxes are on/off switches. switches.css draws exactly these
 * (tests/switch-style.mjs checks the two agree); a tick box in a pick-several
 * list is not one (`.tick` keeps it a tick box).
 */
export const SWITCH_PARENTS = Object.freeze([
  ".toggle", ".satellite-switch", ".history-switch", ".menu-switch-label",
  ".mn-sync-row", ".asf-switch", ".dv-ability",
]);
export const SWITCH_SELECTOR =
  `input[type="checkbox"]:is(${SWITCH_PARENTS.map((p) => `${p} > input`).join(", ")}, `
  + `.switch, [role="switch"]):not(.tick)`;

/** How long after a click before "it is ticked" is believed. */
export const SETTLE_MS = 450;
/** An approval card stays open 15 minutes; a little past that we stop waiting. */
export const WAIT_MS = 16 * 60 * 1000;

export function normaliseSwitchStyle(value) {
  return SWITCH_MODES.includes(value) ? value : SWITCH_DEFAULT;
}

export function readSwitchStyle(storage = globalThis.localStorage) {
  try {
    return normaliseSwitchStyle(storage ? storage.getItem(SWITCH_KEY) : null);
  } catch {
    return SWITCH_DEFAULT;
  }
}

/** Saves a choice. Returns whether it was saved; an unknown value never is. */
export function saveSwitchStyle(mode, storage = globalThis.localStorage) {
  if (!SWITCH_MODES.includes(mode)) return false;
  try {
    if (!storage) return false;
    storage.setItem(SWITCH_KEY, mode);
  } catch {
    return false;
  }
  return true;
}

/** True when switches should not move: Windows asks, or the Motion setting. */
export function isStill(win = globalThis.window, storage = globalThis.localStorage) {
  return areaStill(readMotion(storage), "switches", systemAsksStill(win));
}

/**
 * What a switch does when it changes: "charge", "drop", "plain" or "none".
 * `big` is whether it is a big switch, `on` which way it went.
 */
export function effectFor(mode, big, on, still = false) {
  if (still) return "none";
  const m = normaliseSwitchStyle(mode);
  if (m === "plain") return "plain";
  const charges = m === "charge" || (m === "importance" && big);
  if (charges) return on ? "charge" : "plain";
  return "drop";
}

/** Whether a box is really on, not merely asked for. */
export function reallyOn(box) {
  return Boolean(box && box.checked && !box.indeterminate && !box.disabled);
}

/* ---- The page -------------------------------------------------------------- */

function restart(el, cls, ms, win) {
  el.classList.remove(cls);
  // Reading the box restarts a CSS animation that was already running.
  void el.offsetWidth;
  el.classList.add(cls);
  win.setTimeout(() => el.classList.remove(cls), scaledMs(ms));
}

/** The ring, the sparks and the sweep, drawn over the page and then removed. */
export function burst(control, row, doc = globalThis.document, win = globalThis.window) {
  const at = control.getBoundingClientRect();
  if (!at.width || !doc.body) return false;
  // Never on or over a face, or a box that holds one (the owner, 2026-12-30).
  const area = row && row !== control ? row.getBoundingClientRect() : null;
  const near = { left: at.left - 40, top: at.top - 40, width: at.width + 80, height: at.height + 80 };
  const faces = faceRects(doc);
  if (touchesFace(near, faces) || (area && touchesFace(area, faces))) return false;
  const layer = doc.createElement("div");
  layer.className = "sw-burst";
  layer.setAttribute("aria-hidden", "true");
  if (row && row !== control) {
    const r = row.getBoundingClientRect();
    const sweep = doc.createElement("i");
    sweep.className = "sw-sweep";
    Object.assign(sweep.style, {
      left: `${r.left}px`, top: `${r.top}px`, width: `${r.width}px`, height: `${r.height}px`,
    });
    layer.append(sweep);
  }
  const centre = doc.createElement("i");
  centre.className = "sw-centre";
  Object.assign(centre.style, {
    left: `${at.left + at.width / 2}px`, top: `${at.top + at.height / 2}px`,
  });
  const ring = doc.createElement("i");
  ring.className = "sw-ring";
  centre.append(ring);
  for (let n = 0; n < 8; n += 1) {
    const spark = doc.createElement("i");
    spark.className = "sw-spark";
    spark.style.setProperty("--sw-turn", `${n * 45}deg`);
    centre.append(spark);
  }
  layer.append(centre);
  doc.body.append(layer);
  win.setTimeout(() => layer.remove(), scaledMs(900));
  return true;
}

const rowOf = (box) => box.closest("label, .row, li") || box.parentElement;

/**
 * Watches the page's switches and the bar's big buttons. Returns a function
 * that stops watching.
 */
export function wireSwitches(doc = globalThis.document, win = globalThis.window,
  storage = globalThis.localStorage) {
  if (!doc || !win) return () => {};
  const waiting = new Map(); // key -> { box, id, until }
  let timer = null;
  const started = Date.now();
  const stillNow = () => isStill(win, storage);
  const modeNow = () => switchModeFor(readMotion(storage), readSwitchStyle(storage));

  const find = (w) => (w.id ? doc.getElementById(w.id) : w.box);
  const stopWaiting = () => {
    if (waiting.size === 0 && timer !== null) {
      win.clearInterval(timer);
      timer = null;
    }
  };
  const look = () => {
    const ready = [];
    for (const [key, w] of waiting) {
      const box = find(w);
      if (!box || box.isConnected === false || Date.now() > w.until) {
        waiting.delete(key);
      } else if (Date.now() >= w.from && reallyOn(box)) {
        waiting.delete(key);
        ready.push(box);
      }
    }
    // Several switches confirmed at once are one change: they just slide, so
    // sparks never go off on every box together (the owner, 2026-12-30).
    if (ready.length === 1 && !stillNow()) {
      restart(ready[0], "sw-charge", 700, win);
      burst(ready[0], rowOf(ready[0]), doc, win);
    }
    stopWaiting();
  };

  const onChange = (event) => {
    const box = event.target;
    if (!box || !box.matches?.(SWITCH_SELECTOR)) return;
    const on = box.checked;
    const key = box.id || box;
    waiting.delete(key);
    // Start the drop now: a tick later the plain slide had already begun, and
    // the knob jumped back to run it again (the owner's recording, 2026-12-28).
    const early = effectFor(modeNow(), BIG_SWITCHES.includes(box.id), on, stillNow()) === "drop";
    if (early) restart(box, "sw-drop", 500, win);
    // After the page's own handler, which may put the tick straight back.
    win.setTimeout(() => {
      if (early && box.checked !== on) box.classList.remove("sw-drop");
      const big = BIG_SWITCHES.includes(box.id);
      const effect = effectFor(modeNow(), big, on, stillNow());
      if (effect === "charge") {
        waiting.set(key, {
          box, id: box.id, from: Date.now() + SETTLE_MS, until: Date.now() + WAIT_MS,
        });
        if (timer === null) timer = win.setInterval(look, 150);
      }
      stopWaiting();
    }, 0);
  };
  doc.addEventListener("change", onChange, true);

  const observers = [];
  for (const id of BIG_BUTTONS) {
    const button = doc.getElementById(id);
    if (!button || typeof win.MutationObserver !== "function") continue;
    let was = button.getAttribute("aria-pressed") === "true";
    const observer = new win.MutationObserver(() => {
      const on = button.getAttribute("aria-pressed") === "true";
      // A window that has only just opened is reading what was already on.
      const turnedOn = on && !was && Date.now() - started > 3000;
      was = on;
      if (!turnedOn || doc.visibilityState === "hidden") return;
      if (effectFor(modeNow(), true, true, stillNow()) !== "charge") return;
      burst(button, null, doc, win);
    });
    observer.observe(button, { attributes: true, attributeFilter: ["aria-pressed"] });
    observers.push(observer);
  }

  return () => {
    doc.removeEventListener("change", onChange, true);
    for (const o of observers) o.disconnect();
    waiting.clear();
    stopWaiting();
  };
}
