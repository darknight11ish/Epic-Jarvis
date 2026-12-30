/**
 * hud-chat-layout.js - the desktop applying a screen command that came from
 * chat (2026-12-06, "rearrange the screens by chat", step 2).
 *
 * THE SHAPE. Atlas understands a sentence like "move the calendar card to the
 * left" in chat (backend/jarvis_ui_layout.py) and writes ONE waiting command
 * for each screen. The backend never writes a layout. This module is the
 * desktop's half: it reads its own waiting commands, applies each one through
 * the SAME editor rules the Edit HUD buttons use (`applyAction`, so the four
 * protected cards can be moved but never hidden, a fixed part of the HUD stays
 * where it is, and every result is a fixed point of `normalizeLayout`), and
 * tells Atlas what happened in one short plain sentence so chat can say it.
 *
 * WHAT IT NEVER DOES.
 *   - It never takes anything from the command but a verb, a card id, a region
 *     and a size word, each checked against this build's own lists. A command
 *     with anything else in it is refused, not guessed at.
 *   - It never approves anything, changes a setting or raises a card.
 *   - It never hides a protected card: `applyAction` refuses that, and so does
 *     this module before it asks.
 *
 * UNDO AND REDO. "Undo that layout change" takes back the last change chat
 * made. It keeps its own short history (the editor's Undo is for the editing
 * session and is cleared whenever edit mode opens) and it refuses, in plain
 * words, when the layout has been changed some other way since - putting back
 * an older whole layout would quietly throw that newer change away. A mode
 * turning off sends `undo_mode` with the ids of ITS commands, so it can never
 * take back a change the owner made (2026-12-30).
 *
 * Pure parts are exported for the tests; `mountChatLayout` is the only part
 * that touches the page.
 */

import { CHAT_SIZE_WORDS, EDIT_REGIONS } from "./hud-edit.js";
import { CARD_REGISTRY, PROTECTED_IDS } from "./hud-layout.js";

/** The verbs a command may carry. Anything else is refused. */
export const CHAT_VERBS = Object.freeze(["move", "size", "hide", "show", "undo", "redo", "layout", "undo_mode"]);

/** The whole layouts chat may switch to: the built-in ids (`hud-presets.js`'s
 * LAYOUT_CHOICES, `contract/hud-presets.json`) and the words chat says back. */
export const CHAT_LAYOUTS = Object.freeze({
  simple: "Simple", onebox: "One box", cockpit: "Just Talk", studio: "Custom Grid", ambient: "Face Only",
});

/** How many changes of its own chat remembers for Undo. */
export const HISTORY_LIMIT = 20;

/** The longest a plain-words answer may be (the backend cuts at the same). */
export const SAID_MAX = 200;

const CARD_IDS = new Set(CARD_REGISTRY.map((card) => card.id));
const PROTECTED = new Set(PROTECTED_IDS);
const LABEL = new Map(CARD_REGISTRY.map((card) => [card.id, card.label]));

/** Where the desktop can really put a card, in the words the owner uses. */
const WHERE_WORDS = Object.freeze({
  left_rail: "the left side",
  stage_top: "the top of the middle",
  right_rail: "the right side",
});

const cut = (text) => String(text || "").slice(0, SAID_MAX);

/**
 * One command, as the editor action it means - or the reason it is not one.
 * Pure. Returns `{ action }` for an editor action, `{ history: "undo"|"redo" }`
 * for the two verbs this module answers itself, or `{ said }` for a refusal.
 */
export function actionFor(command) {
  const cmd = command && typeof command === "object" ? command : {};
  const verb = String(cmd.verb || "");
  if (!CHAT_VERBS.includes(verb)) return { said: "I do not know that screen change." };
  if (verb === "undo" || verb === "redo") return { history: verb };
  if (verb === "undo_mode") {
    const targets = Array.isArray(cmd.targets) ? cmd.targets.filter((t) => typeof t === "string") : [];
    return { history: verb, targets };
  }
  if (verb === "layout") {
    const layoutId = String(cmd.layout || "");
    if (!Object.prototype.hasOwnProperty.call(CHAT_LAYOUTS, layoutId)) {
      return { said: "I do not know that layout." };
    }
    return { action: { type: "usePreset", id: layoutId }, layoutName: CHAT_LAYOUTS[layoutId] };
  }
  const id = String(cmd.card || "");
  if (!CARD_IDS.has(id)) return { said: "That is not a card on this screen." };
  const label = LABEL.get(id);
  if (verb === "move") {
    const region = String(cmd.region || "");
    if (!EDIT_REGIONS.includes(region)) {
      return { said: `${label} can go to the left side, the top of the middle or the right side here.` };
    }
    return { action: { type: "moveCard", id, region }, where: WHERE_WORDS[region] };
  }
  if (verb === "size") {
    const change = String(cmd.size || "");
    if (!CHAT_SIZE_WORDS.includes(change)) return { said: "That is not a size I can use." };
    return { action: { type: "setSize", id, change } };
  }
  if (verb === "hide") {
    if (PROTECTED.has(id)) {
      return { said: `${label} always stays on screen. I can move it or change its size.` };
    }
    return { action: { type: "setVisible", id, visible: false } };
  }
  return { action: { type: "setVisible", id, visible: true } };
}

const sameLayout = (a, b) => JSON.stringify(a) === JSON.stringify(b);

