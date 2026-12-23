/**
 * Settings -> Voice -> "My words" (2026-12-22; docs/JARVIS-API.md "Tap-to-fix
 * for dictation"): the owner's own words and the fixes Atlas learned from
 * taps. The list lives on the PC (commands `voice_fixes` and `voice_fix`).
 * Every word from the PC goes in with textContent. Forget asks first.
 *
 * @module voice-words-settings
 */

const { invoke } = window.__TAURI__?.core ?? {};

export const TITLE = "My words";
export const DETAIL =
  "Names and words Atlas should spell your way, and fixes it learned when you " +
  "tapped a wrong word after Dictate. Kept on your PC only.";

export const NOT_THERE = "Your PC cannot keep this list yet. Update Atlas on your PC.";

export function fixLine(fix) {
  return `${fix.heard} → ${fix.meant} (${fix.auto ? "changes by itself" : "suggested only"})`;
}

function mount(root) {
  const el = (tag, cls, text) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    if (tag === "button") {
      node.type = "button";
      node.classList.add("btn");
    }
    return node;
  };
  const status = el("p", "note");
  status.setAttribute("role", "status");
  const toggle = el("button");
  const input = el("input");
  input.type = "text";
  input.maxLength = 60;
  input.placeholder = "A name or word";
  input.setAttribute("aria-label", "Add one of your own words");
  const add = el("button", "", "Add word");
  const list = el("ul", "sc-cards");
  const row = el("div", "row");
  row.append(input, add, toggle);
  root.append(el("h3", "subhead", TITLE), el("p", "note", DETAIL), row, list, status);
  let enabled = true;

  async function send(body) {
    try {
      await invoke("voice_fix", body);
      await load();
      return true;
    } catch (error) {
      status.textContent = String((error && error.message) || error);
      return false;
    }
  }

  function item(text, body) {
    const li = el("li", "row");
    const forget = el("button", "", "Forget");
    forget.setAttribute("aria-label", `Forget ${text}`);
    forget.addEventListener("click", () => {
      if (forget.textContent === "Forget") forget.textContent = "Really forget?";
      else send(body);
    });
    li.append(el("span", "", text), forget);
    return li;
  }

  async function load() {
    try {
      const data = await invoke("voice_fixes");
      // A PC that predates this list answers with something else: say so plainly.
      if (!Array.isArray(data?.words) || !Array.isArray(data?.fixes)) {
        toggle.hidden = true;
        row.hidden = true;
        list.replaceChildren();
        status.textContent = NOT_THERE;
        return;
      }
      row.hidden = false;
      enabled = data.enabled !== false;
      toggle.textContent = enabled ? "Stop applying fixes" : "Apply fixes again";
      toggle.hidden = false;
      list.replaceChildren(
        ...data.words.map((word) => item(word, { op: "forget", word })),
        ...data.fixes.map((fix) => item(fixLine(fix), { op: "forget", id: fix.id })),
      );
      status.textContent = list.childElementCount ? "" : "Nothing here yet.";
    } catch (error) {
      toggle.hidden = true;
      status.textContent = String((error && error.message) || error);
    }
  }

  toggle.addEventListener("click", () => send({ op: "enable", on: !enabled }));
  const addWord = async () => {
    const word = input.value.trim();
    if (word && (await send({ op: "add_word", word }))) input.value = "";
  };
  add.addEventListener("click", addWord);
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") addWord();
  });
  load();
  // Taps in the bar change the list: read it again when this window is back.
  window.addEventListener("focus", load);
}

const root = typeof document !== "undefined" ? document.getElementById("voice-words") : null;
if (root && invoke) mount(root);
