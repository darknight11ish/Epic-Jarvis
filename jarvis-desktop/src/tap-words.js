/**
 * Tap a wrong word after Dictate, pick the right one, and the PC learns it
 * (2026-12-22; docs/JARVIS-API.md "Tap-to-fix for dictation"). The PC sends
 * one row per word with the dictated text; this draws them as buttons under
 * the box, changes the box on a tap, and tells the PC about that one word.
 * Nothing is sent to the assistant: the owner still presses Enter.
 *
 * Every word from the PC goes in with textContent, never innerHTML.
 *
 * @module tap-words
 */

export const HINT = "Heard this. Tap a wrong word.";
export const UNSAVED = "Changed here, but the PC did not learn it: ";

/** The dictated text exactly, from the PC's rows. */
export function rebuild(lead, words) {
  return String(lead || "") + words.map((w) => w.w + w.after).join("");
}

/** The box with the last copy of `before` swapped for `after`, or null when
 *  the dictated words are no longer in it (edited away, or sent). */
export function swap(box, before, after) {
  const at = before ? box.lastIndexOf(before) : -1;
  return at < 0 ? null : box.slice(0, at) + after + box.slice(at + before.length);
}

/** What to tell the PC when a word goes from `row.w` to `choice`. `orig` is
 *  what the speech model itself heard, so a second change still teaches the
 *  first mistake; choosing `orig` again is the undo. */
export function change(row, choice, always) {
  const orig = row.orig || row.was || row.w;
  if (!choice || choice === row.w) {
    return always && row.w !== orig ? { op: "always", heard: orig, meant: row.w } : null;
  }
  if (choice === orig) return { op: "fix", heard: row.w, meant: orig };
  return { op: always ? "always" : "fix", heard: orig, meant: choice };
}

/**
 * @param {object} opts `root` (an empty, hidden element), `box` (the input or
 *   textarea), `invoke` (Tauri), `onChange` (after the box was changed).
 */
export function createTapWords({ root, box, invoke, onChange }) {
  let lead = "";
  let rows = [];
  let shown = "";
  let open = -1;
  let note = "";

  function clear() {
    rows = [];
    shown = "";
    open = -1;
    note = "";
    root.replaceChildren();
    root.hidden = true;
  }

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text) node.textContent = text;
    if (tag === "button") node.type = "button";
    return node;
  }

  async function pick(index, choice, always) {
    const row = rows[index];
    const body = change(row, choice, always);
    open = -1;
    note = "";
    if (choice && choice !== row.w) {
      const next = rows.map((r, i) => (i === index ? { ...r, w: choice } : r));
      const text = rebuild(lead, next).trim();
      const changed = swap(box.value, shown, text);
      if (changed === null) return clear();
      row.orig = row.orig || row.was || row.w;
      row.w = choice;
      row.was = choice === row.orig ? "" : row.orig;
      shown = text;
      box.value = changed;
      onChange?.();
    }
    draw();
    if (!body) return;
    try {
      await invoke("voice_fix", body);
    } catch (error) {
      note = UNSAVED + String((error && error.message) || error);
      draw();
    }
  }

  function draw() {
    if (!rows.length) return clear();
    const line = el("div", "heard-line");
    line.append(el("span", "heard-hint", HINT));
    rows.forEach((row, i) => {
      const word = el("button", row.was ? "heard-word fixed" : "heard-word", row.w);
      if (row.was) word.title = `Heard "${row.was}". Tap to change it back.`;
      word.setAttribute("aria-expanded", String(open === i));
      word.addEventListener("click", () => {
        open = open === i ? -1 : i;
        draw();
      });
      line.append(word);
    });
    const done = el("button", "heard-done", "Done");
    done.addEventListener("click", clear);
    line.append(done);
    root.replaceChildren(line);
    if (open >= 0) root.append(picker(open));
    if (note) {
      const said = el("div", "heard-note", note);
      said.setAttribute("role", "status");
      root.append(said);
    }
    root.hidden = false;
  }

  function picker(index) {
    const row = rows[index];
    const panel = el("div", "heard-picker");
    const choices = [...new Set([row.was, ...row.suggest])].filter((c) => c && c !== row.w);
    for (const choice of choices) {
      const button = el("button", "heard-choice", choice === row.was ? `Undo: ${choice}` : choice);
      button.addEventListener("click", () => pick(index, choice, false));
      panel.append(button);
    }
    const typed = el("input", "heard-type");
    typed.type = "text";
    typed.maxLength = 60;
    typed.value = row.w;
    typed.setAttribute("aria-label", `Type the right word instead of ${row.w}`);
    typed.addEventListener("keydown", (event) => {
      if (event.key !== "Enter" && event.key !== "Escape") return;
      event.preventDefault();
      event.stopPropagation();
      if (event.key === "Enter") pick(index, typed.value.trim(), false);
      else {
        open = -1;
        draw();
      }
    });
    const use = el("button", "heard-choice", "Use it");
    use.addEventListener("click", () => pick(index, typed.value.trim(), false));
    const always = el("button", "heard-choice", "Always write it this way");
    always.addEventListener("click", () => pick(index, typed.value.trim(), true));
    panel.append(typed, use, always);
    return panel;
  }

  box.addEventListener("input", () => {
    if (rows.length && !box.value.includes(shown)) clear();
  });

  return {
    /** A new dictation's reply. An older PC sends no words: no strip. */
    show(heard) {
      clear();
      const words = Array.isArray(heard?.words) ? heard.words : [];
      if (!words.length) return;
      lead = String(heard.lead || "");
      rows = words.map((w) => ({
        w: String(w.w || ""),
        after: String(w.after || ""),
        was: String(w.was || ""),
        suggest: Array.isArray(w.suggest) ? w.suggest.map(String) : [],
      }));
      shown = rebuild(lead, rows).trim();
      draw();
    },
    clear,
  };
}