/**
 * The applier around one editor controller (`mountHudEditor`'s answer).
 * `editor` needs `layout` (the current document) and `apply(action)`. Returns
 * `{ handle(command) -> { ok, said } }`. It remembers its own changes so Undo
 * and Redo can answer.
 */
export function createChatLayout(editor) {
  const past = [];
  const future = [];

  function remember(id, before, after) {
    past.push({ id, before, after });
    if (past.length > HISTORY_LIMIT) past.shift();
    future.length = 0;
  }

  function setWhole(layout, note) {
    const result = editor.apply({ type: "replaceLayout", layout, note });
    return result && result.changed;
  }

  function handle(command) {
    const plan = actionFor(command);
    if (plan.said) return { ok: false, said: cut(plan.said) };
    // A mode taking back its own change (2026-12-30): only the commands it
    // names, newest first, and only while nothing of the owner's lies on top.
    if (plan.history === "undo_mode") {
      const mine = new Set(plan.targets);
      let done = 0;
      while (past.length) {
        const entry = past[past.length - 1];
        if (!mine.has(entry.id) || !sameLayout(editor.layout, entry.after)) break;
        if (!setWhole(entry.before, "Put the layout back.")) break;
        future.push(past.pop());
        done += 1;
      }
      if (done) return { ok: true, said: "Put the layout back as it was." };
      return {
        ok: false,
        said: past.some((entry) => mine.has(entry.id))
          ? "The layout was changed another way since, so I left it as it is."
          : "I have no layout change of mine to take back.",
      };
    }
    if (plan.history === "undo") {
      const entry = past.pop();
      if (!entry) return { ok: false, said: "I have no layout change of mine to take back." };
      if (!sameLayout(editor.layout, entry.after)) {
        return {
          ok: false,
          said: "The layout was changed another way since, so I left it as it is.",
        };
      }
      if (!setWhole(entry.before, "Put the layout back.")) {
        return { ok: false, said: "I could not put the layout back." };
      }
      future.push(entry);
      return { ok: true, said: "Put the layout back as it was." };
    }
    if (plan.history === "redo") {
      const entry = future.pop();
      if (!entry) return { ok: false, said: "I have no layout change to do again." };
      if (!sameLayout(editor.layout, entry.before)) {
        return {
          ok: false,
          said: "The layout was changed another way since, so I left it as it is.",
        };
      }
      if (!setWhole(entry.after, "Did the change again.")) {
        return { ok: false, said: "I could not do that again." };
      }
      past.push(entry);
      return { ok: true, said: "Did the change again." };
    }
    const before = editor.layout;
    const result = editor.apply(plan.action);
    if (!result) return { ok: false, said: "The screen did not take that." };
    if (result.refused) return { ok: false, said: cut(result.note || "The screen refused that.") };
    if (!result.changed) return { ok: true, said: cut(result.note || "Nothing needed to change.") };
    remember(command.id, before, editor.layout);
    if (plan.action.type === "usePreset") return { ok: true, said: cut(`Switched to the ${plan.layoutName} layout.`) };
    const label = LABEL.get(plan.action.id);
    if (plan.action.type === "moveCard") return { ok: true, said: cut(`Moved ${label} to ${plan.where}.`) };
    if (plan.action.type === "setVisible") {
      return { ok: true, said: cut(`${label} is ${plan.action.visible ? "shown" : "hidden"}.`) };
    }
    return { ok: true, said: cut(result.note || `Changed the size of ${label}.`) };
  }

  return { handle, get depth() { return past.length; } };
}

/**
 * Wire it to the page. Everything it needs is passed in so a test can drive it
 * without a shell:
 *   getEditor()       the mounted editor controller, or null while it mounts
 *   readCommands()    -> [{id, verb, card, region, size}] waiting for the desktop
 *   answer(id,ok,said) tell Atlas what this screen did
 *   onEvent(fn)       the event stream's raw frames ({kind, id, data})
 * Returns `{ check, stop }`. `check()` reads and applies whatever is waiting;
 * it runs once now and again each time the `ui` doorbell rings. Each command
 * is answered once, in the order it arrived.
 */
export function mountChatLayout({ getEditor, readCommands, answer, onEvent }) {
  const handled = new Set();
  let applier = null;
  let busy = null;
  let again = false;
  let stopped = false;

  async function run() {
    const editor = getEditor();
    if (!editor) return;
    if (!applier || applier.editor !== editor) applier = { editor, ...createChatLayout(editor) };
    let waiting = [];
    try {
      waiting = await readCommands();
    } catch {
      return;                       // the PC is not answering: nothing to apply
    }
    for (const command of Array.isArray(waiting) ? waiting : []) {
      if (stopped) return;
      const id = command && typeof command.id === "string" ? command.id : "";
      if (!id || handled.has(id)) continue;
      handled.add(id);
      let outcome;
      try {
        outcome = applier.handle(command);
      } catch {
        outcome = { ok: false, said: "The screen could not do that." };
      }
      try {
        await answer(id, outcome.ok, outcome.said);
      } catch { /* Atlas will say the screen did not answer; the change stands */ }
    }
  }

  function check() {
    if (busy) {
      again = true;                 // a bell rang mid-run: read once more after it
      return busy;
    }
    busy = run().finally(() => {
      busy = null;
      if (again && !stopped) { again = false; check(); }
    });
    return busy;
  }

  const off = typeof onEvent === "function"
    ? onEvent((frame) => { if (frame && frame.kind === "ui") check(); })
    : null;
  return {
    check,
    stop() { stopped = true; if (typeof off === "function") off(); },
  };
}

