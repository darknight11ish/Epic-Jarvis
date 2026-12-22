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
 * Question cards (2026-12-21): "choices" may also carry `descriptions` (the
 * words under each option), `multi` (more than one may be picked) and every kind
 * a `question` (the card's heading).
 *
 * The owner's choices (2026-12-15, Settings -> Answer buttons, or by chat) can
 * add three fields to "choices": `pick` (the index of the option Atlas
 * recommends, drawn with a star), `other` (the words of a last button that
 * only puts the cursor in the message box, so the owner types their own
 * answer; it sends nothing) and `layout` ("row" or "list").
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
export const MAX_OPTIONS = 6;
export const PICK_MARK = "\u2605 ";
const MAX_LABEL = 60;
const MAX_DESC = 300;
const MAX_QUESTION = 200;

/** One checked buttons object, or null. Anything the app does not know is
 *  dropped, so a newer PC cannot make an older app draw something odd. */
export function normalizeButtons(raw) {
  const out = normalizeKind(raw);
  if (out && typeof raw.question === "string" && raw.question.trim()) {
    out.question = raw.question.trim().slice(0, MAX_QUESTION);
  }
  return out;
}

function normalizeKind(raw) {
  if (!raw || typeof raw !== "object") return null;
  if (raw.kind === "choices" && Array.isArray(raw.options)) {
    const options = raw.options
      .filter((o) => typeof o === "string" && o.trim())
      .map((o) => o.trim().slice(0, MAX_LABEL))
      .slice(0, MAX_OPTIONS);
    if (options.length < 2) return null;
    const out = { kind: "choices", options };
    if (Array.isArray(raw.descriptions)) {
      const d = options.map((_, i) => (typeof raw.descriptions[i] === "string" ? raw.descriptions[i].trim().slice(0, MAX_DESC) : ""));
      if (d.some(Boolean)) out.descriptions = d;
    }
    if (raw.multi === true) out.multi = true;
    if (Number.isInteger(raw.pick) && raw.pick >= 0 && raw.pick < options.length) out.pick = raw.pick;
    if (typeof raw.other === "string" && raw.other.trim()) out.other = raw.other.trim().slice(0, MAX_LABEL);
    if (raw.layout === "row" || raw.layout === "list") out.layout = raw.layout;
    return out;
  }
  if (raw.kind === "confirm") {
    const str = (v, d) => (typeof v === "string" && v.trim() ? v.trim().slice(0, MAX_LABEL) : d);
    const out = {
      kind: "confirm",
      yes: str(raw.yes, "Do it"),
      no: str(raw.no, "Not now"),
      sendYes: str(raw.send_yes, "Yes, go ahead."),
      sendNo: str(raw.send_no, "No, not now."),
    };
    if (raw.layout === "row" || raw.layout === "list") out.layout = raw.layout;
    return out;
  }
  if (raw.kind === "number") {
    const { min, max } = raw;
    if (!Number.isFinite(min) || !Number.isFinite(max) || max <= min) return null;
    const step = Number.isFinite(raw.step) && raw.step > 0 ? raw.step : 1;
    const value = Number.isFinite(raw.value) ? Math.min(max, Math.max(min, raw.value)) : min;
    const out = { kind: "number", min, max, step, value };
    if (raw.layout === "row" || raw.layout === "list") out.layout = raw.layout;
    return out;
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

/** True when the buttons should sit side by side: the owner's layout choice,
 *  else side by side for Do it / Not now and the slider, stacked for choices. */
export function sideBySide(buttons) {
  const b = normalizeButtons(buttons);
  if (!b) return false;
  if (b.layout) return b.layout === "row";
  return b.kind !== "choices";
}

/** What Skip sends: plain words, like every other button. */
export const SKIP_WORDS = "Skip that question.";

/**
 * Draws the QUESTION CARD into `box` (emptying it first) and calls `send(words)`
 * when the owner ticks Send or presses Skip. Returns how many buttons were
 * drawn. `doc` is the document to build in, so a test can pass its own.
 *
 * The card (2026-12-21, the owner's "question cards like Claude's"): the
 * question as a heading, each choice with its description under it, a
 * "Type your answer" line, then Skip and a tick that sends. Choosing only
 * SELECTS; nothing is sent until the tick, and what is sent is only words the
 * owner could have typed - it never approves anything.
 */
export function drawButtons(box, buttons, send, doc = globalThis.document) {
  if (!box) return 0;
  box.replaceChildren();
  const b = normalizeButtons(buttons);
  if (!b) return 0;
  const mk = (tag, cls, text) => {
    const el = doc.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined) el.textContent = text;
    return el;
  };
  box.classList.remove("qc-row");
  if (b.layout === "row" && b.kind === "choices") box.classList.add("qc-row");
  if (b.question) box.appendChild(mk("p", "qc-question", b.question));
  // What can be picked: [label, description, words]
  let options = [];
  let multi = false;
  let slider = null;
  if (b.kind === "choices") {
    options = b.options.map((o, i) => [i === b.pick ? PICK_MARK + o : o, (b.descriptions || [])[i] || "", o]);
    multi = !!b.multi;
  } else if (b.kind === "confirm") {
    options = [[b.yes, "Anything it starts still asks first.", b.sendYes], [b.no, "", b.sendNo]];
  } else {
    const wrap = mk("label", "answer-slider");
    slider = doc.createElement("input");
    slider.type = "range";
    slider.min = String(b.min);
    slider.max = String(b.max);
    slider.step = String(b.step);
    slider.value = String(b.value);
    slider.setAttribute("aria-label", `Pick a number from ${b.min} to ${b.max}`);
    const shown = mk("output", "", slider.value);
    slider.addEventListener("input", () => { shown.textContent = slider.value; update(); });
    wrap.append(slider, shown);
    box.appendChild(wrap);
  }
  const picked = new Set();
  const rows = [];
  let typed = null;
  const words = () => {
    if (slider) return slider.value;
    const chosen = options.filter((_, i) => picked.has(i)).map((o) => o[2]);
    const own = typed ? String(typed.value || "").trim() : "";
    if (multi) return [...chosen, own].filter(Boolean).join(", ");
    return own || chosen[0] || "";
  };
  let tick = null;
  function update() {
    rows.forEach((r, i) => {
      r.setAttribute("aria-pressed", picked.has(i) ? "true" : "false");
      r.className = "text-button qc-option" + (picked.has(i) ? " qc-picked" : "");
    });
    if (tick) tick.disabled = !words();
  }
  options.forEach(([label, desc], i) => {
    const row = mk("button", "text-button qc-option");
    row.type = "button";
    row.appendChild(mk("span", "qc-name", label));
    if (desc) row.appendChild(mk("span", "qc-desc", desc));
    row.setAttribute("role", multi ? "checkbox" : "radio");
    row.addEventListener("click", () => {
      if (picked.has(i)) picked.delete(i);
      else {
        if (!multi) picked.clear();
        picked.add(i);
        if (!multi && typed) typed.value = "";
      }
      update();
    });
    rows.push(row);
    box.appendChild(row);
  });
  if (b.kind === "choices" && b.other) {
    typed = doc.createElement("input");
    typed.type = "text";
    typed.className = "qc-type";
    typed.placeholder = b.other;
    typed.setAttribute("aria-label", b.other);
    typed.addEventListener("input", () => {
      if (!multi && String(typed.value || "").trim()) picked.clear();
      update();
    });
    box.appendChild(typed);
  }
  const foot = mk("div", "qc-foot");
  const skip = mk("button", "text-button qc-skip", "Skip");
  skip.type = "button";
  skip.title = `Sends “${SKIP_WORDS}”`;
  skip.addEventListener("click", () => send(SKIP_WORDS));
  tick = mk("button", "text-button qc-send", "\u2713 Send");
  tick.type = "button";
  tick.title = "Sends your answer as typed words - anything it starts still asks first";
  tick.addEventListener("click", () => {
    const w = words();
    if (w) send(w);
  });
  foot.append(skip, tick);
  box.appendChild(foot);
  update();
  return box.querySelectorAll("button").length;
}
