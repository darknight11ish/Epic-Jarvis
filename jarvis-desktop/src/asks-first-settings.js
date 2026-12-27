/**
 * Settings -> "What asks first" (the owner's decisions of 2026-09-26, after
 * the approvals audit; JARVIS-API.md section 32; backend jarvis_asks_first.py,
 * asks-first.patch).
 *
 * Three Rust commands (src-tauri/src/asks_first.rs), Settings only:
 *  - get_asks_first: every action and whether it asks first, in the PC's
 *    words, grouped. A read.
 *  - set_asks_first {action, ask}: "Ask me first" on ONE action of the short
 *    safe list. ON (stricter) is immediate and never held. OFF (looser) is
 *    one approval card on the PC that needs Windows Hello, held on a stale
 *    link here (greyed) and in Rust. Rust refuses any other action, and so
 *    does the PC.
 *  - set_lights_without_card {enabled}: ON is one approval card (held on a
 *    stale link), OFF at once.
 *  - set_browser_trust {mode}: "Reading a website you named" (2026-12-12).
 *    "ask" at once, never held; "app" or "file" one card plus Windows Hello
 *    on the PC, held on a stale link.
 *  - set_app_notes {mode | forget}: "Notes Atlas keeps about your apps" (2026-12-13).
 *    "offer"/"off" and Forget at once; "auto" one card plus Windows Hello on
 *    the PC, held on a stale link.
 *
 * The phone's Mind shows the same page (AsksFirstPlate.kt) in the same words
 * (net/AsksFirst.kt), with stricter switches only: loosening is the PC's.
 *
 * @module asks-first-settings
 */

import { announce, currentLink, linkWords, onEvent, onLink, onQueue } from "./jarvis-link.js";
import {
  APP_NOTES_FORGET_ASK,
  appNotesView,
  GITHUB_MODE,
  GITHUB_MODE_TITLE,
  LIGHTS_DETAIL,
  LIGHTS_LABEL,
  LOCKDOWN_ACTION,
  LOCKDOWN_DETAIL,
  LOCKDOWN_LABEL,
  browserView,
  levelView,
  lockdownView,
  offlineView,
  OFFLINE_ACTION,
  lightsView,
  pickedToolsView,
  readAsksFirst,
  rowLine,
  STALE,
  SWITCH_LABEL,
  switchView,
  TOOLS_DETAIL,
  TOOLS_ELSEWHERE_LABEL,
  TOOLS_LABEL,
  extraToolView,
  extraToolsView,
  githubGroupRow,
  githubGroupSwitchView,
  githubModeRow,
  githubModeSwitchView,
  notSwitchableView,
  toolGroupsView,
  toolSwitchView,
  vaultSwitchView,
} from "./asks-first.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

const el = {
  section: $("asks-first"),
  state: $("af-state"),
  body: $("af-body"),
  groups: $("af-groups"),
  tools: $("af-tools"),
  lockdown: $("af-lockdown"),
  offline: $("af-offline"),
  level: $("af-level"),
  browser: $("af-browser"),
  appNotes: $("af-app-notes"),
  status: $("af-status"),
};

let view = null;
let busy = false;
/** The tool rows ticked for "turn several on with one card"; kept across repaints. */
const picked = new Set();

function node(tag, className, text) {
  const n = document.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined) n.textContent = text;
  return n;
}

function live() {
  return linkWords(currentLink()).canAct;
}

/** An error in words, never a bridge error or JSON. */
function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Could not ask Atlas. Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

function say(text, tone) {
  if (!el.status) return;
  el.status.textContent = text;
  if (tone) el.status.dataset.tone = tone;
  else delete el.status.dataset.tone;
}

function toggle(id, label, detail, checked, disabled, onChange) {
  const wrap = node("label", "toggle");
  const box = node("input");
  box.type = "checkbox";
  box.id = id;
  box.checked = checked;
  box.disabled = disabled;
  box.addEventListener("change", (e) => onChange(e.target.checked, e.target));
  const words = node("span", "", label);
  if (detail) words.append(node("span", "toggle-detail", detail));
  wrap.append(box, words);
  return wrap;
}

