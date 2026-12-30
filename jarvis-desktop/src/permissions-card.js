/**
 * Settings -> Permissions -> "Atlas's access at a glance" (the owner,
 * 2026-12-28). Reads the same get_asks_first as the cards under it. It can only
 * make Atlas ask MORE: turning the pause off stays in "What asks first", where
 * it takes a card.
 *
 * @module permissions-card
 */

const TAURI = globalThis.__TAURI__;
const $ = (id) => document.getElementById(id);

/** "5 min ago", "3 h ago", "2 days ago". */
export function ago(at, now) {
  const s = Math.max(0, now - at);
  if (s < 90) return "just now";
  if (s < 3600) return `${Math.round(s / 60)} min ago`;
  if (s < 172800) return `${Math.round(s / 3600)} h ago`;
  return `${Math.round(s / 86400)} days ago`;
}

function item(...parts) {
  const li = document.createElement("li");
  li.append(...parts);
  return li;
}

function text(words, className) {
  const span = document.createElement("span");
  span.textContent = words;
  if (className) span.className = className;
  return span;
}

/** "Ask me first" on one action (Pause everything is the action "lockdown").
 *  A refusal stays on screen: read() repaints that line, so it goes after. */
async function tighten(action, button) {
  button.disabled = true;
  let refused = "";
  try {
    await TAURI.core.invoke("set_asks_first", { action, ask: true });
  } catch (error) {
    refused = String(error);
  }
  await read();
  if (refused) $("perm-pause-said").textContent = refused;
}

export function paint(data) {
  const pause = $("perm-pause");
  const said = $("perm-pause-said");
  const lock = data && data.lockdown;
  pause.disabled = !lock || Boolean(lock.on);
  said.textContent = !lock
    ? "Your PC did not say. Update Atlas on it, or check the connection."
    : lock.on
      ? "Paused: everything that leaves this PC asks you first. Turn it off under What asks first."
      : "Makes everything that leaves this PC ask you first.";

  const perm = (data && data.permissions) || {};
  const now = Date.now() / 1000;
  const recent = (perm.recent || []).map((r) =>
    item(text(r.times > 1 ? `${r.what} (${r.times} times)` : r.what), text(r.how, "help"),
      text(ago(r.at, now), "perm-when help")));
  $("perm-recent").replaceChildren(...(recent.length ? recent : [item(text("Nothing to show.", "help"))]));

  const unused = (perm.unused || []).map((u) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn small";
    button.textContent = "Ask me first from now on";
    button.addEventListener("click", () => tighten(u.action, button));
    return item(text(u.title), text(`not used in ${perm.unused_days} days`, "help"), button);
  });
  $("perm-unused-head").hidden = !unused.length;
  $("perm-unused").replaceChildren(...unused);
}

async function read() {
  try {
    const data = await TAURI.core.invoke("get_asks_first");
    paint(data && data.available === false ? null : data);
  } catch {
    paint(null);
  }
}

if (TAURI && TAURI.core && typeof document !== "undefined" && $("permissions")) {
  $("perm-pause").addEventListener("click", () => tighten("lockdown", $("perm-pause")));
  for (const button of document.querySelectorAll("[data-perm-windows]")) {
    button.addEventListener("click", () =>
      TAURI.core.invoke("open_fix_place", { place: button.dataset.permWindows }).catch((error) => {
        $("perm-pause-said").textContent = String(error);
      }));
  }
  TAURI.event?.listen("jarvis-resync", read);
  window.addEventListener("focus", read);
  read();
}
