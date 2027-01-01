/**
 * Plays the chosen start-up animation once and closes its window. A click or
 * any key skips it. Nothing plays when it is Off, when Windows has animation
 * effects off, or when Atlas's Motion setting is Still.
 *
 * It only reads this computer's settings and shows, then closes, its own
 * window: nothing in Atlas waits for it or is asked anything by it.
 *
 * Everything is worked out from the clock, so it takes the same time at 60, 90
 * or 144 Hz. It draws at the screen's own rate, or at 60 a second when the
 * owner's "Animation frame rate" says so or the battery saver is on.
 */
import { areaStill, capsAt60, pace60, readMotion, systemAsksStill } from "./motion.js";
import {
  durationMs, nextColour, readColour, readSpeed, readStartup,
  RIBBON_LAYERS, ribbonAt, STARTUP_ART,
} from "./startup-anim.js";

const win = window.__TAURI__?.window?.getCurrentWindow?.();
const close = () => win?.close().catch(() => {});

function theme() {
  try {
    const t = localStorage.getItem("jarvis.theme");
    if (["deep-space", "paper", "high-contrast"].includes(t)) {
      document.documentElement.setAttribute("data-theme", t);
    }
    // The owner's own accent, as the other windows last worked it out.
    const kept = JSON.parse(localStorage.getItem("jarvis.splashAccent") || "null");
    if (kept && kept.theme === (t || "deep-space") && typeof kept.accent === "string") {
      document.documentElement.style.setProperty("--accent", kept.accent);
    }
  } catch {
    /* no storage: the default theme */
  }
}

/** Calls `draw(share)` once a frame until the whole time has passed. */
function run(ms, draw, done) {
  let start = null;
  let due = 0;
  const step = (now) => {
    start ??= now;
    const share = Math.min(1, (now - start) / ms);
    let paint = true;
    if (capsAt60(readMotion(), Boolean(window.__atlasEnergySaver))) {
      const pace = pace60(due, now);
      paint = pace.step;
      due = pace.due;
    }
    if (paint || share >= 1) draw(share);
    if (share < 1) requestAnimationFrame(step);
    else done();
  };
  requestAnimationFrame(step);
}

const load = async (name) => {
  const image = new Image();
  image.src = `startup/${name}.webp`;
  await image.decode();
  return image;
};

/** The Atlas icon: returns the function that paints it at a share of the whole. */
async function ribbon(box, colour) {
  const size = Math.round(220 * (window.devicePixelRatio || 1));
  const names = [...RIBBON_LAYERS.map((l) => l.name), "full"];
  // Scaled down once, from the 1241 pixel art, to what the screen shows.
  const art = await Promise.all(names.map(async (name) => createImageBitmap(await load(name), {
    resizeWidth: size, resizeHeight: size, resizeQuality: "high",
  })));
  box.innerHTML = '<canvas class="icon"></canvas><div class="word">ATLAS</div>';
  const canvas = box.firstElementChild;
  const word = box.lastElementChild;
  canvas.width = size;
  canvas.height = size;
  if (colour) canvas.style.setProperty("--h", `${colour.hue}deg`);
  const ctx = canvas.getContext("2d");
  const piece = new OffscreenCanvas(size, size);
  const cut = piece.getContext("2d");
  return (share) => {
    const at = ribbonAt(share);
    ctx.clearRect(0, 0, size, size);
    if (at.pieces) {
      RIBBON_LAYERS.forEach((layer, i) => {
        const p = at.wipes[i];
        if (p <= 0) return;
        // The sketch's soft edge: a CSS linear-gradient at this angle.
        const a = (layer.angle * Math.PI) / 180;
        const dx = Math.sin(a);
        const dy = -Math.cos(a);
        const half = (size * (Math.abs(dx) + Math.abs(dy))) / 2;
        const mask = cut.createLinearGradient(size / 2 - dx * half, size / 2 - dy * half,
          size / 2 + dx * half, size / 2 + dy * half);
        mask.addColorStop(Math.min(1, Math.max(0, p - 0.12)), "black");
        mask.addColorStop(Math.min(1, p), "transparent");
        cut.globalCompositeOperation = "copy";
        cut.drawImage(art[i], 0, 0);
        cut.globalCompositeOperation = "destination-in";
        cut.fillStyle = mask;
        cut.fillRect(0, 0, size, size);
        ctx.drawImage(piece, 0, 0);
      });
    }
    if (at.full > 0) {
      ctx.globalAlpha = at.full;
      ctx.drawImage(art[3], 0, 0);
      ctx.globalAlpha = 1;
    }
    canvas.style.transform = `scale(${at.scale})`;
    word.style.opacity = String(at.word);
    box.style.opacity = String(at.alpha);
  };
}

async function play() {
  const style = readStartup();
  if (style === "off" || areaStill(readMotion(), "pages", systemAsksStill())) return close();
  theme();
  const box = document.getElementById("splash");
  const ms = durationMs(readSpeed());
  const colour = readColour() === "change" ? nextColour() : null;
  window.addEventListener("pointerdown", close);
  window.addEventListener("keydown", close);
  let draw;
  if (style === "ribbon") {
    draw = await ribbon(box, colour);
  } else {
    if (colour) box.style.setProperty("--c", `var(${colour.token})`);
    box.innerHTML = `<svg viewBox="0 0 200 200">${STARTUP_ART[style]}`
      + '<text class="wm" x="102" y="185" text-anchor="middle">ATLAS</text></svg>';
    box.style.setProperty("--t", `${ms}ms`);
    box.classList.add("lines");
    // The drawings are CSS; the clock below moves them, so a 60 cap holds.
    const moving = document.getAnimations();
    moving.forEach((a) => a.pause());
    draw = (share) => moving.forEach((a) => { a.currentTime = share * ms; });
  }
  // Draw once half way, then the start: the graphics card gets everything it
  // needs before the clock runs, so the first frames do not stall.
  draw(0.6);
  draw(0);
  box.classList.add("on");
  // Not window.show(): that would take the keyboard from whatever the owner is
  // typing in. Rust sees this title and shows the window without activating it.
  document.title = "atlas-splash-show";
  requestAnimationFrame(() => requestAnimationFrame(() => run(ms, draw, close)));
}

play().catch(close);
