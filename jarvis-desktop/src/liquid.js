/**
 * The Liquid Glass theme on this computer (2026-12-30, the owner: "I want a
 * true quality liquid glass with adjustable transparency as a UI theme in
 * atlas").
 *
 * WHAT IT IS. Two optional materials that go on top of the theme in use
 * (Reactor or Daylight, so each comes in dark and light). Atlas's own drawing:
 * no Apple asset, icon or font.
 *   "aurora" - Aurora Glass: see-through panels AND cards with a lit rim over
 *   a soft colour field. Bars bend their backdrop a little at the edges.
 *   "liquid" - Liquid Glass (2026-12-30, the owner: the first look "is not
 *   like the liquid glass of ios at all"): glass on the bars and tabs only,
 *   never on the content; very clear, bending and colour-splitting at the
 *   edges; a drop of glass marks the chosen tab (liquid-drop.js).
 *
 * OFF BY DEFAULT. While it is off no attribute is set, so every window is the
 * page it always was. It is separate from the Glass look (glass-look.js),
 * which keeps its own On/Off and strength.
 *
 * WHAT IT CANNOT DO. A page cannot read the Windows desktop behind the bar or
 * the widget, so nothing there bends: Windows' own Acrylic blurs it, and those
 * two stay more solid than the panels inside Atlas's windows.
 *
 * WHERE IT IS KEPT. localStorage `jarvis.liquid` (off/aurora/liquid) and
 * `jarvis.liquidClear` (0-100, how see-through).
 *
 * Pure apart from what it is handed, so node runs it (tests/liquid-glass.mjs);
 * only `followLiquid` touches a real document.
 */

import { createDrops } from "./liquid-drop.js";

export const LIQUID_KEY = "jarvis.liquid";
export const LIQUID_CLEAR_KEY = "jarvis.liquidClear";
export const LIQUID_MODES = Object.freeze(["off", "aurora", "liquid"]);
export const LIQUID_CLEAR_DEFAULT = 50;
/** One "more see-through" or "less see-through" asked in chat. */
export const LIQUID_CLEAR_STEP = 25;

export const LIQUID_INFO = Object.freeze({
  off: Object.freeze({ label: "Off", line: "Solid panels, or the Glass look if that is on." }),
  aurora: Object.freeze({
    label: "Aurora Glass",
    line: "Soft colour behind see-through, lit panels. Works with Reactor and Daylight.",
  }),
  liquid: Object.freeze({
    label: "Liquid Glass",
    line: "Clear glass on the bars and tabs only, which bends what is under it. The tab marker flows like a drop, and you can drag it.",
  }),
});

/** Said under the control while High Contrast is the theme. */
export const LIQUID_CONTRAST_NOTE =
  "High Contrast keeps solid panels, so the glass themes wait until you pick another theme.";

/**
 * How much of a panel's own colour is kept, from the least see-through
 * (slider 0, `solid`) to the most (slider 100, `clear`). liquid.css is
 * given these as variables by `paintLiquid`, and tests/liquid-glass.mjs
 * measures text contrast at both ends.
 *
 * `bar` sits straight on the Windows desktop, so it can only go a little
 * see-through (and less on Daylight). `board` is the widget window. `nav` is a
 * rail or a tab bar inside Atlas's windows. `card` holds the words.
 */
export const LIQUID_RANGES = Object.freeze({
  bar: Object.freeze({ solid: 0.97, clear: 0.84 }),
  barDaylight: Object.freeze({ solid: 0.98, clear: 0.89 }),
  board: Object.freeze({ solid: 0.97, clear: 0.84 }),
  nav: Object.freeze({ solid: 0.92, clear: 0.34 }),
  card: Object.freeze({ solid: 0.94, clear: 0.56 }),
  /* Liquid Glass alone, and only on bars and tabs: the slider runs from
     "tinted" (nearly solid) to "ultra clear", as Apple's does. */
  clearNav: Object.freeze({ solid: 0.92, clear: 0.08 }),
});

/** Liquid Glass: blur behind the glass (px) and accent tint mixed into it (%),
 *  at the tinted end and the ultra clear end of the slider. */
