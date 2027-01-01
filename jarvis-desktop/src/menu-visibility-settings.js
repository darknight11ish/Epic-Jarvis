/**
 * menu-visibility-settings.js - renders the "Show or hide menus" card in
 * Settings, handles card hiding and collapsing, jump-link filtering, and
 * deep-link visit banners (docs/MENU-VISIBILITY-DESIGN.md).
 */

import {
  createMenuManager,
  WORDS,
  GROUPS,
  MENUS,
  members,
  isGroupId,
  titleOf,
  menu,
  known,
  has,
} from "./menu-visibility.js";
import { EDIT_KEY, installEditMode } from "./menu-edit.js";

const $ = (id) => document.getElementById(id);

export const menuManager = createMenuManager();

function createSwitchRow(title, about, checked, onChange, { indent = 0, key = "" } = {}) {
  const row = document.createElement("div");
  row.className = "menu-switch-row";
  if (indent) row.style.paddingLeft = `${indent}px`;

  const textCol = document.createElement("div");
  textCol.className = "menu-switch-text";

  const label = document.createElement("label");
  label.className = "menu-switch-label";

  const input = document.createElement("input");
  input.type = "checkbox";
  input.role = "switch";
  input.checked = checked;
  input.setAttribute("aria-checked", String(checked));
  // A stable id per switch, so a rebuild can put the keyboard back where it
  // was (see renderMenuList). Menu and group ids are unique in the catalogue,
  // so these are unique on the page.
  if (key) input.id = `menu-switch-${key}`;
  input.addEventListener("change", () => {
    input.setAttribute("aria-checked", String(input.checked));
    onChange(input.checked);
  });

  const span = document.createElement("span");
  span.className = "menu-switch-title";
  span.textContent = title;

  label.appendChild(input);
  label.appendChild(span);
  textCol.appendChild(label);

  if (about) {
    const desc = document.createElement("p");
    desc.className = "note menu-switch-desc";
    desc.textContent = about;
    textCol.appendChild(desc);
  }

  row.appendChild(textCol);
  return row;
}

export function renderMenuList() {
  const container = $("menu-visibility-list");
  if (!container) return;

  // Where the keyboard was, before the rebuild throws it away. Toggling one
  // switch re-renders this whole list, and every row afterwards is a NEW
  // element, so without this the toggle drops focus onto <body> and a keyboard
  // user loses their place on every single flip. The same idiom Settings uses
  // for the rows it rebuilds in place (`scRestoreFocusId`, settings.js).
  // Only a control inside this list is restored: a re-render triggered from
  // elsewhere (the storage event) must not steal focus from wherever the owner
  // has moved on to.
  const here = document.activeElement;
  const focusedId = here && container.contains(here) ? here.id : "";
  container.innerHTML = "";

  const state = menuManager.getState();
  const count = menuManager.hiddenCount();

  // Hidden count line
  const countLine = document.createElement("p");
  countLine.className = "note menu-count-line";
  countLine.setAttribute("aria-live", "polite");
  countLine.textContent =
    count === 0
      ? WORDS.none_hidden
      : count === 1
      ? WORDS.hidden_speech_one
      : WORDS.hidden_speech_many.replace("{n}", count);
  container.appendChild(countLine);

  // 1. Feature groups
  for (const group of GROUPS) {
    const mems = members(group.id, "desktop");
    if (mems.length === 0) continue;

    const groupFieldset = document.createElement("fieldset");
    groupFieldset.className = "menu-visibility-group";

    const legend = document.createElement("legend");
    legend.textContent = group.title;
    groupFieldset.appendChild(legend);

    const groupShown =
      !state.hidden.has(group.id) && mems.some((id) => !menuManager.isHidden(id));
    const groupAbout = WORDS.group_hides.replace(
      "{members}",
      mems.map((id) => menu(id)?.title).filter(Boolean).join(", ")
    );

    const groupRow = createSwitchRow(group.title, groupAbout, groupShown, (on) => {
      if (on) menuManager.show(group.id);
      else menuManager.hide(group.id);
      applyVisibility();
      renderMenuList();
    }, { key: group.id });
    groupFieldset.appendChild(groupRow);

    for (const memId of mems) {
      const m = menu(memId);
      if (!m) continue;
      const memRow = createSwitchRow(
        m.title,
        m.about,
        !menuManager.isHidden(memId),
        (on) => {
          if (on) menuManager.show(memId);
          else menuManager.hide(memId);
          applyVisibility();
          renderMenuList();
        },
        { indent: m.parent && mems.includes(m.parent) ? 24 : 12, key: memId }
      );
      groupFieldset.appendChild(memRow);
    }

    container.appendChild(groupFieldset);
  }

  // 2. Standalone Settings cards
  const settingsRows = MENUS.filter(
    (m) => has(m, "desktop") && m.hide && m.area === "settings" && !m.group
  );
  if (settingsRows.length > 0) {
    const fs = document.createElement("fieldset");
    fs.className = "menu-visibility-group";
    const legend = document.createElement("legend");
    legend.textContent = "Settings";
    fs.appendChild(legend);

    for (const m of settingsRows) {
      const row = createSwitchRow(
        m.title,
        m.about,
        !menuManager.isHidden(m.id),
        (on) => {
          if (on) menuManager.show(m.id);
          else menuManager.hide(m.id);
          applyVisibility();
          renderMenuList();
        },
        { key: m.id }
      );
      fs.appendChild(row);
    }
    container.appendChild(fs);
  }

  // 3. Standalone Brain items
  const brainRows = MENUS.filter(
    (m) => has(m, "desktop") && m.hide && m.area === "brain" && !m.group
  );
  if (brainRows.length > 0) {
    const fs = document.createElement("fieldset");
    fs.className = "menu-visibility-group";
    const legend = document.createElement("legend");
    legend.textContent = "Brain";
    fs.appendChild(legend);

    for (const m of brainRows) {
      const row = createSwitchRow(
        m.title,
        m.about,
        !menuManager.isHidden(m.id),
        (on) => {
          if (on) menuManager.show(m.id);
          else menuManager.hide(m.id);
          applyVisibility();
          renderMenuList();
        },
        { key: m.id }
      );
      fs.appendChild(row);
    }
    container.appendChild(fs);
  }

  // 4. Buttons outside Settings and Brain (the chat bar's Dictate and Tidy up).
  const buttonRows = MENUS.filter(
    (m) => has(m, "desktop") && m.hide && m.area === "entry" && !m.group
  );
  if (buttonRows.length > 0) {
    const fs = document.createElement("fieldset");
    fs.className = "menu-visibility-group";
    const legend = document.createElement("legend");
    legend.textContent = "Buttons";
    fs.appendChild(legend);

    for (const m of buttonRows) {
      const row = createSwitchRow(
        m.title,
        m.about,
        !menuManager.isHidden(m.id),
        (on) => {
          if (on) menuManager.show(m.id);
          else menuManager.hide(m.id);
          applyVisibility();
          renderMenuList();
        },
        { key: m.id }
      );
      fs.appendChild(row);
    }
    container.appendChild(fs);
  }

  // Put the keyboard back on the switch the owner just flipped. Done last, so
  // the whole list is in the document before focus moves.
  if (focusedId) document.getElementById(focusedId)?.focus();
}

