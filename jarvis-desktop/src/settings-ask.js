/**
 * The "Change it" row under the Settings search box (the owner's choice of
 * 2026-12-22: a typed change is SHOWN, then pressed).
 *
 * Typing a sentence such as "turn off web search" asks the PC what it would
 * change (nothing is changed by asking). Change sends the same sentence through
 * the Atlas bar, so approval cards appear exactly as they do in chat. A PC too
 * old to answer, or a sentence that is not one change, shows no row and the box
 * is ordinary search.
 */

export const WAIT_MS = 400;
export const SENT = "Sent to the Atlas bar. Its answer says what changed and how to undo it.";

/** Only a few words are worth asking about: one word is a search. */
export function worthAsking(text) {
  const words = String(text || "").trim().split(/\s+/);
  return words.length >= 2 && words.join(" ").length <= 200;
}

/** The row's sentence, from the PC's `{what, to, now}`. */
export function changeWords(change) {
  const from = change.now && change.now !== change.to ? `${change.now} → ` : "";
  if (change.now && change.now === change.to) return `${change.what} is already ${change.to}.`;
  return `Change it: ${change.what}, ${from}${change.to}`;
}

export function mountSettingsAsk(doc, invoke, wait = WAIT_MS) {
  const input = doc.getElementById("settings-search-input");
  const row = doc.getElementById("settings-ask");
  const words = doc.getElementById("settings-ask-words");
  const button = doc.getElementById("settings-ask-change");
  if (!input || !row || !words || !button) return null;
  const section = row.parentElement;
  let timer = 0;
  let asked = "";

  const hide = () => {
    row.hidden = true;
    section.classList.remove("has-change");
  };

  const look = async (text) => {
    let change = null;
    try {
      change = await invoke("preview_setting", { text });
    } catch {
      change = null;
    }
    // The box has moved on while the PC was answering.
    if (input.value.trim() !== text) return;
    if (!change || !change.what) return hide();
    asked = text;
    words.textContent = changeWords(change);
    button.hidden = change.now === change.to;
    button.disabled = false;
    row.hidden = false;
    section.classList.add("has-change");
  };

  input.addEventListener("input", () => {
    clearTimeout(timer);
    hide();
    const text = input.value.trim();
    if (worthAsking(text)) timer = setTimeout(() => look(text), wait);
  });
  doc.getElementById("settings-search-clear")?.addEventListener("click", () => {
    clearTimeout(timer);
    hide();
  });

  button.addEventListener("click", async () => {
    button.disabled = true;
    try {
      await invoke("apply_setting", { text: asked });
      button.hidden = true;
      words.textContent = SENT;
    } catch (error) {
      button.disabled = false;
      words.textContent = String(error?.message || error);
    }
  });

  return { hide };
}

const core = globalThis.__TAURI__?.core;
if (core && globalThis.document) mountSettingsAsk(document, core.invoke);