export const LIQUID_FROST = Object.freeze({ solid: 11, clear: 1.5 });
export const LIQUID_TINT = Object.freeze({ solid: 14, clear: 0 });

const between = (range, clear) =>
  Math.round((range.solid + (range.clear - range.solid) * (normaliseClear(clear) / 100)) * 10) / 10;
export const frostAt = (clear) => between(LIQUID_FROST, clear);
export const tintAt = (clear) => between(LIQUID_TINT, clear);

/**
 * One number that slows or speeds every glass movement: a multiplier on each
 * duration, read from the CSS variable --motion-slow on <html>. 1 is the
 * default pace (already calm: half of Atlas's first motion clips); 2 is twice
 * as slow. An animation speed setting only has to set that variable.
 */
export function slowness(doc) {
  const raw = doc.defaultView?.getComputedStyle?.(doc.documentElement).getPropertyValue("--motion-slow");
  const n = parseFloat(raw ?? "");
  return Number.isFinite(n) && n > 0 ? Math.min(4, Math.max(0.25, n)) : 1;
}

/** From this "see-through" value up, muted text is drawn as full text. */
export const LIQUID_FULL_TEXT_AT = 75;

export function normaliseLiquid(value) {
  return value === "aurora" || value === "liquid" ? value : "off";
}

export function normaliseClear(value) {
  const n = typeof value === "string" && value.trim() === "" ? NaN : Number(value);
  if (value === null || value === undefined || !Number.isFinite(n)) return LIQUID_CLEAR_DEFAULT;
  return Math.min(100, Math.max(0, Math.round(n)));
}

/** The slider after "more" or "less" asked in chat. */
export function stepClear(now, word) {
  const step = word === "more" ? LIQUID_CLEAR_STEP : word === "less" ? -LIQUID_CLEAR_STEP : 0;
  return normaliseClear(normaliseClear(now) + step);
}

/** The panel strength for one surface at one slider value. */
export function keepAt(surface, clear) {
  const r = LIQUID_RANGES[surface];
  const t = normaliseClear(clear) / 100;
  return Math.round((r.solid + (r.clear - r.solid) * t) * 1000) / 1000;
}

export function readLiquid(storage = globalThis.localStorage) {
  try {
    return storage ? normaliseLiquid(storage.getItem(LIQUID_KEY)) : "off";
  } catch {
    return "off";
  }
}

export function readClear(storage = globalThis.localStorage) {
  try {
    return normaliseClear(storage ? storage.getItem(LIQUID_CLEAR_KEY) : null);
  } catch {
    return LIQUID_CLEAR_DEFAULT;
  }
}

/** Sets or clears the look on <html>. Off leaves no trace. */
export function paintLiquid(mode, clear, root = globalThis.document?.documentElement) {
  if (!root) return;
  const vars = ["bar", "barDaylight", "board", "nav", "card", "clearNav"];
  const name = (s) =>
    `--lg-keep-${s === "barDaylight" ? "bar-day" : s === "clearNav" ? "clear-nav" : s}`;
  const look = normaliseLiquid(mode);
  if (look === "off") {
    root.removeAttribute("data-liquid");
    root.removeAttribute("data-liquid-text");
    for (const s of vars) root.style?.removeProperty(name(s));
    root.style?.removeProperty("--lg-frost");
    root.style?.removeProperty("--lg-tint");
    return;
  }
  const c = normaliseClear(clear);
  root.setAttribute("data-liquid", look);
  if (c >= LIQUID_FULL_TEXT_AT) root.setAttribute("data-liquid-text", "full");
  else root.removeAttribute("data-liquid-text");
  for (const s of vars) root.style?.setProperty(name(s), `${Math.round(keepAt(s, c) * 1000) / 10}%`);
  root.style?.setProperty("--lg-frost", `${frostAt(c)}px`);
  root.style?.setProperty("--lg-tint", `${tintAt(c)}%`);
}

function save(key, value, storage) {
  try {
    if (!storage) return false;
    storage.setItem(key, value);
    return true;
  } catch {
    return false;
  }
}

