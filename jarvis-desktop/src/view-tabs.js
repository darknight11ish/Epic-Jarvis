/**
 * view-tabs.js - tabs inside one Brain view (the owner's screen rework of
 * 2026-12-30: Memory, Work and Help).
 *
 * A view that has tabs carries a `.view-tabs` bar of buttons with
 * `data-tab-pick`, and each card says which tab it is on with `data-tab`. A
 * card with no `data-tab` is on every tab (a fact's "About" box, which opens
 * from whichever tab the owner is on).
 *
 * Nothing is removed: a card on another tab is only out of sight, so it keeps
 * updating, and anything that wants to scroll to it calls `revealInTabs`
 * first. The hiding uses its own class, never `hidden`, which "Show or hide
 * menus" owns.
 */

const OFF = "tab-off";

/** The tab keys of a view's bar, in the order drawn. */
export function tabKeys(view) {
  return [...view.querySelectorAll(".view-tabs [data-tab-pick]")].map((b) => b.dataset.tabPick);
}

/** Shows one tab of a view. An unknown key changes nothing. */
export function selectTab(view, key) {
  if (!view || !tabKeys(view).includes(key)) return;
  view.dataset.tab = key;
  for (const b of view.querySelectorAll(".view-tabs [data-tab-pick]")) {
    b.setAttribute("aria-pressed", String(b.dataset.tabPick === key));
  }
  for (const part of view.querySelectorAll("[data-tab]:not(.view)")) {
    part.classList.toggle(OFF, part.dataset.tab !== key);
  }
}

const button = (view, key) => view?.querySelector(`.view-tabs [data-tab-pick="${key}"]`);
const parts = (view, key) => [...view.querySelectorAll(`[data-tab="${key}"]:not(.view)`)];

/**
 * Puts a small count on a tab that holds something waiting for the owner, or
 * takes it off (0). The number is read out with the tab's name.
 */
export function setTabMark(view, key, count) {
  const b = button(view, key);
  if (!b) return;
  let mark = b.querySelector(".tab-mark");
  if (!count) {
    mark?.remove();
    b.removeAttribute("aria-label");
    return;
  }
  if (!mark) {
    mark = document.createElement("span");
    mark.className = "tab-mark";
    mark.setAttribute("aria-hidden", "true");
    b.append(mark);
  }
  mark.textContent = String(count);
  const name = b.firstChild.textContent.trim();
  b.setAttribute("aria-label", `${name}, ${count} waiting for you`);
}

/** Shows the first tab with something waiting; false when there is none. */
export function selectMarkedTab(view) {
  const b = view?.querySelector(".view-tabs button:not([hidden]) .tab-mark")?.parentElement;
  if (!b) return false;
  selectTab(view, b.dataset.tabPick);
  return true;
}

/**
 * A tab whose cards are all hidden ("Show or hide menus") is not offered. If
 * it was the one on screen, the first tab still offered takes its place.
 */
function syncTabs(view) {
  for (const key of tabKeys(view)) {
    const cards = parts(view, key);
    const b = button(view, key);
    const none = cards.length > 0 && cards.every((c) => c.hidden);
    if (b.hidden !== none) b.hidden = none;
  }
  if (button(view, view.dataset.tab)?.hidden) {
    const next = view.querySelector(".view-tabs [data-tab-pick]:not([hidden])");
    if (next) selectTab(view, next.dataset.tabPick);
  }
}

/** Switches to the tab that holds `element`, so it can be scrolled to. */
export function revealInTabs(element) {
  const part = element?.closest?.("[data-tab]:not(.view)");
  if (!part) return;
  selectTab(part.closest(".view"), part.dataset.tab);
}

/** Wires every tab bar under `root` and shows each one's first tab. */
export function wireViewTabs(root) {
  for (const bar of root.querySelectorAll(".view-tabs")) {
    const view = bar.closest(".view");
    for (const b of bar.querySelectorAll("[data-tab-pick]")) {
      b.addEventListener("click", () => selectTab(view, b.dataset.tabPick));
    }
    const first = bar.querySelector("[data-tab-pick]");
    if (first) selectTab(view, first.dataset.tabPick);
    // Cards are hidden and shown by the `hidden` attribute (menu visibility).
    new MutationObserver(() => syncTabs(view))
      .observe(view, { subtree: true, attributes: true, attributeFilter: ["hidden"] });
    syncTabs(view);
  }
}
