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
  }
}