export function saveLiquid(mode, storage = globalThis.localStorage, root = globalThis.document?.documentElement) {
  if (!LIQUID_MODES.includes(mode)) return false;
  if (!save(LIQUID_KEY, mode, storage)) return false;
  paintLiquid(mode, readClear(storage), root);
  return true;
}

export function saveClear(value, storage = globalThis.localStorage, root = globalThis.document?.documentElement) {
  const c = normaliseClear(value);
  if (!save(LIQUID_CLEAR_KEY, String(c), storage)) return false;
  paintLiquid(readLiquid(storage), c, root);
  return true;
}

/* ---------------------------------------------------------------- refraction */

/** The width of the curved edge that bends light, and how far it pulls. */
export const BEZEL_PX = 22;
export const MAX_SHIFT_PX = 18;
/* Liquid Glass: a wider curve that pulls further and splits colour a little. */
export const CLEAR_BEZEL_PX = 28;
export const CLEAR_SHIFT_PX = 30;
/** How much less red-to-blue bend: the coloured fringe at the very edge. */
export const DISPERSION = 0.06;
/** A surface bigger than this keeps the blur and the rim but does not bend. */
export const MAX_REFRACT_PIXELS = 900_000;

/**
 * The displacement map for a rounded rectangle: an RGBA picture where red is
 * how far to look sideways and green how far up or down, 128 meaning "here".
 * Only the curved edge is non-neutral, and it always looks INWARD, so nothing
 * is fetched from outside the pane.
 */
export function displacementMap(width, height, radius, bezel = BEZEL_PX, magnify = 0, shift = MAX_SHIFT_PX) {
  const w = Math.max(1, Math.round(width));
  const h = Math.max(1, Math.round(height));
  const r = Math.max(0, Math.min(radius, w / 2, h / 2));
  const b = Math.max(1, Math.min(bezel, w / 2, h / 2));
  const data = new Uint8ClampedArray(w * h * 4);
  for (let y = 0; y < h; y += 1) {
    for (let x = 0; x < w; x += 1) {
      const px = x + 0.5 - w / 2;
      const py = y + 0.5 - h / 2;
      // Signed distance to the rounded rectangle, and its outward direction.
      const qx = Math.abs(px) - (w / 2 - r);
      const qy = Math.abs(py) - (h / 2 - r);
      let dist;
      let nx = 0;
      let ny = 0;
      if (qx > 0 && qy > 0) {
        const len = Math.hypot(qx, qy) || 1;
        dist = r - len;
        nx = qx / len;
        ny = qy / len;
      } else if (qx > qy) {
        dist = r - qx;
        nx = 1;
      } else {
        dist = r - qy;
        ny = 1;
      }
      // A quarter-circle bevel: strongest at the very edge, gone at the bezel.
      let m = 0;
      if (dist >= 0 && dist < b) {
        const t = 1 - dist / b;
        m = 1 - Math.sqrt(1 - t * t);
      }
      const i = (y * w + x) * 4;
      // `magnify` also looks toward the middle everywhere, which is what a
      // thick lens does: what is under it looks bigger.
      data[i] = Math.round(128 - Math.sign(px) * nx * m * 127 - (px * magnify * 127) / shift);
      data[i + 1] = Math.round(128 - Math.sign(py) * ny * m * 127 - (py * magnify * 127) / shift);
      data[i + 2] = 128;
      data[i + 3] = 255;
    }
  }
  return data;
}

/** The floating and navigation surfaces that bend light. Cards never do. */
export const REFRACT_SELECTOR =
  ".shell, .widget-shell, .rail, .settings-rail, .settings-jump, #hud-stage-nav";
/** Liquid Glass also floats the settings search over the page. */
export const CLEAR_REFRACT_SELECTOR = `${REFRACT_SELECTOR}, .settings-search`;

const SVG_NS = "http://www.w3.org/2000/svg";

export function calm(doc) {
  const html = doc.documentElement;
  if (html.getAttribute("data-motion") === "still") return true;
  return Boolean(doc.defaultView?.matchMedia?.("(prefers-reduced-motion: reduce)").matches);
}