function paintRow(row) {
  const li = node("li", "sc-gpu");
  li.dataset.asks = row.id;
  li.append(node("span", "sc-gpu-name", rowLine(row)));
  if (row.note) li.append(node("span", "sc-gpu-role", row.note));
  const sw = switchView(row, view, live());
  if (sw) {
    li.append(toggle(`af-${row.action}`, SWITCH_LABEL, "", sw.checked, busy || sw.disabled,
      (want, box) => change(row, want, box)));
    for (const line of sw.lines) li.append(node("span", "sc-gpu-role", line));
  }
  if (row.lights) {
    const lv = lightsView(view.lights, live());
    if (lv.show) {
      const t = toggle("af-lights", LIGHTS_LABEL, LIGHTS_DETAIL, lv.checked,
        busy || !lv.canChange, (want, box) => changeLights(want, box));
      if (!lv.canChange) t.title = STALE;
      li.append(t);
      for (const line of lv.lines) li.append(node("span", "sc-gpu-role", line));
    }
  }
  return li;
}

function paint() {
  if (!el.section || !view) return;
  if (!view.available) {
    el.state.textContent = view.why;
    el.body.hidden = true;
    return;
  }
  el.state.textContent = "";
  el.body.hidden = false;
  paintLevel();
  paintOffline();
  paintLockdown();
  paintBrowser();
  paintAppNotes();
  el.groups.replaceChildren(...view.groups.map((g) => {
    const box = node("div", "af-group");
    box.append(node("h3", "subhead", g.title));
    const ul = node("ul", "sc-cards");
    ul.append(...g.rows.map(paintRow));
    box.append(ul);
    return box;
  }));
  paintTools();
}

/**
 * "Let the AI use this": every one-tool switch the PC offers (all of them
 * since 2026-11-04), grouped, plus the vault organizer's own separate row,
 * plus the plain note naming the few tools whose own switch decides them. One
 * switch per row; phone read-only because can_enable is false there.
 */
