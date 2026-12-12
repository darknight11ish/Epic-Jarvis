/**
 * BUTTONS INSIDE ANSWERS (jarvis_answer_buttons.py, 2026-12-12; the owner's
 * "build all 7" of the UI ideas). When one of Atlas's answers ends by asking
 * something with an obvious set of answers, the PC adds ONE SSE comment before
 * the stream's last chunk:
 *
 *   : jarvis-buttons {"kind":"choices","options":["Tuesday","Thursday"]}
 *   : jarvis-buttons {"kind":"number","min":0,"max":100,"step":1,"value":50}
 *   : jarvis-buttons {"kind":"confirm","yes":"Do it","no":"Not now",
 *                     "send_yes":"Yes, go ahead.","send_no":"No, not now."}
 *
 * A `stream: false` body carries the same object as `jarvis_buttons`.
 *
 * A BUTTON IS TYPING, NEVER APPROVING: every one of them only sends words the
 * owner could have typed, so anything it leads to still raises its own card.
 * The phone reads the same line (net/AnswerButtons.kt) and draws the same.
 *
 * Pure parsing and drawing - no fetch, no Tauri call - so the quick bar
 * (main.js) and tests share it. The main window (jarvis_hud.html) has its own
 * copy of the drawing, offerAnswerButtons(), because that page also runs from
 * the PC's web server, where only a closed list of files is served.
 */

export const STREAM_MARK = ": jarvis-buttons ";
export const MAX_OPTIONS = 4;
const MAX_LABEL = 60;

/** One checked buttons object, or null. Anything the app does not know is
 *  dropped, so a newer PC cannot make an older app draw something odd. */
export function normalizeButtons(raw) {
  if (!raw || typeof raw !== "object") return null;
  if (raw.kind === "choices" && Array.isArray(raw.options)) {
    const options = raw.options
      .filter((o) => typeof o === "string" && o.trim())
      .map((o) => o.trim().slice(0, MAX_LABEL))
      .slice(0, MAX_OPTIONS);
    return options.length >= 2 ? { kind: "choices", options } : null;
  }
  if (raw.kind === "confirm") {
    const str = (v, d) => (typeof v === "string" && v.trim() ? v.trim().slice(0, MAX_LABEL) : d);
    return {
      kind: "confirm",
      yes: str(raw.yes, "Do it"),
      no: str(raw.no, "Not now"),
      sendYes: str(raw.send_yes, "Yes, go ahead."),
      sendNo: str(raw.send_no, "No, not now."),
    };
  }
  if (raw.kind === "number") {
    const { min, max } = raw;
    if (!Number.isFinite(min) || !Number.isFinite(max) || max <= min) return null;
    const step = Number.isFinite(raw.step) && raw.step > 0 ? raw.step : 1;
    const value = Number.isFinite(raw.value) ? Math.min(max, Math.max(min, raw.value)) : min;
    return { kind: "number", min, max, step, value };
  }
  return null;
}

/** The buttons a stream line announces, or null for any other line. */
export function buttonsFromLine(line) {
  const s = String(line || "").trim();
  if (!s.startsWith(STREAM_MARK.trim() + " ")) return null;
  try {
    return normalizeButtons(JSON.parse(s.slice(STREAM_MARK.length)));
  } catch {
    return null;
  }
}

/** The buttons a `stream: false` body carries, or null. */
export function buttonsFromBody(body) {
  return body && typeof body === "object" ? normalizeButtons(body.jarvis_buttons) : null;
}

/**
 * Draws the buttons into `box` (emptying it first) and calls `send(words)`
 * when one is pressed. Returns how many buttons were drawn. `doc` is the
 * document to build in, so a test can pass its own.
 */
export function drawButtons(box, buttons, send, doc = globalThis.document) {
  if (!box) return 0;
  box.replaceChildren();
  const b = normalizeButtons(buttons);
  if (!b) return 0;
  const add = (label, words, title) => {
    const el = doc.createElement("button");
    el.type = "button";
    el.className = "text-button";
    el.textContent = label;
    if (title) el.title = title;
    el.addEventListener("click", () => send(typeof words === "function" ? words() : words));
    box.appendChild(el);
  };
  if (b.kind === "choices") {
    for (const o of b.options) add(o, o, `Sends “${o}”`);
  } else if (b.kind === "confirm") {
    add(b.yes, b.sendYes, `Sends “${b.sendYes}” - anything it starts still asks first`);
    add(b.no, b.sendNo);
  } else {
    const wrap = doc.createElement("label");
    wrap.className = "answer-slider";
    const slider = doc.createElement("input");
    slider.type = "range";
    slider.min = String(b.min);
    slider.max = String(b.max);
    slider.step = String(b.step);
    slider.value = String(b.value);
    slider.setAttribute("aria-label", `Pick a number from ${b.min} to ${b.max}`);
    const shown = doc.createElement("output");
    shown.textContent = slider.value;
    slider.addEventListener("input", () => { shown.textContent = slider.value; });
    wrap.append(slider, shown);
    box.appendChild(wrap);
    add("Send", () => slider.value, "Sends the number");
  }
  return box.querySelectorAll("button").length;
}