/**
 * One SVG filter that bends a `w` by `h` backdrop. With `split`, red, green
 * and blue bend by slightly different amounts, which leaves a thin coloured
 * fringe at the curve, as thick glass does.
 */
export function makeLens(doc, id, w, h, radius, { bezel = BEZEL_PX, shift = MAX_SHIFT_PX, split = 0, magnify = 0 } = {}) {
  const canvas = doc.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");
  if (!ctx) return null;
  const map = displacementMap(w, h, radius, bezel, magnify, shift);
  ctx.putImageData(new doc.defaultView.ImageData(map, w, h), 0, 0);
  const el = (tag, attrs) => {
    const node = doc.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
    return node;
  };
  const filter = el("filter", {
    id, x: 0, y: 0, width: w, height: h,
    filterUnits: "userSpaceOnUse", "color-interpolation-filters": "sRGB",
  });
  filter.appendChild(el("feImage", {
    x: 0, y: 0, width: w, height: h, preserveAspectRatio: "none", result: "map",
    href: canvas.toDataURL("image/png"),
  }));
  const bend = (scale, result) => el("feDisplacementMap", {
    in: "SourceGraphic", in2: "map", scale, xChannelSelector: "R", yChannelSelector: "G",
    ...(result ? { result } : {}),
  });
  if (!split) {
    filter.appendChild(bend(shift * 2));
    return filter;
  }
  const rows = ["1 0 0 0 0  0 0 0 0 0  0 0 0 0 0", "0 0 0 0 0  0 1 0 0 0  0 0 0 0 0", "0 0 0 0 0  0 0 0 0 0  0 0 1 0 0"];
  [1 + split, 1, 1 - split].forEach((factor, i) => {
    filter.appendChild(bend(shift * 2 * factor, `bent${i}`));
    filter.appendChild(el("feColorMatrix", {
      in: `bent${i}`, type: "matrix", values: `${rows[i]}  0 0 0 1 0`, result: `one${i}`,
    }));
  });
  filter.appendChild(el("feBlend", { in: "one0", in2: "one1", mode: "screen", result: "two" }));
  filter.appendChild(el("feBlend", { in: "two", in2: "one2", mode: "screen" }));
  return filter;
}

/**
 * Builds one SVG filter per surface and hands it to the stylesheet as
 * `--lg-refract`. A filter is rebuilt only when its surface changes size.
 */
