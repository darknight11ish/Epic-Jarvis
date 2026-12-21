/**
 * Settings -> "A new conversation starts after" -> "Show how full the chat is"
 * (2026-12-13; backend jarvis_chat_fullness.py; chat-fullness.js).
 *
 * Two Rust commands (src-tauri/src/chat_fullness.rs), Settings only for the
 * change: `get_chat_fullness` (a read) and `set_chat_fullness {enabled}` - at
 * once, no card either way and never held on a stale link, because it only
 * shows or hides a line under the chat. The same switch is changed by asking
 * in chat or Atlas Live ("turn off the chat fullness line"). The words are
 * chat-fullness.js's own, which are the PC's.
 *
 * @module chat-fullness-settings
 */

import { announce } from "./jarvis-link.js";
import { DETAIL, SWITCH } from "./chat-fullness.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const IN_WINDOW = typeof document !== "undefined";

export const MISSING =
  "Your PC's Atlas cannot show how full a chat is yet - run apply-patches.ps1 on the PC.";

/** An answer this page cannot draw, byte for byte Rust's UNREADABLE. */
const UNREADABLE =
  "Atlas answered, but not in a way this app can read. Update the backend by running apply-patches.ps1.";

function words(v) {
  return typeof v === "string" ? v : "";
}

/** The PC's answer, read. No `enabled` is never drawn as off. */
export function readChatFullness(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  if (a.available === false) {
    return { available: false, why: words(a.why) || MISSING, enabled: false };
  }
  if (typeof a.enabled !== "boolean") {
    return { available: false, why: UNREADABLE, enabled: false };
  }
  return { available: true, enabled: a.enabled, said: words(a.said) };
}

function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

let view = null;
let busy = false;

function els() {
  const $ = (id) => document.getElementById(id);
  return { box: $("cf-switch"), detail: $("cf-detail"), status: $("cf-status") };
}

function say(target, line, tone) {
  if (!target) return;
  target.textContent = line;
  if (tone) target.dataset.tone = tone;
  else delete target.dataset.tone;
}

function paint() {
  const pc = els();
  if (!pc.box || !view) return;
  if (pc.detail) pc.detail.textContent = DETAIL;
  if (!view.available) {
    pc.box.replaceChildren();
    say(pc.status, view.why);
    return;
  }
  const label = document.createElement("label");
  label.className = "toggle";
  const input = document.createElement("input");
  input.type = "checkbox";
  input.checked = view.enabled;
  input.disabled = busy;
  input.addEventListener("change", () => send({ enabled: input.checked }));
  const text = document.createElement("span");
  text.textContent = SWITCH;
  label.append(input, text);
  pc.box.replaceChildren(label);
}

async function load() {
  const pc = els();
  if (!pc.box || !IS_TAURI) return;
  try {
    view = readChatFullness(await TAURI.core.invoke("get_chat_fullness"));
  } catch (error) {
    say(pc.status, `Could not read it: ${problemWords(error)}`, "bad");
    return;
  }
  paint();
}

async function send(change) {
  const pc = els();
  if (busy || !pc.box) return;
  busy = true;
  paint();
  say(pc.status, "Sending…");
  try {
    const out = readChatFullness(await TAURI.core.invoke("set_chat_fullness", { change }));
    const said = out.said || "Saved.";
    say(pc.status, said, "ok");
    announce(said);
    view = out;
  } catch (error) {
    say(pc.status, problemWords(error), "bad");
    announce(pc.status.textContent, "assertive");
  } finally {
    busy = false;
  }
  await load();
}

if (IN_WINDOW) {
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load);
  else load();
}
