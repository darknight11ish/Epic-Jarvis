/**
 * The face outside its box, in the main window (the owner, 2026-12-22: "I
 * don't want the face models to be locked into a strict small square"; "a pet
 * that wraps itself around the send button").
 *
 *  - startSendPet: a small flat copy of the face curls round Send while there
 *    is something to send ("Pet round the Send button");
 *  - startRoaming: the real face leaves its spot. "Leaves when it helps": it
 *    walks to a card the window is pointing out ("Brings things to you") and
 *    back. "Roams freely": now and then it also sits on the edge of a card.
 *
 * It is only ever a picture on top: nothing here can be pressed, it never
 * presses anything, takes no clicks and says nothing to a screen reader. It
 * goes straight home - and the pet goes away - for an approval, an error, a
 * serious moment or a lost link; "Keep still", reduced motion and "Stays put"
 * keep it there. Every switch is the PC's (backend/jarvis_face_extras.py).
 *
 * @module face-life
 */

import "./face-scene.js";
import { loadAnimal } from "./animal-shared.js";

const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
const shared = () => loadAnimal() || {};
/** Each face's flat colours; the owner's own character has the ones it was built with (jarvis_face_made's `flat`). */
const FUR = () => {
  const S = globalThis.JarvisScene, x = shared().extras;
  if (S && x && x.made && x.made.flat) S.FUR.made = x.made.flat;
  return S ? S.FUR : {};
};
const SVG = "http://www.w3.org/2000/svg";

/** An option's value now; null until the PC has said. */
export function extra(id, values = shared()) {
  return values.extras && values.extras.v ? values.extras.v[id] : null;
}

/** May the face leave its spot? `why`: "point" (a card to show) or "stroll". */
export function mayRoam(why, { state = "idle", serious = false, offline = false, still = false, reduced = false, roam = null, moveUi = null } = {}) {
  if (serious || offline || still || reduced || state === "approval" || state === "error" || state === "standby") return false;
  if (why === "point") return moveUi === true && (roam === "helps" || roam === "often");
  return roam === "often" && state === "idle";
}

/**
 * The pet. `face()` is the face worn, `quiet()` true when it must not show.
 * Drawn about twelve times a second, and only while it is there.
 */
export function startSendPet({ button, input, face, quiet }) {
  const box = document.createElement("div"), svg = document.createElementNS(SVG, "svg");
  box.className = "send-pet"; box.setAttribute("aria-hidden", "true"); box.hidden = true;
  box.append(svg); button.parentElement.append(box);
  if (getComputedStyle(button.parentElement).position === "static") button.parentElement.style.position = "relative";
  let timer = null, typed = performance.now(), sent = -1e9;
  const now = () => performance.now();
  const wanted = () => {
    const v = shared();
    return extra("send_pet", v) === true && FUR()[face()] && !quiet() && button.offsetParent !== null
      && (input.value.trim() !== "" || now() - sent < 1400);
  };
  function draw() {
    if (!wanted()) { box.hidden = true; clearInterval(timer); timer = null; return; }
    const w = button.offsetWidth, h = button.offsetHeight, held = shared().still === true || calm(), t = held ? 0 : now() / 1000;
    const p = (now() - sent) / 700, push = !held && p >= 0 && p < 1 ? Math.sin(p * Math.PI) : 0, rest = (now() - typed) / 1000;
    Object.assign(box.style, { left: button.offsetLeft - 20 + "px", top: button.offsetTop - 34 + "px", width: w + 40 + "px", height: h + 44 + "px" });
    svg.setAttribute("viewBox", `-20 -34 ${w + 40} ${h + 44}`);
    const sleep = held ? 0 : Math.max(0, Math.min(1, (rest - 25) / 2));
    svg.innerHTML = globalThis.JarvisScene.hug(face(), w, h, Math.min(12, h / 2, parseFloat(getComputedStyle(button).borderTopLeftRadius) || 0) || 6,
      { t, push, sleep, lx: rest < 3 ? -0.9 : 0, ly: rest < 3 ? 0.3 : 0, eye: sleep > 0.6 ? 0 : !held && t % 4.4 < 0.13 ? 0.1 : 1, happy: push > 0.2 });
    box.hidden = false;
  }
  const wake = () => { typed = now(); if (!timer && wanted()) timer = setInterval(draw, 83); if (timer) draw(); };
  input.addEventListener("input", wake);
  input.addEventListener("focus", wake);
  button.addEventListener("click", () => { sent = now(); wake(); });
  input.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && input.value.trim()) { sent = now(); wake(); } });
  return { wake };
}

const ease = (k) => k * k * (3 - 2 * k);