export function createRefraction(doc) {
  const win = doc.defaultView;
  const seen = new Map();
  let defs = null;
  let next = 0;
  let queued = 0;

  const ensureDefs = () => {
    if (defs) return defs;
    const svg = doc.createElementNS(SVG_NS, "svg");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("width", "0");
    svg.setAttribute("height", "0");
    svg.style.position = "absolute";
    defs = doc.createElementNS(SVG_NS, "defs");
    svg.appendChild(defs);
    doc.body.appendChild(svg);
    return defs;
  };

  const drop = (el) => {
    const entry = seen.get(el);
    if (!entry) return;
    entry.filter?.remove();
    el.style.removeProperty("--lg-refract");
    entry.key = "";
  };

  const build = (el, clear) => {
    const entry = seen.get(el);
    const rect = el.getBoundingClientRect();
    const w = Math.round(rect.width);
    const h = Math.round(rect.height);
    if (w < 24 || h < 24 || w * h > MAX_REFRACT_PIXELS) return drop(el);
    const radius = parseFloat(win.getComputedStyle(el).borderTopLeftRadius) || 0;
    const key = `${w}x${h}r${radius}${clear ? "c" : ""}`;
    if (entry.key === key) return;
    const lens = clear
      ? { bezel: Math.min(CLEAR_BEZEL_PX, h * 0.3), shift: Math.min(CLEAR_SHIFT_PX, h * 0.34), split: DISPERSION }
      : { bezel: BEZEL_PX, shift: MAX_SHIFT_PX, split: 0 };
    const id = `lg-${(next += 1)}`;
    const filter = makeLens(doc, id, w, h, radius, lens);
    if (!filter) return;
    ensureDefs().appendChild(filter);
    entry.filter?.remove();
    entry.filter = filter;
    entry.key = key;
    el.style.setProperty("--lg-refract", `url(#${id})`);
  };

  const sizes = win.ResizeObserver
    ? new win.ResizeObserver(() => schedule())
    : null;

  function run() {
    queued = 0;
    const html = doc.documentElement;
    const look = html.getAttribute("data-liquid");
    const on = Boolean(look) && html.getAttribute("data-theme") !== "high-contrast" && !calm(doc);
    const selector = look === "liquid" ? CLEAR_REFRACT_SELECTOR : REFRACT_SELECTOR;
    for (const el of doc.querySelectorAll(CLEAR_REFRACT_SELECTOR)) {
      if (!seen.has(el)) {
        seen.set(el, { key: "", filter: null });
        sizes?.observe(el);
      }
    }
    for (const el of seen.keys()) {
      if (on && el.isConnected && el.matches(selector)) build(el, look === "liquid");
      else drop(el);
    }
  }

  // Only once things have been still for a moment: the bar grows many times
  // while an answer streams, and each new map costs work.
  function schedule() {
    win.clearTimeout(queued);
    queued = win.setTimeout(run, 280);
  }

  const attrs = new win.MutationObserver(schedule);
  attrs.observe(doc.documentElement, { attributes: true, attributeFilter: ["data-liquid", "data-theme", "data-motion"] });
  // A tab bar made after the page loaded is picked up too.
  const late = new win.MutationObserver((list) => {
    for (const m of list) {
      for (const node of m.addedNodes) {
        if (node.nodeType === 1 && (node.matches(CLEAR_REFRACT_SELECTOR) || node.querySelector(CLEAR_REFRACT_SELECTOR))) {
          schedule();
          return;
        }
      }
    }
  });
  late.observe(doc.body, { childList: true, subtree: true });
  run();
  return { run, schedule };
}

/** The soft light that follows the pointer over a pane of glass. */
function followPointer(doc) {
  let frame = 0;
  doc.addEventListener("pointermove", (event) => {
    if (frame || !doc.documentElement.getAttribute("data-liquid") || calm(doc)) return;
    const el = event.target?.closest?.(CLEAR_REFRACT_SELECTOR);
    if (!el) return;
    frame = doc.defaultView.requestAnimationFrame(() => {
      frame = 0;
      const rect = el.getBoundingClientRect();
      el.style.setProperty("--lg-x", `${Math.round(event.clientX - rect.left)}px`);
      el.style.setProperty("--lg-y", `${Math.round(event.clientY - rect.top)}px`);
      // The highlight on the rim sits on the side the pointer is on.
      const towards = (at, from, size) => (((at - from) / Math.max(1, size)) * 4 - 2).toFixed(2);
      el.style.setProperty("--lg-sx", `${towards(event.clientX, rect.left, rect.width)}px`);
      el.style.setProperty("--lg-sy", `${towards(event.clientY, rect.top, rect.height)}px`);
    });
  }, { passive: true });
}

/* ---------------------------------------- Liquid Glass alone: touch and edge */

export const TOUCH_MS = 1100;

/** Atlas's faces and mark. They are animation already, so nothing the glass
 *  adds may be drawn on or over them (the owner, 2026-12-30). */
export const FACE_SELECTOR = ".reactor, .reactor-wrap, .face-wrap, .now-face, .rail-mark";

/**
 * A press lights the glass from under the pointer and the light spreads through
 * THAT pane only - never its neighbours, so one thing lights at a time.
 */