function paintTools() {
  if (!el.tools) return;
  const tools = view.tools;
  if (!tools || !tools.items.length) {
    el.tools.replaceChildren();
    return;
  }
  const parts = [node("h3", "subhead", TOOLS_LABEL),
    node("p", "note", tools.detail || TOOLS_DETAIL)];
  // Q7 (2026-11-06): "New — currently off", at the TOP of the tools card. The
  // PC computes the list (tools enabled in the shipped template or added in
  // this build, and absent from the owner's own [tools].enabled); this draws
  // it as one subtle pill and nothing else. It is a signpost, not a control:
  // every tool named here has its switch below, and turning one on is still
  // its own approval card plus Windows Hello. Nothing pops up, and there is no
  // startup notification - the owner's ruling says this stays inside Settings.
  if (tools.newOff && tools.newOff.items.length) {
    const line = node("p", "af-new-off");
    line.title = tools.newOff.why || "";
    line.append(node("span", "af-new-off-pill", tools.newOff.label));
    line.append(node("span", "af-new-off-names",
      tools.newOff.items.map((i) => i.title || i.id).join(", ")));
    parts.push(line);
  }
  // SEVERAL TOOLS, ONE CARD (2026-12-01): a tick box on every OFF row, and
  // this one button. The PC raises ONE card naming every ticked tool.
  const pv = pickedToolsView(tools, picked, live());
  if (tools.canEnable) {
    const bar = node("p", "af-pick-many");
    const btn = node("button", "af-pick-many-go", pv.label);
    btn.type = "button";
    btn.disabled = busy || pv.disabled;
    btn.addEventListener("click", () => changeTools(pv.ids));
    bar.append(btn, node("span", "note", pv.line));
    parts.push(bar);
  }
  // FULL GITHUB MODE (2026-11-25): ONE row, drawn right under the master group
  // switch it sits beside, in the same group. A PC older than it sends no
  // `github_mode` object and the row is simply not drawn - no default, no
  // invented "off". A PC that sends the mode but no group object still gets its
  // row, at the top of the first group, so it is never silently lost.
  const scenes = toolGroupsView(tools);
  const groupSwitch = githubGroupRow(tools);
  const modeSwitch = githubModeRow(tools);
  const firstTitle = (scenes[0] || {}).title || "";
  let modeDrawn = false;
  for (const group of scenes) {
    const box = node("div", "af-group");
    box.append(node("h4", "subhead", group.title));
    const ul = node("ul", "sc-cards");
    // The master GitHub group switch (2026-11-10): ONE row that offers/removes
    // the ten GitHub tools together, drawn at the TOP of its own group. It is
    // not a tool item - the PC sends it as a separate object - so the per-tool
    // rows below it are untouched.
    const gg = groupSwitch;
    if (gg && (!gg.group || gg.group === group.title)) {
      const li = node("li", "sc-gpu");
      li.dataset.tool = gg.id;
      li.append(node("span", "sc-gpu-name", gg.title));
      const gv = githubGroupSwitchView(gg, tools, live());
      if (gv) {
        li.append(toggle("af-github-group", TOOLS_LABEL, "", gv.checked,
          busy || gv.disabled, (want, box2) => changeTool(gg.id, want, box2)));
        for (const line of gv.lines) li.append(node("span", "sc-gpu-role", line));
      }
      ul.append(li);
    }
    const modeHere = modeSwitch && !modeDrawn &&
      (groupSwitch ? (!groupSwitch.group || groupSwitch.group === group.title)
        : group.title === firstTitle);
    if (modeHere) {
      const li = node("li", "sc-gpu");
      li.dataset.tool = GITHUB_MODE;
      li.append(node("span", "sc-gpu-name", GITHUB_MODE_TITLE));
      const mv = githubModeSwitchView(modeSwitch, tools, live());
      if (mv) {
        li.append(toggle("af-github-mode", TOOLS_LABEL, "", mv.checked,
          busy || mv.disabled, (want, box2) => changeTool(GITHUB_MODE, want, box2)));
        for (const line of mv.lines) li.append(node("span", "sc-gpu-role", line));
      }
      ul.append(li);
      modeDrawn = true;
    }
    for (const item of group.items) {
      const li = node("li", "sc-gpu");
      li.dataset.tool = item.id;
      li.append(node("span", "sc-gpu-name", item.title));
      const tv = toolSwitchView(item, tools, live());
      if (tv) {
        li.append(toggle(`af-tool-${item.id}`, TOOLS_LABEL, "", tv.checked,
          busy || tv.disabled, (want, box2) => changeTool(item.id, want, box2)));
        for (const line of tv.lines) li.append(node("span", "sc-gpu-role", line));
      }
      if (tools.canEnable && !item.on && !item.waiting) li.append(pickBox(item));
      ul.append(li);
    }
    box.append(ul);
    parts.push(box);
  }
  if (tools.vault) {
    const li = node("li", "sc-gpu");
    li.dataset.tool = tools.vault.id;
    li.append(node("span", "sc-gpu-name", tools.vault.title));
    const vv = vaultSwitchView(tools.vault, live());
    if (vv) {
      li.append(toggle("af-vault-organizer", TOOLS_LABEL, "", vv.checked,
        busy || vv.disabled, (want, box2) => changeVault(want, box2)));
      for (const line of vv.lines) li.append(node("span", "sc-gpu-role", line));
    }
    const ul = node("ul", "sc-cards");
    ul.append(li);
    parts.push(node("h4", "subhead", "Its own switch"), ul);
  }
  // D4 (2026-11-04): every tool that is ON, including ones the settings file
  // switched on that this page has no switch row for. Each is an OFF switch
  // only; the PC's own "why" says so under the row.
  const elsewhere = extraToolsView(tools);
  if (elsewhere.length) {
    const box = node("div", "af-group");
    box.append(node("h4", "subhead", TOOLS_ELSEWHERE_LABEL));
    const ul = node("ul", "sc-cards");
    for (const item of elsewhere) {
      const li = node("li", "sc-gpu");
      li.dataset.tool = item.id;
      li.append(node("span", "sc-gpu-name", item.title));
      const tv = extraToolView(item);
      if (tv) {
        li.append(toggle(`af-tool-${item.id}`, TOOLS_LABEL, "", tv.checked,
          busy || tv.disabled, (want, box2) => changeTool(item.id, want, box2)));
        for (const line of tv.lines) li.append(node("span", "sc-gpu-role", line));
      }
      ul.append(li);
    }
    box.append(ul);
    parts.push(box);
  }
  const note = notSwitchableView(tools);
  if (note) parts.push(node("p", "note", note));
  el.tools.replaceChildren(...parts);
}

/**
 * Lockdown, at the top of the page (2026-09-28): what it is, whether it is
 * on, and ONE button - on at once, or (on the PC) off through one card that
 * needs Windows Hello.
 */