/**
 * The face's own frame, let out. `now()` answers {state, serious, offline};
 * `post(roaming)` tells the frame to drop the place behind it. `perches()` is
 * the list of cards it may sit on when it roams freely.
 *
 * It goes in the browser's top layer (a manual popover), so nothing it passes
 * can cut it off, and an empty box holds its spot in the page.
 */
export function startRoaming({ frame, now, post, perches }) {
  if (typeof frame.showPopover !== "function") return { point() {}, home() {}, out: () => false };
  let out = false, gap = null, at = null, run = 0, idleAt = performance.now();
  const may = (why) => {
    const v = shared();
    return mayRoam(why, { ...now(), still: v.still === true, reduced: calm(), roam: extra("roam", v), moveUi: extra("move_ui", v) });
  };
  const place = (r) => { at = r; Object.assign(frame.style, { left: r.x + "px", top: r.y + "px", width: r.s + "px", height: r.s + "px" }); };
  function leave() {
    const r = frame.getBoundingClientRect();
    if (r.width < 40) return false;   // folded away: there is nothing to let out
    gap = document.createElement("div");
    gap.className = "face-gap"; Object.assign(gap.style, { width: r.width + "px", height: r.height + "px" });
    frame.before(gap);
    frame.setAttribute("popover", "manual"); frame.classList.add("face-out"); frame.showPopover();
    place({ x: r.left, y: r.top, s: r.width }); out = true; post(true);
    return true;
  }
  function back() {
    out = false; run++;
    if (frame.matches(":popover-open")) frame.hidePopover();
    frame.removeAttribute("popover"); frame.classList.remove("face-out");
    for (const k of ["left", "top", "width", "height"]) frame.style[k] = "";
    if (gap) gap.remove();
    gap = null; idleAt = performance.now(); post(false);
  }
  /** Walk to {x, y, s} over about a second, on a small arc. False if called off. */
  function walk(to, mine) {
    const from = at, far = Math.hypot(to.x - from.x, to.y - from.y), ms = Math.max(450, Math.min(1500, far * 1.7)), t0 = performance.now();
    return new Promise((done) => {
      const step = (t) => {
        if (run !== mine) return done(false);
        const k = Math.max(0, Math.min(1, (t - t0) / ms)), e = ease(k), mix = (a, b) => a + (b - a) * e;
        place({ x: mix(from.x, to.x), y: mix(from.y, to.y) - Math.min(60, far * 0.15) * Math.sin(Math.PI * k), s: mix(from.s, to.s) });
        if (k < 1) requestAnimationFrame(step); else done(true);
      };
      requestAnimationFrame(step);
    });
  }
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  /** Sitting on the top edge of `card`, near its right end, never off screen. */
  function seat(card) {
    const r = card.getBoundingClientRect(), s = Math.max(96, Math.min(150, r.width * 0.45));
    if (r.width < 60 || r.height < 24 || r.bottom < 0 || r.top > innerHeight) return null;
    const into = (n, most) => Math.max(4, Math.min(most - s - 4, n));
    // No room above it: beside it instead, on whichever side has some.
    if (r.top < s * 0.86) {
      const left = r.left > innerWidth - r.right;
      if (left ? r.left > s * 0.7 : innerWidth - r.right > s * 0.7)
        return { x: into(left ? r.left - s * 0.92 : r.right - s * 0.08, innerWidth), y: into(r.top + Math.min(0, (r.height - s) / 2), innerHeight), s };
    }
    return { x: into(r.right - s * 0.95, innerWidth), y: into(r.top - s * 0.86, innerHeight), s };
  }
  async function visit(card, why, stay) {
    const to = may(why) && card && seat(card);
    if (!to || (!out && !leave())) return;
    const mine = ++run;
    if (why === "point") card.classList.add("face-brings");
    try { if (await walk(to, mine)) await wait(stay); } finally { card.classList.remove("face-brings"); }
    if (run === mine) await home();
  }
  async function home() {
    if (!out) return;
    const mine = ++run, r = gap && gap.getBoundingClientRect();
    if (r && r.width > 40 && await walk({ x: r.left, y: r.top, s: r.width }, mine) === false) return;
    back();
  }
  // Anything serious, or its spot folding away: home at once, no walk.
  setInterval(() => {
    if (out && (!may("point") && !may("stroll") || !gap || !gap.isConnected || gap.offsetParent === null)) back();
    else if (!out && document.visibilityState === "visible" && performance.now() - idleAt > 50000 && may("stroll")) {
      idleAt = performance.now() + 25000 * Math.random();
      const list = perches().filter((c) => c && c.offsetParent !== null && seat(c));
      if (list.length) visit(list[Math.floor(Math.random() * list.length)], "stroll", 9000);
    }
  }, 400);
  window.addEventListener("resize", () => { if (out) back(); });
  return { point: (card) => visit(card, "point", 2600), home, out: () => out };
}
