/**
 * Settings -> "Browser without a window" -> Ads and trackers (the owner's pick
 * of 2026-12-27, "Block, with a switch"; backend/jarvis_adblock.py).
 *
 * The same Rust command as the card above it (`browser_engine`), because the
 * PC answers both on one route:
 *  - read:        the setting and each website's own switch.
 *  - adblock_on / adblock_off: the whole blocker. At once, no card.
 *  - site:        one website (`block` true, false, or null to forget it).
 * Anything that stops blocking is held on a stale link. A website's name is
 * only ever set as text, never as markup.
 *
 * @module adblock
 */

import { currentLink, linkWords, onLink } from "./jarvis-link.js";
import { call } from "./invoke-budget.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

const el = {
  body: $("adblock-body"),
  detail: $("adblock-detail"),
  sw: $("adblock-switch"),
  swLabel: $("adblock-switch-label"),
  line: $("adblock-line"),
  sites: $("adblock-sites"),
  site: $("adblock-site"),
  add: $("adblock-add"),
  say: $("adblock-status"),
};

let view = null;
let busy = false;

function live() {
  return linkWords(currentLink()).canAct;
}

function say(text, tone) {
  el.say.textContent = text;
  if (tone) el.say.dataset.tone = tone;
  else delete el.say.dataset.tone;
}

function row(site) {
  const item = document.createElement("li");
  const off = site.block === false;
  const who = site.by === "atlas" ? `Atlas: ${site.why}` : "you";
  item.append(`${site.site}: ${off ? "not blocked" : "blocked"} (${who}) `);
  const flip = document.createElement("button");
  flip.type = "button";
  flip.className = "btn small";
  flip.textContent = off ? "Block here again" : "Turn off here";
  // Stopping blocking waits for a fresh link to the PC; blocking never does.
  flip.disabled = busy || (!off && !live());
  flip.addEventListener("click", () => send({ action: "site", site: site.site, block: off }));
  const forget = document.createElement("button");
  forget.type = "button";
  forget.className = "btn small";
  forget.textContent = "Remove from list";
  forget.disabled = busy;
  forget.addEventListener("click", () => send({ action: "site", site: site.site, block: null }));
  item.append(flip, " ", forget);
  return item;
}

function paint() {
  if (!view) return;
  el.detail.textContent = view.detail;
  el.swLabel.textContent = view.switch;
  el.sw.checked = view.on === true;
  el.sw.disabled = busy || (view.on === true && !live());
  el.line.textContent = view.line;
  el.sites.replaceChildren(...view.sites.map(row));
  el.add.disabled = busy || !live();
}

async function load() {
  if (!el.body || !IS_TAURI) return;
  try {
    const raw = await call("browser_engine", { action: "read" });
    const got = raw && raw.adblock;
    view = got && typeof got.on === "boolean" && Array.isArray(got.sites) ? got : null;
  } catch {
    view = null; // the card above already says why it could not be read
  }
  // A PC without the ad blocker yet: show nothing rather than a wrong switch.
  el.body.hidden = !view;
  paint();
}

async function send(args) {
  if (busy) return;
  busy = true;
  say("");
  paint();
  try {
    await call("browser_engine", args, "action");
  } catch (error) {
    say(String((error && error.message) || error), "warn");
  } finally {
    busy = false;
  }
  await load(); // the screen shows what the PC now has, not what was asked
}

if (el.body) {
  el.sw.addEventListener("change", (event) =>
    send({ action: event.target.checked ? "adblock_on" : "adblock_off" }),
  );
  el.add.addEventListener("click", () => {
    const site = el.site.value.trim();
    if (!site) return;
    el.site.value = "";
    send({ action: "site", site, block: false });
  });
  onLink(() => paint());
  load();
}
