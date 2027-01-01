/**
 * "Close that", "go back", "scroll down", "type hello", "press History": the
 * owner drives Atlas's OWN windows by voice or chat (backend/
 * jarvis_own_screen.py, 2026-12-30). The PC only names what was asked, in
 * X-Jarvis-Route's `screen_control`; this file does it, and only here.
 *
 * WHAT MAY BE TOUCHED IS AN ALLOW-LIST, written in the pages:
 *   pressed   [role="tab"], a fold-out's <summary>, and [data-voice-press]
 *   typed in  a text box marked [data-voice-type], never a password box
 * Nothing inside an approval card or [data-no-voice] is ever either. Typing
 * only fills the box: nothing is sent. Nothing is done while the link to the
 * PC is stale.
 *
 * ACROSS WINDOWS the Atlas bar (which hears the words) asks the Settings,
 * Brain and Story desk windows over a BroadcastChannel - in memory only, so
 * typed words are never written to disk. The window the owner used last, and
 * that is on screen, does it; otherwise the bar does.
 */

export const CHANNEL = "atlas.screen";
export const MAX_ACTIONS = 3;
export const WINDOW_NAMES = {
  quickbar: "the Atlas bar",
  settings: "Settings",
  brain: "the Brain",
  stories: "the Story desk",
};
const NAMED = { settings: "settings", brain: "brain", "story desk": "stories" };

export const STALE_LINE = "Not done: Atlas has lost the live link to the PC, so it is not touching the screen.";

const PRESSABLE = '[role="tab"], summary, [data-voice-press]';
const TYPABLE = "textarea[data-voice-type], input[data-voice-type]";
const OFF_LIMITS = "[data-no-voice], #approval, .approval";

/** The route's actions, checked again. Anything else is dropped. */
export function parseScreenRoute(route) {
  const list = route && Array.isArray(route.screen_control) ? route.screen_control : [];
  const out = [];
  for (const raw of list.slice(0, MAX_ACTIONS)) {
    if (!raw || typeof raw !== "object") continue;
    const { action } = raw;
    if (action === "close") {
      out.push(typeof raw.name === "string" && NAMED[raw.name] ? { action, name: raw.name } : { action });
    } else if (action === "back") {
      out.push({ action });
    } else if (action === "scroll" && ["up", "down", "top", "bottom"].includes(raw.dir)) {
      out.push({ action, dir: raw.dir });
    } else if (action === "type" && typeof raw.text === "string" && raw.text && raw.text.length <= 300) {
      out.push({ action, text: raw.text });
    } else if (action === "press" && typeof raw.name === "string" && raw.name && raw.name.length <= 40) {
      out.push({ action, name: raw.name });
    }
  }
  return out;
}

