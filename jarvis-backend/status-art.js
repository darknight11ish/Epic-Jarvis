/**
 * Six small status pictures (the owner, 2026-12-27: "Add all of these"):
 * a waiting hourglass, a done checkmark that draws itself, a paper plane for
 * sending, a shape that fills while something downloads, a padlock that opens
 * when a card is approved, and a moon with drifting stars for quiet hours.
 * Drawn here as plain SVG (status-art.css moves them), so there is no new
 * library and nothing fetched. The phone's copy is ui/parts/StatusArt.kt and
 * uses the same shapes.
 *
 * They sit under the Motion setting (motion.js): each one is a part of Custom,
 * on by default. Held still, a picture that stays on screen (hourglass, fill,
 * moon, check) is a still drawing; a one-off (plane, padlock) is not shown.
 *
 * DECORATION ONLY. Every picture is aria-hidden: the words beside it say the
 * same thing. Nothing here sends, approves or changes anything.
 */

import { areaStill, readMotion, scaledMs, systemAsksStill, faceRects, touchesFace } from "./motion.js";

const SVG_NS = "http://www.w3.org/2000/svg";

/** Which Motion area each picture belongs to. */
export const ART_AREA = Object.freeze({
  wait: "hourglass",
  done: "checkmark",
  send: "plane",
  fill: "fill",
  approve: "padlock",
  quiet: "moon",
});

/** Pictures that only make sense moving. */
export const ONE_SHOT = Object.freeze(["send", "approve"]);

/** How long a one-off stays on screen, in ms (status-art.css runs inside it). */
export const MOMENT_MS = 1400;

/** Whether the owner's Motion setting lets this picture move. */
export function artMoves(kind, motion = readMotion(), systemStill = systemAsksStill()) {
  return !areaStill(motion, ART_AREA[kind], systemStill);
}

/** 0..1, or null when the amount is not known (the fill then loops). */
export function fillLevel(fraction) {
  if (typeof fraction !== "number" || !Number.isFinite(fraction)) return null;
  return Math.min(1, Math.max(0, fraction));
}

/**
 * Whether `minutes` past midnight is inside the quiet window. Same rule as
 * notifications.rs `quiet_now` and the phone's PhoneQuiet.inside: the start
 * minute is quiet, the end minute is not, a window may cross midnight, and one
 * whose two ends match is empty.
 */
export function quietNow(on, start, end, minutes) {
  const at = (t) => {
    const m = /^(\d{1,2}):(\d{2})$/.exec(String(t ?? "").trim());
    if (!m || Number(m[1]) > 23 || Number(m[2]) > 59) return null;
    return Number(m[1]) * 60 + Number(m[2]);
  };
  const s = at(start);
  const e = at(end);
  if (on !== true || s === null || e === null || s === e) return false;
  return s < e ? minutes >= s && minutes < e : minutes >= s || minutes < e;
}

const PATHS = Object.freeze({
  wait: [
    ["path", "sa-line", "M6 2.5H18M6 21.5H18"],
    ["path", "sa-line", "M7 2.5V5.5C7 9 11 10.5 11 12S7 15 7 18.5V21.5"],
    ["path", "sa-line", "M17 2.5V5.5C17 9 13 10.5 13 12S17 15 17 18.5V21.5"],
    ["path", "sa-sand sa-sand-top", "M8.4 6.5H15.6L12 10.6Z"],
    ["path", "sa-sand sa-sand-low", "M8 20.2H16L12 15.6Z"],
    ["path", "sa-grain", "M12 11.6V19"],
  ],
  done: [
    ["path", "sa-ring", "M12 2.5A9.5 9.5 0 1 1 11.99 2.5Z"],
    ["path", "sa-tick", "M7.2 12.4L10.6 15.8L16.9 8.8"],
  ],
  send: [
    ["path", "sa-trail", "M1.5 20.5L5 18M3 22.5L7.5 20.5"],
    ["path", "sa-line sa-plane", "M3 10.5L21 3L14.5 21L11.2 13.8ZM11.2 13.8L21 3"],
  ],
  approve: [
    ["path", "sa-line sa-shackle", "M8 13.5V7.5A4 4 0 0 1 16 7.5V11"],
    ["path", "sa-line sa-body", "M6 11H18A1.5 1.5 0 0 1 19.5 12.5V20A1.5 1.5 0 0 1 18 21.5H6A1.5 1.5 0 0 1 4.5 20V12.5A1.5 1.5 0 0 1 6 11Z"],
    ["path", "sa-line", "M12 15V17.5"],
  ],
  quiet: [
    ["path", "sa-line sa-moon", "M13 3A9.2 9.2 0 1 0 21 15.5A7.4 7.4 0 0 1 13 3Z"],
    ["path", "sa-star sa-star-a", "M18.5 3.5L19.1 5.4L21 6L19.1 6.6L18.5 8.5L17.9 6.6L16 6L17.9 5.4Z"],
    ["path", "sa-star sa-star-b", "M21 9.5L21.4 10.6L22.5 11L21.4 11.4L21 12.5L20.6 11.4L19.5 11L20.6 10.6Z"],
    ["path", "sa-star sa-star-c", "M4.5 2L4.9 3.1L6 3.5L4.9 3.9L4.5 5L4.1 3.9L3 3.5L4.1 3.1Z"],
  ],
});