/**
 * A card that is not hidden is marked `false` rather than left unmarked, so
 * "this card is not hidden by a menu" is a fact the search can read - see the
 * note in `applyVisibility` below and `settings-search.js`.
 */
export function markMenuHidden(card, hidden) {
  card.dataset.menuHidden = hidden ? "true" : "false";
  if (hidden) card.hidden = true;
  else if (!document.body.classList.contains("searching")) card.hidden = false;
}

export function applyVisibility() {
  const cards = document.querySelectorAll("section.card");
  for (const card of cards) {
    const mid = card.dataset.menuId || (card.id ? `settings.${card.id}` : null);
    if (!mid || !known(mid, "desktop")) continue;

    // THE MENU'S DECISION IS RECORDED, NOT ONLY APPLIED (settings search,
    // 2026-10-09). `settings-search.js` filters by setting `hidden` too, and
    // these are two different reasons for the same attribute: a card the
    // owner hid must not come back because it happens to match a search, and
    // must still be hidden after the search is cleared. So the menu writes
    // its answer to `data-menu-hidden` and touches `hidden` only while no
    // search is on - the search's own pass reads the attribute and leaves it
    // alone. `markMenuHidden` is that one place.
    markMenuHidden(card, menuManager.isHidden(mid));

    const m = menu(mid);
    if (m && m.collapse) {
      if (menuManager.isCollapsed(mid)) {
        card.classList.add("card-collapsed");
      } else if (!card.dataset.searchWasCollapsed) {
        // ...and a card the SEARCH opened stays open until the box is empty,
        // or folding it here would hide the row that just matched.
        card.classList.remove("card-collapsed");
      }
      updateCollapseButton(card, mid);
    }
  }

  // Filter jump links
  const jumpLinks = document.querySelectorAll("#settings-jump a[href^='#']");
  for (const a of jumpLinks) {
    const targetId = a.getAttribute("href").slice(1);
    const mid = `settings.${targetId}`;
    if (known(mid, "desktop")) {
      a.hidden = menuManager.isHidden(mid);
    }
  }

  // ...and a jump row (settings.html's short groups inside a band, 2026-10-06)
  // whose every link is hidden goes with them, rather than leaving a label
  // pointing at nothing.
  for (const place of document.querySelectorAll("#settings-jump .settings-jump-place")) {
    place.hidden = ![...place.querySelectorAll("a")].some((a) => !a.hidden);
  }

  // Update "N hidden - Show" bar
  const count = menuManager.hiddenCount();
  const bar = $("menus-hidden-bar");
  const btn = $("btn-show-hidden-menus");
  if (bar && btn) {
    if (count > 0) {
      bar.hidden = false;
      btn.textContent =
        count === 1 ? WORDS.hidden_line_one : WORDS.hidden_line_many.replace("{n}", count);
    } else {
      bar.hidden = true;
    }
  }
}

