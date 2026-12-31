/**
 * Plays the chosen start-up animation once and closes its window. A click or
 * any key skips it. Nothing plays when it is Off, when Windows has animation
 * effects off, or when Atlas's Motion setting is Still.
 */
import { areaStill, readMotion, systemAsksStill } from "./motion.js";
import { readStartup, STARTUP_ART, STARTUP_MS } from "./startup-anim.js";

const win = window.__TAURI__?.window?.getCurrentWindow?.();
const close = () => win?.close().catch(() => {});

function theme() {
  try {
    const t = localStorage.getItem("jarvis.theme");
    if (["deep-space", "paper", "high-contrast"].includes(t)) {
      document.documentElement.setAttribute("data-theme", t);
    }
  } catch {
    /* no storage: the default theme */
  }
}

async function play() {
  const style = readStartup();
  if (style === "off" || areaStill(readMotion(), "pages", systemAsksStill())) return close();
  theme();
  const box = document.getElementById("splash");
  box.innerHTML = `<svg viewBox="0 0 200 200">${STARTUP_ART[style]}`
    + '<text class="wm" x="102" y="185" text-anchor="middle">ATLAS</text></svg>';
  box.style.setProperty("--t", `${STARTUP_MS}ms`);
  window.addEventListener("pointerdown", close);
  window.addEventListener("keydown", close);
  await win?.show();
  box.classList.add("go");
  setTimeout(close, STARTUP_MS);
}

play().catch(close);
