/**
 * Settings as pages: one group at a time, picked from a short list.
 *
 * WHY (the owner, 2026-12-28): Settings was one scroll of about 69 window
 * heights. The seven groups are the page's own headings, so this module adds no
 * list of its own to keep in step: a card belongs to the heading above it.
 *
 * It only marks what is off the chosen page with `data-other-group`. It never
 * touches `hidden` (that belongs to search, "More settings" and "Show or hide
 * menus"), and while the search box has words the mark is ignored (settings.css),
 * so search still finds everything. "Show all" gives back the one long page.
 */
export const KEY = "jarvis.settings.group";
export const ALL = "all";

const main = document.querySelector("main.page");
const headings = main ? [...main.querySelectorAll(":scope > h2.settings-group-heading")] : [];

if (headings.length) {
  const groups = headings.map((h) => ({ name: h.textContent.trim(), nodes: [h] }));
  let at = -1;
  for (const node of main.children) {
    const head = headings.indexOf(node);
    if (head >= 0) { at = head; continue; }
    // What follows the last group but is not a setting (scripts) stays put.
    if (at >= 0 && node.tagName !== "SCRIPT") groups[at].nodes.push(node);
  }

  const rail = document.createElement("nav");
  rail.className = "settings-rail";
  rail.setAttribute("aria-label", "Settings pages");
  const buttons = [...groups.map((g) => g.name), "Show all"].map((name, i) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = name;
    b.addEventListener("click", () => {
      const box = document.querySelector("#settings-search input");
      if (box && box.value) {
        box.value = "";
        box.dispatchEvent(new Event("input", { bubbles: true }));
      }
      choose(i === groups.length ? ALL : name);
      window.scrollTo(0, 0);
    });
    rail.append(b);
    return b;
  });
  main.before(rail);

  function choose(name) {
    const chosen = groups.some((g) => g.name === name) ? name : ALL;
    for (const g of groups) {
      const off = chosen !== ALL && g.name !== chosen;
      for (const node of g.nodes) node.toggleAttribute("data-other-group", off);
    }
    buttons.forEach((b, i) => {
      const on = chosen === ALL ? i === groups.length : groups[i]?.name === chosen;
      if (on) b.setAttribute("aria-current", "page");
      else b.removeAttribute("aria-current");
    });
    document.body.classList.toggle("settings-grouped", chosen !== ALL);
    try { localStorage.setItem(KEY, chosen); } catch { /* not kept: fine */ }
  }

  /** Open the page holding `target`, so a jump to it lands on something. */
  function reveal(target) {
    if (!target || !document.body.classList.contains("settings-grouped")) return;
    const g = groups.find((x) => x.nodes.some((n) => n === target || n.contains(target)));
    if (g) choose(g.name);
  }
  window.atlasRevealSetting = reveal;

  const fromHash = () => {
    const target = document.getElementById(location.hash.slice(1));
    if (!target) return;
    reveal(target);
    target.scrollIntoView({ block: "start" });
  };
  let saved = null;
  try { saved = localStorage.getItem(KEY); } catch { /* first page */ }
  choose(saved || groups[0].name);
  window.addEventListener("hashchange", fromHash);
  fromHash();
}