/** A control's words, for matching: no badge counts, case or punctuation. */
export function plainLabel(text) {
  return String(text || "")
    .toLowerCase()
    .replace(/[·(]?\s*\d+\s*\)?$/u, "")
    .replace(/[^\p{L}\p{N} ]+/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

const allowedHere = (el) => !el.closest(OFF_LIMITS) && !el.disabled;

const onScreen = (el) => (el.getClientRects ? el.getClientRects().length > 0 : true)
  && !el.closest("[hidden], [inert]");

export function typableBox(el) {
  if (!el || !el.matches || !el.matches(TYPABLE)) return false;
  const type = String(el.getAttribute("type") || "text").toLowerCase();
  if (el.matches("input") && !["text", "search"].includes(type)) return false;
  return allowedHere(el) && !el.readOnly && onScreen(el);
}

/** While a pop-up is open, nothing behind it is pressed or typed into. */
const front = (doc) => [...doc.querySelectorAll("dialog[open]")].pop() || doc;

function pressables(doc) {
  return [...front(doc).querySelectorAll(PRESSABLE)].filter((el) => allowedHere(el) && onScreen(el));
}

const labelOf = (el) => plainLabel(el.getAttribute("data-voice-press")
  || el.getAttribute("aria-label") || el.textContent);

/** An open pop-up of this window: {el, close()} or null. */
function openPanel(doc, extra = []) {
  for (const panel of extra) {
    if (panel.isOpen()) return panel;
  }
  const dialog = [...doc.querySelectorAll("dialog[open]")]
    .filter((d) => !d.closest(OFF_LIMITS)).pop();
  if (dialog) return { close: () => dialog.close() };
  const button = [...doc.querySelectorAll("[data-voice-close]")]
    .filter((b) => allowedHere(b) && onScreen(b)).pop();
  if (button) return { close: () => button.click() };
  return null;
}

/** The biggest thing that scrolls (inside an open pop-up first). */
function scroller(doc) {
  const win = doc.defaultView;
  const root = doc.querySelector("dialog[open]") || doc.body;
  let best = null;
  let area = 0;
  for (const el of [doc.scrollingElement, ...root.querySelectorAll("*")]) {
    if (!el || el.scrollHeight <= el.clientHeight + 4 || !onScreen(el)) continue;
    if (el !== doc.scrollingElement && win
        && !/(auto|scroll)/.test(win.getComputedStyle(el).overflowY)) continue;
    if (el.matches && el.matches("textarea, input")) continue;
    const size = el.clientHeight * el.clientWidth;
    if (size > area) [best, area] = [el, size];
  }
  return best;
}

/**
 * One window's memory and hands. `panels` are the window's own drawers
 * ({isOpen, close}); `closeWindow` closes (hides) the window.
 */
export function createScreen({ doc, label, closeWindow, panels = [], now = () => Date.now() }) {
  const state = { focusedAt: 0, boxAt: 0, box: null, tabs: [], replaying: false };
  const where = WINDOW_NAMES[label] || "this window";

  const win = doc.defaultView;
  if (win) {
    win.addEventListener("focus", () => { state.focusedAt = now(); });
    if (doc.hasFocus && doc.hasFocus()) state.focusedAt = now();
  }
  doc.addEventListener("focusin", (event) => {
    if (typableBox(event.target)) {
      state.box = event.target;
      state.boxAt = now();
    }
  });
  // Which tab was open before, so "go back" can return to it.
  doc.addEventListener("click", (event) => {
    if (state.replaying) return;
    const tab = event.target.closest && event.target.closest('[role="tab"]');
    const list = tab && tab.closest('[role="tablist"]');
    const was = list && list.querySelector('[role="tab"][aria-selected="true"]');
    if (was && was !== tab) state.tabs = [...state.tabs, was].slice(-20);
  }, true);

  function theBox() {
    const root = front(doc);
    const here = (el) => typableBox(el) && (root === doc || root.contains(el));
    if (here(doc.activeElement)) return doc.activeElement;
    if (here(state.box)) return state.box;
    const all = [...root.querySelectorAll(TYPABLE)].filter(typableBox);
    return all.length === 1 ? all[0] : null;
  }

  function type(text) {
    const box = theBox();
    if (!box) return { ok: false, line: "Nothing was typed: click or tap a text box first." };
    const value = String(box.value || "");
    const start = Number.isInteger(box.selectionStart) ? box.selectionStart : value.length;
    const end = Number.isInteger(box.selectionEnd) ? box.selectionEnd : start;
    const before = value.slice(0, start);
    const gap = before && !/\s$/.test(before) ? " " : "";
    const next = before + gap + text + value.slice(end);
    if (box.maxLength > 0 && next.length > box.maxLength) {
      return { ok: false, line: "Nothing was typed: it is too long for that box." };
    }
    box.value = next;
    const at = before.length + gap.length + text.length;
    if (box.setSelectionRange) box.setSelectionRange(at, at);
    // "input" only, so the box grows and searches filter. Never "change",
    // Enter or a submit: nothing is sent.
    const Make = (win && win.Event) || Event;
    box.dispatchEvent(new Make("input", { bubbles: true }));
    return { ok: true, line: `Typed it into the box in ${where}. It has not been sent.` };
  }

  function press(name) {
    const want = plainLabel(name);
    const all = pressables(doc);
    let found = all.filter((el) => labelOf(el) === want);
    if (!found.length) found = all.filter((el) => labelOf(el).startsWith(`${want} `));
    if (!want || !found.length) {
      return { ok: false, line: `Nothing was pressed: there is no ordinary button called "${name}" in ${where}.` };
    }
    if (found.length > 1) {
      return { ok: false, line: `Nothing was pressed: more than one button in ${where} is called "${name}".` };
    }
    found[0].click();
    return { ok: true, line: `Pressed "${name}" in ${where}.` };
  }

  function scroll(dir) {
    const el = scroller(doc);
    if (!el) return { ok: false, line: `Nothing to scroll in ${where}.` };
    const step = Math.max(80, Math.round(el.clientHeight * 0.8));
    if (dir === "top") el.scrollTo({ top: 0 });
    else if (dir === "bottom") el.scrollTo({ top: el.scrollHeight });
    else el.scrollBy({ top: dir === "up" ? -step : step });
    return { ok: true, line: `Scrolled ${dir === "top" || dir === "bottom" ? `to the ${dir}` : dir} in ${where}.` };
  }

  function close(action) {
    const panel = openPanel(doc, panels);
    if (panel && !action.name) {
      panel.close();
      return { ok: true, line: `Closed the pop-up in ${where}.` };
    }
    if (!closeWindow) return { ok: false, line: `Nothing to close in ${where}.` };
    closeWindow();
    return { ok: true, line: `Closed ${where}.` };
  }

  function back() {
    const panel = openPanel(doc, panels);
    if (panel) {
      panel.close();
      return { ok: true, line: `Closed the pop-up in ${where}.` };
    }
    while (state.tabs.length) {
      const tab = state.tabs.pop();
      if (tab.isConnected !== false && allowedHere(tab) && onScreen(tab)) {
        state.replaying = true;
        try { tab.click(); } finally { state.replaying = false; }
        return { ok: true, line: `Went back to "${labelOf(tab)}" in ${where}.` };
      }
    }
    return { ok: false, line: `There is nothing to go back to in ${where}. Say "close that" to close it.` };
  }

  return {
    label,
    get focusedAt() { return state.focusedAt; },
    get boxAt() { return state.box ? state.boxAt : 0; },
    hasPanel: () => Boolean(openPanel(doc, panels)),
    run(action) {
      try {
        if (action.action === "type") return type(action.text);
        if (action.action === "press") return press(action.name);
        if (action.action === "scroll") return scroll(action.dir);
        if (action.action === "back") return back();
        if (action.action === "close") return close(action);
      } catch { /* said below */ }
      return { ok: false, line: `That did not work in ${where}. Nothing was changed.` };
    },
  };
}

/** For Settings, the Brain and the Story desk: answer the bar. */
export function serveScreen(screen, { channel, isVisible }) {
  channel.addEventListener("message", async (event) => {
    const msg = event.data || {};
    if (msg.kind === "who") {
      let visible = false;
      try { visible = Boolean(await isVisible()); } catch { /* not asked */ }
      channel.postMessage({
        kind: "here", id: msg.id, label: screen.label, visible,
        focusedAt: screen.focusedAt, boxAt: screen.boxAt,
      });
    } else if (msg.kind === "do" && msg.label === screen.label) {
      const [action] = parseScreenRoute({ screen_control: [msg.action] });
      if (action) channel.postMessage({ kind: "done", id: msg.id, ...screen.run(action) });
    }
  });
}

/**
 * For the Atlas bar: pick the window and say what happened.
 * `local` is the bar's own screen; `stale()` is the link's state.
 */
export function createScreenRunner({ local, channel, stale, say, waitMs = 250 }) {
  let next = 0;
  const wait = () => new Promise((resolve) => setTimeout(resolve, waitMs));

  async function ask(message, keep) {
    const replies = [];
    const id = `${Date.now()}.${(next += 1)}`;
    const hear = (event) => {
      const msg = event.data || {};
      if (msg.id === id && msg.kind === keep) replies.push(msg);
    };
    channel.addEventListener("message", hear);
    channel.postMessage({ ...message, id });
    await wait();
    channel.removeEventListener("message", hear);
    return replies;
  }

  async function one(action) {
    // The bar's own open drawer comes first.
    if (!action.name && local.hasPanel() && action.action !== "type") return local.run(action);
    const seen = (await ask({ kind: "who" }, "here")).filter((r) => r.visible);
    const by = action.action === "type" ? "boxAt" : "focusedAt";
    let others = seen.sort((a, b) => (b[by] || 0) - (a[by] || 0));
    if (action.name && action.action === "close") {
      others = others.filter((r) => r.label === NAMED[action.name]);
      if (!others.length) return { ok: false, line: `${WINDOW_NAMES[NAMED[action.name]]} is not open.` };
    }
    // Typing goes to another window only when a box there was in use.
    const target = others.find((r) => action.action !== "type" || r.boxAt);
    if (!target) return local.run(action);
    const [done] = await ask({ kind: "do", label: target.label, action }, "done");
    return done || { ok: false, line: `${WINDOW_NAMES[target.label] || "That window"} did not answer. Nothing was done.` };
  }

  let queue = Promise.resolve();
  return function run(route) {
    const actions = parseScreenRoute(route);
    if (!actions.length) return queue;
    queue = queue.then(async () => {
      for (const action of actions) {
        if (stale()) {
          say(STALE_LINE);
          return;
        }
        const { line } = await one(action);
        say(line);
      }
    }).catch(() => say("That did not work. Nothing was changed."));
    return queue;
  };
}

/** The window's own name and visibility, from Tauri. */
export function tauriWindow() {
  const api = globalThis.__TAURI__ && globalThis.__TAURI__.window;
  return api ? api.getCurrentWindow() : null;
}

/** One line at the bottom of Settings, Brain and Story desk. */
export function installScreenTarget({ doc = globalThis.document } = {}) {
  const current = tauriWindow();
  if (!current || typeof BroadcastChannel !== "function") return null;
  const invoke = globalThis.__TAURI__.core.invoke;
  const screen = createScreen({
    doc,
    label: current.label,
    closeWindow: () => { invoke("screen_close_window").catch(() => {}); },
  });
  serveScreen(screen, {
    channel: new BroadcastChannel(CHANNEL),
    isVisible: async () => (await current.isVisible()) && !(await current.isMinimized()),
  });
  return screen;
}
