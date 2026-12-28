/**
 * Settings -> Search everywhere (2026-12-13; backend
 * jarvis_search_everywhere.py; src-tauri/src/search_everywhere.rs).
 *
 * Two Rust commands, Settings only:
 *  - get_search_everywhere: which of the four places (old chats, saved facts,
 *    files, notes) one "search everywhere for ..." looks in - a read;
 *  - set_search_everywhere {change: {source, on}}: ONE place on or off. At
 *    once, both directions, NO card and never held on a stale link: a switch
 *    only narrows or restores which of the owner's own places a private,
 *    screen-only search reads (the prompt coach's shape, written down so "no
 *    card" stays a decision).
 *
 * The rows are drawn from the PC's own `sources` list - its id, its label and
 * whether it is on - so this page names none of the four itself, and a place
 * the PC adds later appears without a change here. A PC without the route
 * gets MISSING, byte for byte Rust's `SEARCH_EVERYWHERE_MISSING`.
 *
 * The command names are written out at each call, so
 * tools/check_invoke_grants.py reads them at the call site.
 *
 * @module search-everywhere-settings
 */

import { announce } from "./jarvis-link.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const IN_WINDOW = typeof document !== "undefined";

export const MISSING =
  "Your PC's Atlas cannot show search everywhere yet - run apply-patches.ps1 on the PC.";

/** An answer with no row this page can draw, byte for byte Rust's UNREADABLE. */
const UNREADABLE =
  "Atlas answered, but not in a way this app can read. Update the backend by running apply-patches.ps1.";

function words(v) {
  return typeof v === "string" ? v : "";
}

/**
 * The PC's answer, read. Each row needs an id and a true/false `on`; a row
 * without them is dropped rather than drawn as a switch that says nothing.
 */
export function readSearchEverywhere(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  if (a.available === false) {
    return { available: false, why: words(a.why) || MISSING, sources: [] };
  }
  const sources = [];
  for (const r of Array.isArray(a.sources) ? a.sources : []) {
    const id = words(r && r.id).trim();
    if (!id || typeof (r && r.on) !== "boolean") continue;
    sources.push({ id, label: words(r.label).trim() || id, on: r.on });
  }
  return { available: true, sources, said: words(a.said) };
}

/** The line after a change: the PC's own sentence when it sent one. */
export function changedLine(out, source, on) {
  if (out && out.said) return out.said;
  const row = out && out.sources.find((s) => s.id === source);
  const name = row ? row.label : source;
  return on ? `${name}: included in search everywhere.` : `${name}: left out of search everywhere.`;
}

function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

let view = null;
let busy = "";

function els() {
  const $ = (id) => document.getElementById(id);
  return {
    section: $("search-everywhere"),
    state: $("se-state"),
    body: $("se-body"),
    rows: $("se-rows"),
    status: $("se-status"),
  };
}

function say(target, line, tone) {
  if (!target) return;
  target.textContent = line;
  if (tone) target.dataset.tone = tone;
  else delete target.dataset.tone;
}

function paint() {
  const pc = els();
  if (!pc.section || !view) return;
  if (!view.available || !view.sources.length) {
    say(pc.state, view.available ? UNREADABLE : view.why);
    pc.body.hidden = true;
    return;
  }
  pc.state.textContent = "";
  pc.body.hidden = false;
  pc.rows.replaceChildren();
  for (const src of view.sources) {
    const row = document.createElement("label");
    row.className = "toggle";
    const box = document.createElement("input");
    box.type = "checkbox";
    box.checked = src.on;
    box.disabled = busy === src.id;
    box.dataset.source = src.id;
    box.addEventListener("change", () => change(src.id, box.checked));
    const text = document.createElement("span");
    text.textContent = src.label;
    row.append(box, text);
    pc.rows.append(row);
  }
}

async function load() {
  const pc = els();
  if (!pc.section || !IS_TAURI) return;
  try {
    view = readSearchEverywhere(await TAURI.core.invoke("get_search_everywhere"));
  } catch (error) {
    say(pc.state, `Could not read it: ${problemWords(error)}`, "bad");
    return;
  }
  paint();
}

async function change(source, on) {
  const pc = els();
  if (busy || !pc.section) return;
  busy = source;
  paint();
  say(pc.status, "Sending…");
  try {
    const out = readSearchEverywhere(
      await TAURI.core.invoke("set_search_everywhere", { change: { source, on } }),
    );
    const said = changedLine(out, source, on);
    say(pc.status, said, "ok");
    announce(said);
    view = out;
  } catch (error) {
    // The PC did not take it: the switch goes back to what the PC last said.
    say(pc.status, problemWords(error), "bad");
    announce(pc.status.textContent, "assertive");
  } finally {
    busy = "";
  }
  await load();
}

if (IN_WINDOW) {
  load();
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) load();
  });
}

// "Find old chats by meaning" (2026-12-27), for Find anything's "Search my
// stuff". One switch, at once both ways; the PC's own words are shown.
async function meaningSwitch() {
  const row = document.getElementById("se-meaning-row");
  const status = document.getElementById("se-meaning-status");
  if (!row || !status || !IS_TAURI) return;
  const label = document.createElement("label");
  label.className = "toggle";
  label.hidden = true;
  const box = document.createElement("input");
  box.type = "checkbox";
  const words = document.createElement("span");
  words.textContent = "Find old chats by meaning. Atlas keeps locked fingerprints of your chats "
    + "on this PC for it; switching this off deletes them.";
  label.append(box, words);
  row.append(label);
  const show = (got) => {
    if (typeof got?.chats_by_meaning !== "boolean") return;
    label.hidden = false;
    box.checked = got.chats_by_meaning;
  };
  box.addEventListener("change", async () => {
    box.disabled = true;
    try {
      const got = await TAURI.core.invoke("set_chats_by_meaning", { on: box.checked });
      show(got);
      status.textContent = got?.said || "";
    } catch (error) {
      box.checked = !box.checked;
      status.textContent = String(error?.message || error);
    }
    box.disabled = false;
  });
  try {
    show(await TAURI.core.invoke("get_find_settings"));
  } catch {
    /* the card above already says when the PC cannot be read */
  }
}

if (IN_WINDOW) meaningSwitch();
