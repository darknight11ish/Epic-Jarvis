/**
 * The drop of glass that marks the chosen tab in the Liquid Glass theme.
 *
 * At rest it is a quiet lit pill. When the choice changes it lifts, stretches
 * along its way, lenses the words it passes over and settles with a small
 * wobble. On the tab bar and the Brain's rail it can also be held and slid to
 * another tab; letting go presses that tab. Rows of choices in Settings only
 * get the movement: sliding there could change a setting by accident.
 *
 * It is drawn on top of the page (position: fixed) and takes no clicks, so no
 * window's layout or markup changes. Nothing moves when motion is off or
 * Windows asks for reduced motion, and there is no drop in any other theme.
 */
import { calm, makeLens, slowness } from "./liquid.js";

/** Tab groups: the drop stays, and can be dragged. */
export const DROP_NAV = Object.freeze([
  Object.freeze({ group: "#hud-stage-nav", chosen: '.hud-nav-tab[aria-pressed="true"]', item: ".hud-nav-tab" }),
  Object.freeze({ group: "#rail-nav", chosen: '.rail-item[aria-selected="true"]', item: ".rail-item" }),
]);
/** Rows of choices: the drop appears only while it travels. */
export const DROP_CHOICES = Object.freeze({ group: ".choices", chosen: '.choice[aria-pressed="true"]', item: ".choice" });

/* A calm pace (2026-12-30, the owner: animations are way too fast): half the
   speed of the first build. --motion-slow stretches or shortens it. */
export const DROP_MS = 1240;
const STEPS = 72;

/**
 * The frames of one trip, from one box to another: a damped spring for the
 * place, a stretch with speed, and a swell while in the air. Each frame is
 * { t, x, y, sx, sy } with x/y the offset from the destination.
 */
export function dropFrames(from, to, steps = STEPS) {
  const damping = 0.76;
  const omega = 13; // per whole trip
  const omegaD = omega * Math.sqrt(1 - damping * damping);
  const place = (t) =>
    t >= 1 ? 1 : 1 - Math.exp(-damping * omega * t) * (Math.cos(omegaD * t) + ((damping * omega) / omegaD) * Math.sin(omegaD * t));
  const dx = from.left + from.width / 2 - (to.left + to.width / 2);
  const dy = from.top + from.height / 2 - (to.top + to.height / 2);
  const along = Math.abs(dx) >= Math.abs(dy) ? "x" : "y";
  const frames = [];
  for (let i = 0; i <= steps; i += 1) {
    const t = i / steps;
    const p = place(t);
    const speed = Math.min(1, Math.abs(place(Math.min(1, t + 1 / steps)) - p) * steps * 0.2);
    const swell = Math.sin(Math.PI * Math.min(1, t / 0.75)) * 0.2;
    const stretch = 1 + speed * 0.45;
    const squash = 1 - speed * 0.18;
    const w = from.width / to.width + (1 - from.width / to.width) * p;
    const h = from.height / to.height + (1 - from.height / to.height) * p;
    frames.push({
      t,
      x: dx * (1 - p),
      y: dy * (1 - p),
      sx: w * (1 + swell) * (along === "x" ? stretch : squash),
      sy: h * (1 + swell * 1.6) * (along === "y" ? stretch : squash),
    });
  }
  return frames;
}

const box = (r) => ({ left: r.left, top: r.top, width: r.width, height: r.height });
const same = (a, b) =>
  a && b && Math.abs(a.left - b.left) < 0.5 && Math.abs(a.top - b.top) < 0.5 &&
  Math.abs(a.width - b.width) < 0.5 && Math.abs(a.height - b.height) < 0.5;