function paintLockdown() {
  if (!el.lockdown) return;
  const lv = lockdownView(view.lockdown, live());
  el.lockdown.hidden = !lv.show;
  if (!lv.show) {
    el.lockdown.replaceChildren();
    return;
  }
  el.lockdown.dataset.on = lv.on ? "true" : "false";
  const head = node("h3", "subhead", LOCKDOWN_LABEL);
  const detail = node("p", "note", LOCKDOWN_DETAIL);
  const lines = lv.lines.map((l, i) => node(i === 0 ? "strong" : "span",
    i === 0 ? "af-lockdown-state" : "sc-gpu-role", l));
  const parts = [head, detail, ...lines];
  if (lv.button) {
    const b = node("button", "btn small", lv.button.label);
    b.type = "button";
    b.id = "af-lockdown-button";
    b.disabled = busy || lv.button.disabled;
    b.addEventListener("click", () => changeLockdown(lv.button.ask));
    parts.push(b);
  }
  el.lockdown.replaceChildren(...parts);
}

/** Offline mode, above Lockdown: what it is, whether it is on, one button. */
function paintOffline() {
  if (!el.offline) return;
  const ov = offlineView(view.offline, live());
  el.offline.hidden = !ov.show;
  if (!ov.show) {
    el.offline.replaceChildren();
    return;
  }
  el.offline.dataset.on = ov.on ? "true" : "false";
  const parts = [node("h3", "subhead", view.offline.label), node("p", "note", view.offline.detail),
    ...ov.lines.map((l, i) => node(i === 0 ? "strong" : "span",
      i === 0 ? "af-lockdown-state" : "sc-gpu-role", l))];
  if (ov.button) {
    const b = node("button", "btn small", ov.button.label);
    b.type = "button";
    b.id = "af-offline-button";
    b.disabled = busy || ov.button.disabled;
    b.addEventListener("click", () => changeOffline(ov.button.ask));
    parts.push(b);
  }
  el.offline.replaceChildren(...parts);
}

