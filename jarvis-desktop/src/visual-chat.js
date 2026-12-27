/**
 * Picture cards in chat on the desktop (docs/JARVIS-API.md section 270;
 * backend/jarvis_visuals.py). The chat stream says `: jarvis-visual <id>`
 * when the answer has a card; this asks the PC for it (Rust, visuals.rs
 * `chat_visual`), draws it under the answer (visual-card.js, which checks it
 * again) and offers to save it in the formats the PC names
 * (`save_visual`: Windows' own "Save as" box).
 *
 * The card is kept in this closure only and dropped with the next question.
 *
 * @module visual-chat
 */

import { drawVisual, checkVisual } from "./visual-card.js";

export const WORDS = Object.freeze({
  save_as: "Save as:",
  page: "Web page",
  picture: "Picture (SVG)",
  table: "Spreadsheet (CSV)",
  text: "Plain text",
  saving: "Saving…",
  saved: "Saved to {path}",
  failed: "The card could not be saved. Try again.",
  unreadable: "The card for this answer could not be shown.",
});

const MARK = /^:\s*jarvis-visual\s+([0-9a-f]{32})\s*$/;
const ID = /^[0-9a-f]{32}$/;
/** The formats this app has a button for, in the order they are offered. */
export const FORMATS = Object.freeze(["page", "picture", "table", "text"]);

/** The id in a `: jarvis-visual <id>` comment line, or null. */
export function visualIdFromLine(line) {
  const m = MARK.exec(String(line || ""));
  return m ? m[1] : null;
}

/** The id a `stream: false` body carries as a top-level `jarvis_visual`. */
export function visualIdFromBody(body) {
  const id = body && typeof body === "object" ? body.jarvis_visual : null;
  return typeof id === "string" && ID.test(id) ? id : null;
}

/** A short, plain sentence from a failed command, or `fallback`. */
function said(error, fallback) {
  const text = String((error && error.message) || error || "").trim();
  return text && text.length < 300 && !/[{}<>]/.test(text) ? text : fallback;
}

/**
 *   const view = mountVisualCard(box, { invoke, announce, onChange, doc });
 *   view.arrived(id)   // the stream announced a card
 *   view.clear()       // a new question, or the conversation ended
 */
export function mountVisualCard(box, {
  invoke, announce = () => {}, onChange = () => {}, onSend = null, onCloud = null, doc,
} = {}) {
  const d = doc || box.ownerDocument;
  let id = null;
  let ask = 0;

  // A tap inside the card (the next flashcard, "All the steps") changes its
  // height, so the bar is measured again after it.
  box.addEventListener("click", () => onChange());

  function note(text) {
    const p = d.createElement("p");
    p.className = "vc-note";
    p.textContent = text;
    return p;
  }

  function show(...nodes) {
    box.replaceChildren(...nodes);
    box.hidden = false;
    onChange();
  }

  /** The "Save as" row under a card, and the line that says what happened. */
  function saveRow(visual, formats) {
    const offered = FORMATS.filter((f) => formats.includes(f));
    if (!offered.length) return [];
    const row = d.createElement("div");
    row.className = "vc-row vc-save";
    const label = d.createElement("span");
    label.className = "vc-hint";
    label.textContent = WORDS.save_as;
    row.append(label);
    const status = note("");
    status.setAttribute("aria-live", "polite");
    status.hidden = true;
    const buttons = offered.map((format) => {
      const b = d.createElement("button");
      b.type = "button";
      b.className = "vc-btn";
      b.textContent = WORDS[format];
      b.addEventListener("click", () => save(visual, format, status, buttons));
      return b;
    });
    row.append(...buttons);
    return [row, status];
  }

  async function save(visual, format, status, buttons) {
    const tell = (text) => {
      status.textContent = text;
      status.hidden = !text;
      onChange();
    };
    for (const b of buttons) b.disabled = true;
    tell(WORDS.saving);
    try {
      const out = await invoke("save_visual", { visual, format });
      tell(out && out.saved ? WORDS.saved.replace("{path}", () => out.saved) : "");
    } catch (error) {
      tell(said(error, WORDS.failed));
    } finally {
      for (const b of buttons) b.disabled = false;
    }
  }

  async function arrived(newId) {
    id = newId;
    const mine = ++ask;
    let out;
    try {
      out = await invoke("chat_visual", { id: newId });
    } catch (error) {
      if (mine === ask) show(note(said(error, WORDS.unreadable)));
      return;
    }
    // A newer question (or a newer card) has taken over: this one is stale.
    if (mine !== ask) return;
    if (!out || out.gone === true) {
      show(note(out && typeof out.message === "string" ? out.message : WORDS.unreadable));
      return;
    }
    const card = drawVisual(d, out.visual, { onSend, onCloud });
    // A card the check refused is drawn as its "could not be drawn" line,
    // with nothing to save.
    const formats = checkVisual(out.visual) && Array.isArray(out.formats) ? out.formats : [];
    show(card, ...saveRow(out.visual, formats));
    const title = checkVisual(out.visual) ? out.visual.title : "";
    if (title) announce(`${title}. Card shown.`);
  }

  return {
    arrived,
    clear() {
      ask += 1;
      id = null;
      box.replaceChildren();
      if (!box.hidden) {
        box.hidden = true;
        onChange();
      }
    },
    /** For the tests: what is held. */
    held() {
      return { id };
    },
  };
}