function followTouch(doc) {
  const win = doc.defaultView;
  doc.addEventListener("pointerdown", (event) => {
    if (event.button !== 0 || calm(doc)) return;
    if (doc.documentElement.getAttribute("data-liquid") !== "liquid") return;
    if (doc.documentElement.getAttribute("data-theme") === "high-contrast") return;
    const el = event.target?.closest?.(CLEAR_REFRACT_SELECTOR);
    if (!el || el.matches(".shell, .widget-shell")) return;
    if (event.target.closest(FACE_SELECTOR)) return;
    const rect = el.getBoundingClientRect();
    // A pane with a face in it is lit only below the face.
    const face = el.querySelector(FACE_SELECTOR)?.getBoundingClientRect();
    const top = face && face.height ? Math.min(rect.bottom, Math.max(rect.top, face.bottom + 6)) : rect.top;
    const pane = doc.createElement("div");
    pane.className = "lg-touch";
    pane.setAttribute("aria-hidden", "true");
    Object.assign(pane.style, {
      left: `${rect.left}px`, top: `${top}px`, width: `${rect.width}px`, height: `${rect.bottom - top}px`,
      borderRadius: win.getComputedStyle(el).borderRadius,
    });
    const light = doc.createElement("i");
    const size = Math.min(260, Math.max(rect.width, rect.height));
    Object.assign(light.style, {
      left: `${event.clientX - rect.left - size / 2}px`, top: `${event.clientY - top - size / 2}px`,
      width: `${size}px`, height: `${size}px`,
    });
    pane.appendChild(light);
    doc.body.appendChild(pane);
    if (!light.animate) return void pane.remove();
    const run = light.animate(
      [
        { transform: "scale(0.2)", opacity: 0 },
        { transform: "scale(0.9)", opacity: 1, offset: 0.3 },
        { transform: "scale(1.8)", opacity: 0 },
      ],
      { duration: TOUCH_MS * slowness(doc), easing: "ease-out" },
    );
    run.id = "lg-touch";
    run.onfinish = () => pane.remove();
  });
}

/**
 * The scroll edge: while the settings search floats over the page, what slides
 * under it softens and fades first, so the words on the glass stay readable.
 */
function createScrollEdge(doc) {
  const win = doc.defaultView;
  let edge = null;
  let frame = 0;
  const update = () => {
    frame = 0;
    const search = doc.querySelector(".settings-search");
    const rect = search?.getBoundingClientRect();
    const show = doc.documentElement.getAttribute("data-liquid") === "liquid" &&
      doc.documentElement.getAttribute("data-theme") !== "high-contrast" &&
      rect && rect.width > 0 && rect.top <= 10;
    if (!show) {
      edge?.classList.remove("on");
      return;
    }
    if (!edge) {
      edge = doc.createElement("div");
      edge.className = "lg-edge";
      edge.setAttribute("aria-hidden", "true");
      doc.body.appendChild(edge);
    }
    Object.assign(edge.style, {
      left: `${rect.left}px`, width: `${rect.width}px`, height: `${rect.bottom + 22}px`,
    });
    edge.classList.add("on");
  };
  const schedule = () => { if (!frame) frame = win.requestAnimationFrame(update); };
  doc.addEventListener("scroll", schedule, { capture: true, passive: true });
  win.addEventListener("resize", schedule);
  new win.MutationObserver(schedule)
    .observe(doc.documentElement, { attributes: true, attributeFilter: ["data-liquid", "data-theme"] });
  schedule();
}

/** A window you are not using: its glass dims, as Apple's does. */
function followFocus(win) {
  const root = win.document.documentElement;
  win.addEventListener("blur", () => {
    if (root.getAttribute("data-liquid") === "liquid") root.setAttribute("data-liquid-away", "");
  });
  win.addEventListener("focus", () => root.removeAttribute("data-liquid-away"));
}

/** Keeps an open window in step, as glass-look.js's followGlass does. */
export function followLiquid(win = globalThis.window, storage = globalThis.localStorage) {
  if (!win?.document) return () => {};
  const root = win.document.documentElement;
  const repaint = () => paintLiquid(readLiquid(storage), readClear(storage), root);
  const onStorage = (event) => {
    if (!event || event.key === null || event.key === LIQUID_KEY || event.key === LIQUID_CLEAR_KEY) repaint();
  };
  win.addEventListener("storage", onStorage);
  win.addEventListener("focus", repaint);
  repaint();
  createRefraction(win.document);
  followPointer(win.document);
  followTouch(win.document);
  createScrollEdge(win.document);
  followFocus(win);
  createDrops(win.document);
  return () => {
    win.removeEventListener("storage", onStorage);
    win.removeEventListener("focus", repaint);
  };
}
