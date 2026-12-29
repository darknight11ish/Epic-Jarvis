/**
 * Settings -> "Free up space" (the owner approved the mock-up on 2026-12-29).
 *
 * Rust commands (src-tauri/src/storage.rs), Settings only:
 *  - get_storage_plan: a dry run cut to a count and size per category.
 *  - clear_storage(categories): only the ticked ones; the PC raises ONE
 *    approval card listing every file. Held on a stale link.
 *
 * Nothing is read until the card is scrolled into view, and nothing is ever
 * cleared without the card.
 *
 * @module free-space-settings
 */

import { onLink, onQueue, currentLink, linkWords } from "./jarvis-link.js";
import { ROWS, NEVER, AFTER, rowSize, picked, answerWords } from "./free-space-rules.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

const STALE = "The connection to Atlas is catching up, so nothing can be sent until it does.";

const el = {
  section: $("free-space"),
  state: $("fs-state"),
  safe: $("fs-safe"),
  other: $("fs-other"),
  never: $("fs-never"),
  after: $("fs-after"),
  go: $("fs-go"),
  again: $("fs-again"),
  status: $("fs-status"),
};

const ticked = new Set(ROWS.filter((row) => row.on).map((row) => row.key));
let rows = null;
let busy = false;
let started = false;

function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Could not ask Atlas. Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

function say(text, tone) {
  el.status.textContent = text;
  if (tone) el.status.dataset.tone = tone;
  else delete el.status.dataset.tone;
}

function live() {
  return linkWords(currentLink()).canAct;
}

function line(row) {
  const label = document.createElement("label");
  label.className = "toggle";
  const box = document.createElement("input");
  box.type = "checkbox";
  box.checked = ticked.has(row.key);
  box.dataset.key = row.key;
  box.addEventListener("change", () => {
    if (box.checked) ticked.add(row.key);
    else ticked.delete(row.key);
    paintButton();
  });
  const words = document.createElement("span");
  words.textContent = row.title;
  const detail = document.createElement("span");
  detail.className = "toggle-detail";
  detail.textContent = `${row.detail} ${rowSize(rows, row.key)}`.trim();
  words.append(detail);
  label.append(box, words);
  return label;
}

function paintButton() {
  el.go.disabled = busy || !rows || ticked.size === 0 || !live();
  el.again.disabled = busy;
}

function paint() {
  el.safe.replaceChildren(...ROWS.filter((r) => r.safe).map(line));
  el.other.replaceChildren(...ROWS.filter((r) => !r.safe).map(line));
  el.never.textContent = NEVER;
  el.after.textContent = AFTER;
  paintButton();
}

async function load() {
  if (!IS_TAURI) return;
  busy = true;
  el.state.hidden = false;
  el.state.textContent = "Looking at what can be cleared…";
  paint();
  try {
    const out = await TAURI.core.invoke("get_storage_plan");
    if (out && out.available === false) {
      rows = null;
      el.state.textContent = out.why;
    } else {
      rows = out && out.rows;
      el.state.hidden = true;
    }
  } catch (error) {
    rows = null;
    el.state.textContent = problemWords(error);
  } finally {
    busy = false;
    paint();
  }
}

async function clearTicked() {
  if (!live()) {
    say(STALE, "bad");
    return;
  }
  const categories = picked(ticked);
  if (!categories.length) {
    say("Tick at least one thing to clear.", "bad");
    return;
  }
  busy = true;
  say("Asking Atlas…");
  paintButton();
  try {
    const out = await TAURI.core.invoke("clear_storage", { categories });
    say(answerWords(out), "ok");
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
    paintButton();
  }
}

if (el.section) {
  paint();
  el.go.addEventListener("click", clearTicked);
  el.again.addEventListener("click", () => {
    say("");
    load();
  });
  const start = () => {
    if (started) return;
    started = true;
    load();
  };
  if (typeof IntersectionObserver === "function") {
    const watch = new IntersectionObserver((seen) => {
      if (seen.some((s) => s.isIntersecting)) {
        watch.disconnect();
        start();
      }
    });
    watch.observe(el.section);
  } else {
    start();
  }
  onLink(paintButton);
  // A card answered: the sizes may have changed. Only once the owner has looked.
  let waitingCards = null;
  onQueue((queue) => {
    const now = Number(queue && queue.count) || 0;
    if (started && !busy && waitingCards !== null && now < waitingCards) {
      say("");
      load();
    }
    waitingCards = now;
  });
}