function updateCollapseButton(card, mid) {
  let btn = card.querySelector(".card-collapse-toggle");
  if (!btn) {
    const h2 = card.querySelector("h2");
    if (!h2) return;
    btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn ghost btn-sm card-collapse-toggle";
    h2.after(btn);
  }
  const isCol = menuManager.isCollapsed(mid);
  btn.textContent = isCol ? WORDS.expand : WORDS.collapse;
  btn.setAttribute("aria-expanded", String(!isCol));
  btn.onclick = () => {
    if (isCol) menuManager.expand(mid);
    else menuManager.collapse(mid);
    applyVisibility();
  };
}

export function showForVisit(menuId, cardElement) {
  menuManager.showForVisit(menuId);
  applyVisibility();

  if (cardElement && !cardElement.querySelector(".menu-visit-banner")) {
    const banner = document.createElement("div");
    banner.className = "menu-visit-banner";
    banner.setAttribute("role", "status");
    banner.setAttribute("aria-live", "polite");

    const text = document.createElement("span");
    text.textContent = WORDS.visit_banner;
    banner.appendChild(text);

    const btnRow = document.createElement("div");
    btnRow.className = "row";
    btnRow.style.gap = "8px";

    const keepBtn = document.createElement("button");
    keepBtn.type = "button";
    keepBtn.className = "btn ghost btn-sm";
    keepBtn.textContent = WORDS.visit_keep;
    keepBtn.onclick = () => {
      menuManager.show(menuId);
      menuManager.clearVisit(menuId);
      banner.remove();
      applyVisibility();
      renderMenuList();
    };

    const hideBtn = document.createElement("button");
    hideBtn.type = "button";
    hideBtn.className = "btn ghost btn-sm";
    hideBtn.textContent = WORDS.visit_again;
    hideBtn.onclick = () => {
      menuManager.clearVisit(menuId);
      banner.remove();
      applyVisibility();
      renderMenuList();
    };

    btnRow.appendChild(keepBtn);
    btnRow.appendChild(hideBtn);
    banner.appendChild(btnRow);

    const h2 = cardElement.querySelector("h2");
    if (h2) h2.before(banner);
    else cardElement.prepend(banner);
  }
}

let editMode = null;

/** The Edit button, the Pinned and Hidden lists, and pinned cards on top. */
function startEditMode() {
  const host = document.querySelector(".settings-more");
  const bar = $("menus-hidden-bar");
  if (!host || !bar) return;
  const panel = document.createElement("div");
  panel.id = "menu-edit-panel";
  panel.className = "menu-edit-panel";
  panel.hidden = true;
  bar.after(panel);
  const idOf = (card) => card.dataset.menuId || (card.id ? `settings.${card.id}` : null);
  const cards = () => [...document.querySelectorAll("section.card")];
  editMode = installEditMode({
    doc: document,
    manager: menuManager,
    toggleHost: host,
    panel,
    cards,
    idOf,
    cardFor: (id) => cards().find((card) => idOf(card) === id),
    topOf: () => ({ parent: panel.parentNode, before: panel.nextSibling }),
    refresh: () => {
      applyVisibility();
      renderMenuList();
    },
  });
  editMode.takeRequest(localStorage);
}

// Initialise
function init() {
  applyVisibility();
  renderMenuList();
  startEditMode();

  $("btn-show-hidden-menus")?.addEventListener("click", () => {
    const card = $("menu-visibility");
    if (card) {
      card.scrollIntoView({ block: "start" });
      card.focus();
    }
  });

  $("menu-visibility-reset")?.addEventListener("click", () => {
    menuManager.reset();
    applyVisibility();
    renderMenuList();
    editMode?.paint();
  });

  window.addEventListener("storage", (e) => {
    if (e.key === EDIT_KEY) {
      editMode?.takeRequest(localStorage);
    } else if (e.key && e.key.startsWith("jarvis.menus.")) {
      menuManager.reload();
      applyVisibility();
      renderMenuList();
      editMode?.paint();
    }
  });
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", init);
} else {
  init();
}
