/**
 * The "?" button: two lines about this window, and "Try it" (the owner's pick,
 * 2026-12-27). The words are in hints.json, the copy of jarvis_offers.HINTS that
 * test_offers.py holds equal. Which mode is on comes from the PC
 * (GET /api/offers, "hints"); "off" hides the button. A page asks for it with
 * data-hint="screen-name" on the script tag that loads this file. No inline
 * style; theme colours only.
 *
 * @module hint-button
 */

export const HINTS_KEY = "atlas-hints";

export function hintFor(list, screen) {
  return (Array.isArray(list) ? list : []).find((h) => h.screens?.includes(screen)) || null;
}

/** Only a clear "off" hides it; a PC that cannot answer keeps the last word. */
export function hintsShown(fresh, saved) {
  return (typeof fresh === "string" ? fresh : saved) !== "off";
}

export async function mount(doc = globalThis.document, {
  invoke = globalThis.__TAURI__?.core?.invoke,
  storage = globalThis.localStorage,
  screen = doc?.querySelector('script[src="hint-button.js"]')?.dataset.hint,
  load = async () => (await fetch("hints.json")).json(),
} = {}) {
  const hint = hintFor(await load(), screen);
  if (!hint) return null;
  const el = (tag, cls, text) => {
    const x = doc.createElement(tag);
    x.className = cls;
    if (text) x.textContent = text;
    return x;
  };
  const button = el("button", "hint-button", "?");
  button.type = "button";
  button.setAttribute("aria-label", "Hint about this window");
  button.setAttribute("aria-expanded", "false");
  const box = el("div", "hint-box");
  box.hidden = true;
  box.setAttribute("role", "note");
  const line = el("p", "hint-line", hint.text);
  const go = el("button", "text-button", `Try it: ${hint.try}`);
  go.type = "button";
  go.addEventListener("click", async () => {
    try {
      await invoke("make_in_chat", { text: hint.try });
    } catch (e) {
      line.textContent = String((e && e.message) || e || "That did not work.");
    }
  });
  box.append(line, go);
  const open = (on) => {
    box.hidden = !on;
    button.setAttribute("aria-expanded", String(on));
  };
  button.addEventListener("click", () => open(box.hidden));
  doc.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !box.hidden) open(false);
  });
  doc.body.append(button, box);

  const read = async () => {
    let fresh;
    try {
      fresh = (await invoke("offers_status"))?.hints;
      if (typeof fresh === "string") storage?.setItem(HINTS_KEY, fresh);
    } catch {
      /* the PC is away: the last answer stands */
    }
    const shown = hintsShown(fresh, storage?.getItem(HINTS_KEY));
    button.hidden = !shown;
    if (!shown) open(false);
  };
  await read();
  globalThis.addEventListener?.("focus", read);
  return { button, box };
}

if (globalThis.document) mount().catch(() => {});