async function changeOffline(ask) {
  if (busy) return;
  busy = true;
  paint();
  say(ask ? "Turning on offline mode…" : "Asking for your approval…");
  try {
    const out = await TAURI.core.invoke("set_asks_first", { action: OFFLINE_ACTION, ask });
    const words = String((out && (out.message || out.error)) || "Done.");
    say(words, out && out.ok === false ? "bad" : "ok");
    announce(words);
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

/** The security level (2026-12-26), first on the page: three choices. */
function paintLevel() {
  if (!el.level) return;
  const lv = levelView(view.level, live());
  el.level.hidden = !lv.show;
  if (!lv.show) {
    el.level.replaceChildren();
    return;
  }
  const l = view.level;
  const parts = [node("h3", "subhead", l.title), node("p", "note", l.detail)];
  const list = node("div", "af-browser-choices");
  list.setAttribute("role", "radiogroup");
  list.setAttribute("aria-label", l.title);
  for (const c of lv.choices) {
    const label = node("label", "af-browser-choice");
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "af-level";
    radio.id = `af-level-${c.id}`;
    radio.checked = c.checked;
    radio.disabled = busy || c.disabled;
    radio.addEventListener("change", () => changeLevel(c.id, c.lower));
    const words = node("span", "af-browser-words");
    words.append(node("strong", "", c.label), node("span", "note", c.says));
    label.append(radio, words);
    list.append(label);
  }
  parts.push(list, ...lv.lines.map((line) => node("p", "note", line)),
    node("p", "note", l.flexible));
  el.level.replaceChildren(...parts);
}

/** Higher at once (never held); lower is one approval card (held on a stale link). */
async function changeLevel(level, lower) {
  if (busy) return;
  if (lower && !live()) {
    say(STALE, "bad");
    paint();
    return;
  }
  busy = true;
  say(lower ? "Asking for your approval…" : "Changing the security level…");
  try {
    const out = await TAURI.core.invoke("set_security_level", { level, lower });
    const words = String((out && (out.message || out.error)) || "Done.");
    say(words, out && out.ok === false ? "bad" : "ok");
    announce(words);
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

/** "Reading a website you named": three choices, each with its pros and cons. */
function paintBrowser() {
  if (!el.browser) return;
  const bv = browserView(view.browser, live());
  el.browser.hidden = !bv.show;
  if (!bv.show) {
    el.browser.replaceChildren();
    return;
  }
  const b = view.browser;
  const parts = [node("h3", "subhead", b.label), node("p", "note", b.detail)];
  const list = node("div", "af-browser-choices");
  list.setAttribute("role", "radiogroup");
  list.setAttribute("aria-label", b.label);
  for (const c of bv.choices) {
    const label = node("label", "af-browser-choice");
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "af-browser";
    radio.id = `af-browser-${c.id}`;
    radio.checked = c.checked;
    radio.disabled = busy || c.disabled;
    radio.addEventListener("change", () => changeBrowser(c.id));
    const words = node("span", "af-browser-words");
    words.append(node("strong", "", c.label), node("span", "note", `Pros: ${c.pros}`),
      node("span", "note", `Cons: ${c.cons}`));
    label.append(radio, words);
    list.append(label);
  }
  parts.push(list, ...bv.lines.map((l) => node("p", "note", l)));
  el.browser.replaceChildren(...parts);
}

/** "ask" at once (never held); "app"/"file" one card on the PC (held on a stale link). */
async function changeBrowser(mode) {
  if (busy) return;
  if (mode !== "ask" && !live()) {
    say(STALE, "bad");
    paint();
    return;
  }
  busy = true;
  say(mode === "ask" ? "Making it ask first…" : "Asking for your approval…");
  try {
    const out = await TAURI.core.invoke("set_browser_trust", { mode });
    const words = String((out && (out.message || out.error)) || "Done.");
    say(words, out && out.ok === false ? "bad" : "ok");
    announce(words);
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

/** "Notes Atlas keeps about your apps": three choices, and each saved note with a Forget. */
function paintAppNotes() {
  if (!el.appNotes) return;
  const nv = appNotesView(view.appNotes, live());
  el.appNotes.hidden = !nv.show;
  if (!nv.show) {
    el.appNotes.replaceChildren();
    return;
  }
  const n = view.appNotes;
  const parts = [node("h3", "subhead", n.label), node("p", "note", n.detail)];
  const list = node("div", "af-browser-choices");
  list.setAttribute("role", "radiogroup");
  list.setAttribute("aria-label", n.label);
  for (const c of nv.choices) {
    const label = node("label", "af-browser-choice");
    const radio = document.createElement("input");
    radio.type = "radio";
    radio.name = "af-app-notes";
    radio.id = `af-app-notes-${c.id}`;
    radio.checked = c.checked;
    radio.disabled = busy || c.disabled;
    radio.addEventListener("change", () => changeAppNotes(c.id));
    const words = node("span", "af-browser-words");
    words.append(node("strong", "", c.label), node("span", "note", `Pros: ${c.pros}`),
      node("span", "note", `Cons: ${c.cons}`));
    label.append(radio, words);
    list.append(label);
  }
  parts.push(list, ...nv.lines.map((l) => node("p", "note", l)));
  if (nv.empty) parts.push(node("p", "note", nv.empty));
  else {
    const ul = node("ul", "af-app-notes-list");
    for (const x of nv.notes) {
      const li = node("li", "af-app-note");
      li.append(node("strong", "", x.app), node("span", "note", ` ${x.text}`));
      const forget = node("button", "btn", "Forget");
      forget.type = "button";
      forget.id = `af-app-note-forget-${x.id}`;
      forget.disabled = busy;
      forget.addEventListener("click", () => forgetAppNote(x));
      li.append(forget);
      ul.append(li);
    }
    parts.push(ul);
  }
  el.appNotes.replaceChildren(...parts);
}

/** "offer"/"off" at once (never held); "auto" one card on the PC (held on a stale link). */
async function changeAppNotes(mode) {
  if (busy) return;
  if (mode === "auto" && !live()) {
    say(STALE, "bad");
    paint();
    return;
  }
  await sendAppNotes({ mode }, mode === "auto" ? "Asking for your approval…" : "Saving your choice…");
}

/** Forget one note, after "are you sure?" - forgetting cannot be undone. */
async function forgetAppNote(note) {
  if (busy) return;
  if (!window.confirm(APP_NOTES_FORGET_ASK(note.app))) return;
  await sendAppNotes({ forget: note.id }, "Forgetting that note…");
}

async function sendAppNotes(args, working) {
  busy = true;
  say(working);
  try {
    const out = await TAURI.core.invoke("set_app_notes",
      { mode: args.mode || null, forget: args.forget || null });
    const words = String((out && (out.message || out.error)) || "Done.");
    say(words, out && out.ok === false ? "bad" : "ok");
    announce(words);
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

/** Lockdown ON at once (never held); OFF one card on the PC (held on a stale link). */
async function changeLockdown(ask) {
  if (busy) return;
  if (!ask && !live()) {
    say(STALE, "bad");
    return;
  }
  busy = true;
  paint();
  say(ask ? "Turning on Lockdown…" : "Asking for your approval…");
  try {
    const out = await TAURI.core.invoke("set_asks_first", { action: LOCKDOWN_ACTION, ask });
    const words = String((out && (out.message || out.error)) || "Done.");
    say(words, out && out.ok === false ? "bad" : "ok");
    announce(words);
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

async function load() {
  if (!el.section) return;
  if (!IS_TAURI) {
    el.state.textContent = "Open this in Atlas Desktop to see what asks first.";
    return;
  }
  try {
    view = readAsksFirst(await TAURI.core.invoke("get_asks_first"));
  } catch (error) {
    el.state.textContent = problemWords(error);
    return;
  }
  paint();
}

/** "Ask me first": ON stricter at once; OFF looser, one card on the PC. */
async function change(row, ask, box) {
  if (busy) return;
  if (!ask && !live()) {
    box.checked = true;
    say(STALE, "bad");
    return;
  }
  busy = true;
  say(ask ? "Making it ask first…" : "Asking for your approval…");
  try {
    const out = await TAURI.core.invoke("set_asks_first", { action: row.action, ask });
    const words = String((out && (out.message || out.error)) || "Done.");
    say(words, out && out.ok === false ? "bad" : "ok");
    announce(words);
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

/** The lights setting: ON one card (held on a stale link), OFF at once. */
async function changeLights(on, box) {
  if (busy) return;
  if (on && !live()) {
    box.checked = false;
    say(STALE, "bad");
    return;
  }
  busy = true;
  say(on ? "Asking…" : "Turning it off…");
  try {
    const out = await TAURI.core.invoke("set_lights_without_card", { enabled: on });
    const words = String((out && (out.message || out.error)) || "Done.");
    say(words, out && out.ok === false ? "bad" : "ok");
    announce(words);
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

/**
 * "Let the AI use this", on every Tier A/Tier B tool: ON one card (held on a
 * stale link, Windows Hello on the PC), OFF at once.
 */
async function changeTool(tool, enabled, box) {
  if (busy) return;
  if (enabled && !live()) {
    box.checked = false;
    say(STALE, "bad");
    return;
  }
  busy = true;
  say(enabled ? "Asking…" : "Turning it off…");
  try {
    const out = await TAURI.core.invoke("set_tool_enabled", { tool, enabled });
    const words = String((out && (out.message || out.error)) || "Done.");
    say(words, out && out.ok === false ? "bad" : "ok");
    announce(words);
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

/** One OFF row's "include this one" tick box for the one-card button. */
function pickBox(item) {
  const label = node("label", "af-pick");
  const box = document.createElement("input");
  box.type = "checkbox";
  box.id = `af-pick-${item.id}`;
  box.checked = picked.has(item.id);
  box.disabled = busy;
  box.addEventListener("change", () => {
    if (box.checked) picked.add(item.id);
    else picked.delete(item.id);
    paintTools();
  });
  label.append(box, document.createTextNode(" Include in the one card"));
  return label;
}

/** Several tools ON together: ONE card naming them all (held on a stale link). */
async function changeTools(ids) {
  if (busy || !ids.length) return;
  if (!live()) {
    say(STALE, "bad");
    return;
  }
  busy = true;
  say("Asking…");
  try {
    const out = await TAURI.core.invoke("set_tools_enabled_many", { tools: ids });
    const words = String((out && (out.message || out.error)) || "Done.");
    say(words, out && out.ok === false ? "bad" : "ok");
    announce(words);
    if (out && out.ok !== false) picked.clear();
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

/**
 * The vault organizer's own switch: ON one card + Windows Hello on the PC,
 * OFF at once. A separate route from the tool switches; the page says so.
 */
async function changeVault(enabled, box) {
  if (busy) return;
  if (enabled && !live()) {
    box.checked = false;
    say(STALE, "bad");
    return;
  }
  busy = true;
  say(enabled ? "Asking…" : "Turning it off…");
  try {
    const out = await TAURI.core.invoke("set_vault_organizer_enabled", { enabled });
    const words = String((out && (out.message || out.error)) || "Done.");
    say(words, out && out.ok === false ? "bad" : "ok");
    announce(words);
  } catch (error) {
    say(problemWords(error), "bad");
  } finally {
    busy = false;
  }
  await load();
}

onLink(() => paint());
// A card answered (or expired): a tier or the lights setting may have
// changed. onQueue also delivers the current queue at once - the first read.
onQueue(() => load());
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) load();
});
// Lockdown turned on or off - from the phone, by voice, or its card decided.
onEvent((frame) => {
  if (frame && (frame.kind === "lockdown" || frame.kind === "security_level")) load();
});