let clipCount = 0;

function el(doc, name, attrs) {
  const node = doc.createElementNS(SVG_NS, name);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
  return node;
}

/** Links status-art.css once, for a page that does not already. */
export function ensureStyles(doc = globalThis.document) {
  if (!doc?.head?.querySelector) return;
  if (doc.head.querySelector('link[href$="status-art.css"]')) return;
  const link = doc.createElement("link");
  link.rel = "stylesheet";
  link.href = "status-art.css";
  doc.head.append(link);
}

/**
 * One picture, as an <svg>. `size` in px. For "fill", set the amount with
 * `setFill`.
 */
export function statusArt(kind, { size = 16, doc = globalThis.document } = {}) {
  ensureStyles(doc);
  const svg = el(doc, "svg", {
    viewBox: "0 0 24 24", width: String(size), height: String(size),
    class: `sa sa-${kind}`, "aria-hidden": "true", focusable: "false",
  });
  if (kind === "fill") {
    const id = `sa-clip-${++clipCount}`;
    const clip = el(doc, "clipPath", { id });
    clip.append(el(doc, "circle", { cx: "12", cy: "12", r: "8.6" }));
    const inside = el(doc, "g", { "clip-path": `url(#${id})` });
    const rise = el(doc, "g", { class: "sa-rise" });
    rise.append(el(doc, "path", {
      class: "sa-water",
      d: "M-9 3Q-4.5 1 0 3T9 3T18 3T27 3T36 3T45 3V30H-9Z",
    }));
    inside.append(rise);
    svg.append(clip, inside, el(doc, "circle", { class: "sa-line", cx: "12", cy: "12", r: "9.5" }));
    setFill(svg, null);
    return svg;
  }
  for (const [name, cls, d] of PATHS[kind] ?? []) {
    svg.append(el(doc, name, { class: cls, d, pathLength: "100" }));
  }
  return svg;
}

/** How full the "fill" picture is, 0..1. Null loops it: the amount is unknown. */
export function setFill(svg, fraction) {
  if (!svg?.setAttribute) return;
  const level = fillLevel(fraction);
  svg.classList.toggle("sa-unknown", level === null);
  // The water's top sits 3 units down in its path: full lifts it to y=2.5,
  // empty drops it below the circle.
  const y = 19 - (level ?? 0.5) * 19.5;
  svg.querySelector(".sa-rise")?.style.setProperty("--sa-y", `${y}px`);
}

/**
 * Plays a one-off picture over the window and takes it away again. Does
 * nothing when that picture is held still, or with no page to draw on.
 */
export function playMoment(kind, {
  doc = globalThis.document, motion, systemStill, wait = globalThis.setTimeout,
} = {}) {
  if (!ONE_SHOT.includes(kind) || !doc?.body?.append || !doc.createElementNS) return false;
  if (!artMoves(kind, motion ?? readMotion(), systemStill ?? systemAsksStill())) return false;
  if (doc.querySelector(`.sa-moment-${kind}`)) return false;
  const box = doc.createElement("div");
  box.className = `sa-moment sa-moment-${kind}`;
  box.setAttribute("aria-hidden", "true");
  box.append(statusArt(kind, { size: 56, doc }));
  doc.body.append(box);
  // Never on or over a face (the owner, 2026-12-30).
  if (box.getBoundingClientRect && touchesFace(box.getBoundingClientRect(), faceRects(doc))) {
    box.remove();
    return false;
  }
  wait(() => box.remove(), scaledMs(MOMENT_MS));
  return true;
}

/**
 * The status dot beside an answer's status line: an hourglass while it waits
 * (a card, or the model waking up), a checkmark drawing itself when it is
 * done, and the page's own dot otherwise. It only watches what the page
 * already shows. `waits` are the status words that mean waiting.
 */
export function followStatus({ root, dot, words, waits, win = globalThis.window }) {
  if (!root || !dot || !words || !win?.MutationObserver) return () => {};
  const doc = dot.ownerDocument;
  let shown = "";
  const paint = () => {
    const state = root.dataset.state;
    const waiting = state === "approval" ||
      (state === "streaming" && waits.includes(words.textContent));
    const kind = waiting ? "wait" : state === "done" ? "done" : "";
    if (kind === shown) return;
    shown = kind;
    if (!kind) {
      dot.replaceChildren();
      dot.removeAttribute("data-sa");
      return;
    }
    dot.setAttribute("data-sa", kind);
    dot.replaceChildren(statusArt(kind, { size: 16, doc }));
  };
  const observer = new win.MutationObserver(paint);
  observer.observe(root, { attributes: true, attributeFilter: ["data-state"] });
  observer.observe(words, { childList: true, characterData: true, subtree: true });
  paint();
  return () => observer.disconnect();
}
