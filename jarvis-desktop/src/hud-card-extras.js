/**
 * What the big HUD window's approval card was missing next to the Atlas bar
 * and the phone (the approval card review, 2027-01-01): the hidden-character
 * warnings, the money cost, the picture of a filled-in web form, the
 * surrounding text on a "rushed" card, a note box, and the wait before
 * Approve on a heavy card.
 *
 * It decides nothing. Approve and Deny stay the page's own buttons, answered
 * through `decide_approval` (src-tauri/src/hud_bootstrap.js).
 *
 * Every value from the row is written with textContent.
 *
 * @module hud-card-extras
 */
import { mountFormReview, pictureId } from "./form-review.js";
import { HeavyGate, isHeavy } from "./heavy-approve.js";

export const NOTE_LABEL = "Add a note, or say what to do instead";
export const NOTE_BUTTON = "Send note";
export const NOTE_SENT = "Note kept with this card. It is still waiting for your answer.";

function el(doc, tag, className, text) {
  const node = doc.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/** One pill per hidden character or run of padding, in the PC's own words. */
export function hiddenLines(row) {
  const rows = row && Array.isArray(row.hidden_bytes) ? row.hidden_bytes : [];
  const out = rows
    .filter((h) => h && typeof h.label === "string" && h.label)
    .map((h) => {
      const at = Number(h.position);
      return Number.isFinite(at) && at >= 0 ? `${h.label} at character ${at + 1}` : h.label;
    });
  if (out.length && Number(row.hidden_bytes_more) > 0) {
    out.push(`and ${Number(row.hidden_bytes_more)} more`);
  }
  return out;
}

/** The Atlas bar's cost line (main.js renderCardCost), or "" for no cost. */
export function costLine(row) {
  const cost = row && row.cost;
  if (!cost || typeof cost !== "object") return "";
  const numbers = [cost.estimate_usd, cost.monthly_usd, cost.cap_usd];
  if (numbers.every((n) => typeof n === "number" && Number.isFinite(n))) {
    return `Est. $${numbers[0].toFixed(3)} · Monthly cloud ledger: `
      + `$${numbers[1].toFixed(2)} / $${numbers[2].toFixed(2)}`;
  }
  return `No cost shown: ${cost.why || "the ledger could not be read"}`;
}

function raisedContext(row) {
  let raised = row && row.raised;
  if (typeof raised === "string") {
    try { raised = JSON.parse(raised); } catch { return ""; }
  }
  return raised && typeof raised.context === "string" ? raised.context : "";
}

/** Holds Approve until the card has been up a moment and scrolled through. */
function holdHeavy(card, row) {
  const yes = card.querySelector(".yes");
  if (!yes || yes.disabled || !isHeavy(row)) return;
  const gate = new HeavyGate({
    scrollEl: card.querySelector(".det"),
    onChange: () => {
      if (!gate.ok) return;
      gate.stop();
      delete yes.dataset.heavyWait;
      // A stale link or a cut-off request still holds it.
      if (yes.dataset.safetySet !== "1" && yes.dataset.cutoff !== "1") yes.disabled = false;
    },
  });
  yes.dataset.heavyWait = "1";
  yes.disabled = true;
  gate.start();
}

function addExtras(card, row, { doc, invoke }) {
  const before = card.querySelector(".left") || card.querySelector(".btns");
  if (!before) return;
  const add = (node) => card.insertBefore(node, before);

  const hidden = hiddenLines(row);
  if (hidden.length) {
    const box = el(doc, "div", "appr-warnings");
    for (const line of hidden) box.append(el(doc, "span", "appr-warning", line));
    add(box);
  }

  const cost = costLine(row);
  if (cost) add(el(doc, "div", "appr-cost", cost));

  const context = raisedContext(row);
  const raised = card.querySelector(".raised");
  if (context && raised) {
    const more = el(doc, "details", "appr-context");
    more.append(el(doc, "summary", "", "Show the text around it"), el(doc, "div", "", context));
    raised.append(more);
  }

  if (invoke && pictureId(row)) {
    const box = el(doc, "div", "form-review");
    box.hidden = true;
    add(box);
    mountFormReview(box, { invoke, doc }).show(row);
  }

  if (invoke) {
    const wrap = el(doc, "div", "appr-note");
    const input = el(doc, "input");
    input.type = "text";
    input.setAttribute("aria-label", NOTE_LABEL);
    input.placeholder = NOTE_LABEL;
    const send = el(doc, "button", "appr-note-send", NOTE_BUTTON);
    send.type = "button";
    const said = el(doc, "div", "appr-note-said");
    said.setAttribute("role", "status");
    send.addEventListener("click", async () => {
      const note = input.value.trim();
      if (!note) return;
      send.disabled = true;
      try {
        await invoke("amend_approval", { id: String(row.id), note });
        input.value = "";
        said.textContent = NOTE_SENT;
      } catch (error) {
        said.textContent = String((error && error.message) || error);
      }
      send.disabled = false;
    });
    wrap.append(input, send, said);
    add(wrap);
  }

  holdHeavy(card, row);
}

/** Adds what is missing to every card in `box` that has not had it yet. */
export function paintCardExtras(box, rows, { doc = box && box.ownerDocument, invoke } = {}) {
  if (!box || !Array.isArray(rows)) return;
  for (const card of box.querySelectorAll(".appr")) {
    if (card.dataset.extras === "1" || card.dataset.expired === "1") continue;
    const row = rows.find((r) => r && String(r.id) === card.dataset.id);
    if (!row) continue;
    card.dataset.extras = "1";
    addExtras(card, row, { doc, invoke });
  }
}

if (typeof window !== "undefined") {
  const core = window.__TAURI__ && window.__TAURI__.core;
  const invoke = core ? (command, args) => core.invoke(command, args) : undefined;
  window.__hudCardExtras = {
    paint: (box, rows) => paintCardExtras(box, rows, { invoke }),
  };
  // A card can be drawn before this module has loaded.
  const box = typeof document !== "undefined" ? document.getElementById("approvals") : null;
  if (box && window.__hudCardRows) window.__hudCardExtras.paint(box, window.__hudCardRows);
}