export function createDrops(doc) {
  const win = doc.defaultView;
  if (!win || !doc.body) return null;
  const drops = new Map(); // group element -> { el, at, item, filter, key }
  let next = 0;
  let frame = 0;
  let drag = null;
  let defs = null;

  const on = () => {
    const html = doc.documentElement;
    return html.getAttribute("data-liquid") === "liquid" && html.getAttribute("data-theme") !== "high-contrast";
  };

  function lensFor(state, w, h) {
    const key = `${w}x${h}`;
    if (state.key === key) return;
    if (!defs) {
      const svg = doc.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.setAttribute("aria-hidden", "true");
      svg.setAttribute("width", "0");
      svg.setAttribute("height", "0");
      svg.style.position = "absolute";
      defs = doc.createElementNS("http://www.w3.org/2000/svg", "defs");
      svg.appendChild(defs);
      doc.body.appendChild(svg);
    }
    const id = `lg-drop-${(next += 1)}`;
    const filter = makeLens(doc, id, w, h, Math.min(w, h) / 2, {
      bezel: Math.min(12, h * 0.34), shift: 10, split: 0.07, magnify: 0.09,
    });
    if (!filter) return;
    defs.appendChild(filter);
    state.filter?.remove();
    state.filter = filter;
    state.key = key;
    state.el.style.setProperty("--lg-lens", `url(#${id})`);
  }

  function put(state, rect) {
    const w = Math.round(rect.width);
    const h = Math.round(rect.height);
    Object.assign(state.el.style, {
      left: `${rect.left}px`, top: `${rect.top}px`, width: `${w}px`, height: `${h}px`,
    });
    state.at = rect;
    if (w > 8 && h > 8) lensFor(state, w, h);
  }

  function make() {
    const el = doc.createElement("div");
    el.className = "lg-drop";
    el.setAttribute("aria-hidden", "true");
    doc.body.appendChild(el);
    return { el, at: null, item: null, filter: null, key: "", run: null };
  }

  function travel(state, from, to, done) {
    put(state, to);
    state.run?.cancel();
    if (calm(doc) || !state.el.animate) {
      done?.();
      return;
    }
    state.el.classList.add("lifted");
    const run = state.el.animate(
      dropFrames(from, to).map((f) => ({
        offset: f.t,
        transform: `translate(${f.x.toFixed(2)}px, ${f.y.toFixed(2)}px) scale(${f.sx.toFixed(3)}, ${f.sy.toFixed(3)})`,
      })),
      { duration: DROP_MS * slowness(doc), easing: "linear" },
    );
    run.id = "lg-drop";
    state.run = run;
    run.onfinish = () => {
      if (!drag || drag.state !== state) state.el.classList.remove("lifted");
      done?.();
    };
  }

  function drop(group) {
    const state = drops.get(group);
    if (!state) return;
    state.item?.classList.remove("lg-has-drop");
    state.filter?.remove();
    state.el.remove();
    drops.delete(group);
  }

  /** Is the chosen tab really on show, or under a dialog or scrolled away? */
  function visible(item, rect) {
    if (rect.width < 8 || rect.height < 8) return false;
    const hit = doc.elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2);
    return Boolean(hit && (hit === item || item.contains(hit) || hit.contains(item)));
  }

  function refresh() {
    frame = 0;
    if (!on()) {
      for (const group of [...drops.keys()]) drop(group);
      return;
    }
    for (const spec of DROP_NAV) {
      const group = doc.querySelector(spec.group);
      if (!group) continue;
      const item = group.querySelector(spec.chosen);
      const rect = item && box(item.getBoundingClientRect());
      let state = drops.get(group);
      if (!item || !visible(item, rect)) {
        drop(group);
        continue;
      }
      if (!state) {
        state = make();
        drops.set(group, state);
      }
      if (drag?.state === state) continue;
      if (state.item !== item) {
        const from = state.at;
        state.item?.classList.remove("lg-has-drop");
        state.item = item;
        item.classList.add("lg-has-drop");
        if (from) travel(state, from, rect);
        else put(state, rect);
      } else if (!same(state.at, rect)) {
        put(state, rect);
      }
    }
    for (const group of [...drops.keys()]) if (!group.isConnected) drop(group);
  }

  function schedule() {
    if (!frame) frame = win.requestAnimationFrame(refresh);
  }

  /* A row of choices: a drop flies from the old choice to the new one. */
  const chosenIn = new WeakMap();
  function noteChoice(event) {
    if (!on()) return;
    const group = event.target?.closest?.(DROP_CHOICES.group);
    if (!group) return;
    const before = group.querySelector(DROP_CHOICES.chosen);
    if (before) chosenIn.set(group, box(before.getBoundingClientRect()));
  }
  function flyChoice(event) {
    const group = event.target?.closest?.(DROP_CHOICES.group);
    const from = group && chosenIn.get(group);
    if (!from || !on() || calm(doc)) return;
    win.setTimeout(() => {
      const item = group.querySelector(DROP_CHOICES.chosen);
      if (!item) return;
      const to = box(item.getBoundingClientRect());
      if (same(from, to)) return;
      chosenIn.delete(group);
      const state = make();
      travel(state, from, to, () => {
        state.filter?.remove();
        state.el.remove();
      });
    }, 30);
  }

  /* Hold and slide, on the tab groups only. */
  function down(event) {
    if (event.button !== 0 || !on() || calm(doc)) return;
    for (const spec of DROP_NAV) {
      const item = event.target?.closest?.(spec.item);
      const group = item?.closest(spec.group);
      const state = group && drops.get(group);
      if (!state || !state.at) continue;
      drag = { spec, group, state, x: event.clientX, y: event.clientY, moved: false, over: item };
      if (item === state.item) state.el.classList.add("lifted");
      return;
    }
  }
  function move(event) {
    if (!drag) return;
    if (!drag.moved && Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 8) return;
    drag.moved = true;
    const { state, group, spec } = drag;
    const bounds = group.getBoundingClientRect();
    const vertical = bounds.height > bounds.width;
    const w = state.at.width;
    const h = state.at.height;
    const clamp = (v, a, b) => Math.min(Math.max(v, a), Math.max(a, b));
    const rect = {
      left: vertical ? state.at.left : clamp(event.clientX - w / 2, bounds.left, bounds.right - w),
      top: vertical ? clamp(event.clientY - h / 2, bounds.top, bounds.bottom - h) : state.at.top,
      width: w,
      height: h,
    };
    state.run?.cancel();
    state.el.classList.add("lifted");
    put(state, rect);
    state.el.style.transform = "scale(1.14, 1.3)";
    const cx = rect.left + w / 2;
    const cy = rect.top + h / 2;
    const gap = (el) => {
      const r = el.getBoundingClientRect();
      return Math.hypot(r.left + r.width / 2 - cx, r.top + r.height / 2 - cy);
    };
    const items = [...group.querySelectorAll(spec.item)].filter((el) => el.getBoundingClientRect().width > 0);
    drag.over = items.sort((a, b) => gap(a) - gap(b))[0] ?? drag.over;
  }
  function up() {
    if (!drag) return;
    const { state, over, moved } = drag;
    drag = null;
    state.el.style.transform = "";
    state.el.classList.remove("lifted");
    if (moved && over) over.click();
    schedule();
  }

  doc.addEventListener("pointerdown", noteChoice, true);
  doc.addEventListener("keydown", noteChoice, true);
  doc.addEventListener("click", flyChoice);
  doc.addEventListener("pointerdown", down);
  doc.addEventListener("pointermove", move, { passive: true });
  doc.addEventListener("pointerup", up);
  doc.addEventListener("pointercancel", () => { drag && (drag.moved = false); up(); });
  doc.addEventListener("scroll", schedule, { capture: true, passive: true });
  win.addEventListener("resize", schedule);
  new win.MutationObserver((list) => {
    // The drops move themselves every frame of a drag; that is not news.
    if (list.every((m) => m.target.classList?.contains("lg-drop"))) return;
    schedule();
  }).observe(doc.documentElement, {
    subtree: true,
    childList: true,
    attributes: true,
    attributeFilter: ["aria-selected", "aria-pressed", "hidden", "open", "data-liquid", "data-theme"],
  });
  schedule();
  return { refresh: schedule };
}
