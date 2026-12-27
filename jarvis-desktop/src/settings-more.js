/**
 * "More settings" (the owner's choice, 2026-12-22): the everyday settings show
 * first, and the rest are one tap away.
 *
 * A VIEW ONLY, the same rule as settings-search.js: nothing is removed, moved,
 * switched or saved on the PC. A card in [ADVANCED] is marked and settings.css
 * leaves it out while the page is short. Searching shows every match whatever
 * the button says (`body.searching`), and anything that takes the owner to a
 * card - a jump link, "open <a section>" - opens the rest first.
 *
 * The choice lasts as long as this window does.
 *
 * The phone's matching list is `SettingsJump.ADVANCED`.
 *
 * @module settings-more
 */

export const ADVANCED = [
  "animal-options", "idle-new", "prompt-coach", "hands-off", "show-where", "routines",
  "coaching", "todo-carryover", "menu-visibility", "hud-window", "shortcuts",
  "search-everywhere", "reading-new", "wifi-reconnect", "voicestudio", "account-secrets",
  "chatbot-api-keys", "startup-preset", "hardware", "second-card", "big-model",
  "protection", "screen-look", "docker", "browser-engine", "handoff", "handoff-front", "pictures",
  "tool-updates", "action-rules", "reach", "skills-menu", "limits", "email-sending",
  "sandbox", "handsfree", "media-index", "backend-supports",
];

export const KEY = "jarvis.settings.more";
export const MORE = "More settings";
export const FEWER = "Fewer settings";

// Only on the real page: a test loads this module's importers without one.
const page = typeof document !== "undefined" && typeof document.querySelectorAll === "function";
const button = page ? document.getElementById("settings-more") : null;

function set(open) {
  document.body.classList.toggle("settings-short", !open);
  if (button) {
    button.textContent = open ? FEWER : MORE;
    button.setAttribute("aria-expanded", String(open));
  }
  try {
    if (open) sessionStorage.setItem(KEY, "1");
    else sessionStorage.removeItem(KEY);
  } catch { /* no storage: the page just starts short next time */ }
}

/** Open the rest when [id] is, or is inside, one of the advanced cards. */
export function revealAdvanced(id) {
  if (!page) return;
  const target = document.getElementById(String(id || "").replace(/^#/, ""));
  if (target?.closest("[data-advanced]")) set(true);
}

function start() {
  for (const id of ADVANCED) {
    const card = document.getElementById(id);
    if (card) card.dataset.advanced = "true";
    for (const link of document.querySelectorAll(`#settings-jump a[href="#${id}"]`)) {
      link.dataset.advancedLink = "true";
    }
  }

  let stored = null;
  try { stored = sessionStorage.getItem(KEY); } catch { /* as above */ }
  set(stored === "1");

  button?.addEventListener("click", () => set(document.body.classList.contains("settings-short")));
  document.addEventListener("click", (event) => {
    const link = event.target.closest?.('a[href^="#"]');
    if (link) revealAdvanced(link.getAttribute("href"));
  }, true);
  window.addEventListener("hashchange", () => revealAdvanced(location.hash));
  revealAdvanced(location.hash);
}

if (page) start();
