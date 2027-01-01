/**
 * Edit mode (the owner's pick, 2026-12-30): an Edit button on Settings and the
 * Brain. While it is on, every non-essential card shows Pin and Hide, and a
 * list at the top shows what is pinned and "Hidden (n)" with a way back.
 *
 * It only tidies, like "Show or hide menus" (menu-visibility.js, the same
 * stored lists): nothing is turned off and nothing is sent. Essential cards
 * (Stop, approvals, security, privacy and the rest of NEVER_HIDE) get no
 * buttons. A pinned card moves to the top of its page; a comment marks its
 * old place so unpinning puts it back.
 */

import { WORDS, menu, pinnable, titleOf, isGroupId, GROUPS, MENUS } from "./menu-visibility.js";

/** Set by the Atlas bar when the owner says "edit mode". */
export const EDIT_KEY = "jarvis.menus.edit";
const EDIT_FRESH_MS = 30_000;

const button = (doc, words, label, onClick, cls = "btn ghost small") => {
  const b = doc.createElement("button");
  b.type = "button";
  b.className = cls;
  b.textContent = words;
  if (label) b.setAttribute("aria-label", label);
  b.addEventListener("click", onClick);
  return b;
};

/** The ids the owner hid, as the list shows them: a hidden group is one line. */
export function hiddenIds(state, app = "desktop") {
  const groups = GROUPS.map((g) => g.id).filter((id) => state.hidden.has(id));
  const covered = (m) => m.group && state.hidden.has(m.group);
  const menus = MENUS.filter((m) => m.hide && m.apps.includes(app)
    && state.hidden.has(m.id) && !covered(m)).map((m) => m.id);
  return [...groups, ...menus];
}

/** Move pinned cards to the top, and put unpinned ones back. */
export function placePins({ doc, state, cardFor, topOf }) {
  const pinned = new Set(state.pinned);
  for (const card of doc.querySelectorAll("[data-pinned]")) {
    if (pinned.has(card.dataset.pinned) || !card.pinHome) continue;
    card.pinHome.replaceWith(card);
    card.pinHome = null;
    delete card.dataset.pinned;
  }
  // Oldest first, each put at the top, so the newest ends up first.
  for (const id of [...state.pinned].reverse()) {
    const card = cardFor(id);
    if (!card) continue;
    if (!card.pinHome) {
      card.pinHome = doc.createComment(`pinned: ${id}`);
      card.before(card.pinHome);
    }
    card.dataset.pinned = id;
    const top = topOf(card);
    top.parent.insertBefore(card, top.before);
  }
}

/**
 * One window's edit mode.
 * `toggleHost` gets the Edit button; `panel` is an empty element at the top of
 * the page; `cardFor(id)` finds a card, `idOf(card)` names one; `refresh()`
 * repaints the window's own hiding after a change.
 */
export function installEditMode({ doc, manager, toggleHost, panel, cardFor, idOf, cards, topOf, refresh }) {
  let editing = false;

  const toggle = button(doc, WORDS.edit, "", () => set(!editing), "btn ghost small menu-edit-toggle");
  toggle.setAttribute("data-voice-press", WORDS.edit);
  toggle.setAttribute("aria-pressed", "false");
  toggleHost.append(toggle);

  function change(fn) {
    fn();
    refresh();
    paint();
  }

  function line(words, actions) {
    const li = doc.createElement("li");
    const span = doc.createElement("span");
    span.textContent = words;
    li.append(span, ...actions);
    return li;
  }

  function paintPanel() {
    panel.textContent = "";
    panel.hidden = !editing;
    if (!editing) return;
    const state = manager.getState();
    const help = doc.createElement("p");
    help.className = "note";
    help.textContent = WORDS.edit_help;
    panel.append(help);
    if (state.pinned.length) {
      const h = doc.createElement("h3");
      h.textContent = WORDS.pinned_title;
      const ul = doc.createElement("ul");
      for (const id of state.pinned) {
        const name = titleOf(id);
        ul.append(line(name, [button(doc, WORDS.unpin, `${WORDS.unpin} ${name}`,
          () => change(() => manager.unpin(id)))]));
      }
      panel.append(h, ul);
    }
    const hidden = hiddenIds(state);
    const h = doc.createElement("h3");
    h.textContent = WORDS.hidden_title.replace("{n}", hidden.length);
    const ul = doc.createElement("ul");
    for (const id of hidden) {
      const name = isGroupId(id) ? GROUPS.find((g) => g.id === id).title : titleOf(id);
      ul.append(line(name, [button(doc, WORDS.show, `${WORDS.show} ${name}`,
        () => change(() => manager.show(id)))]));
    }
    panel.append(h, ul);
  }

  function paintCards() {
    for (const old of doc.querySelectorAll(".menu-edit-tools")) old.remove();
    if (!editing) return;
    for (const card of cards()) {
      const id = idOf(card);
      const m = id && menu(id);
      if (!m || !m.hide || !m.apps.includes("desktop")) continue;
      const name = m.title;
      const tools = doc.createElement("div");
      tools.className = "menu-edit-tools";
      if (pinnable(m)) {
        const on = manager.getState().pinned.includes(id);
        const words = on ? WORDS.unpin : WORDS.pin;
        tools.append(button(doc, words, `${words} ${name}`,
          () => change(() => (on ? manager.unpin(id) : manager.pin(id)))));
      }
      tools.append(button(doc, WORDS.hide, `${WORDS.hide} ${name}`,
        () => change(() => manager.hide(id))));
      card.prepend(tools);
    }
  }

  function paint() {
    placePins({ doc, state: manager.getState(), cardFor, topOf });
    paintPanel();
    paintCards();
  }

  function set(on) {
    editing = on;
    doc.body.classList.toggle("menu-editing", on);
    toggle.textContent = on ? WORDS.done_editing : WORDS.edit;
    toggle.setAttribute("aria-pressed", String(on));
    paint();
    if (on && panel.scrollIntoView) panel.scrollIntoView({ block: "nearest" });
  }

  /** "edit mode" said or typed in the Atlas bar. */
  function takeRequest(storage) {
    try {
      const at = Number(storage.getItem(EDIT_KEY));
      if (at && Date.now() - at < EDIT_FRESH_MS) {
        storage.removeItem(EDIT_KEY);
        set(true);
      }
    } catch { /* no storage: the button still works */ }
  }

  paint();
  return { set, paint, takeRequest, get editing() { return editing; } };
}
