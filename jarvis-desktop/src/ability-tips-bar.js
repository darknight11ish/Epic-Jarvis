/**
 * Gentle ability tips on the Atlas bar (desktop). The rules live in
 * `ability-tips.js`; this file only draws the card and listens.
 *
 * WHAT IT WATCHES. The words you press Enter on in the bar's own box - read
 * in the capture phase, held in memory only, never stored and never sent
 * anywhere. When the answer has finished (the stream cursor is hidden) it asks
 * `pickTip` once. No match, no tip.
 *
 * THE CARD has two buttons, "Got it" and "Not for me". Neither does anything
 * but remember your answer on this computer, so neither needs an approval
 * card, and a stale link does not matter (nothing is sent).
 *
 * @module ability-tips-bar
 */
import {
  WORDS, answer, loadCatalogue, loadState, markShown, pickTip, saveState, wordsOf,
} from "./ability-tips.js";

const prompt = document.getElementById("prompt");
const anchor = document.getElementById("jarvis-live-chips") || document.getElementById("answer");

if (prompt && anchor && anchor.parentNode) {
  const storage = globalThis.localStorage;
  let catalogue = null;
  let said = null;
  let timer = 0;
  let card = null;

  loadCatalogue().then((c) => { catalogue = c; });

  const hide = () => { if (card) { card.remove(); card = null; } };

  function draw(tip) {
    hide();
    card = document.createElement("section");
    card.className = "ability-tip";
    card.id = "ability-tip";
    card.setAttribute("role", "note");
    card.setAttribute("aria-label", WORDS.KICKER);
    const kicker = document.createElement("p");
    kicker.className = "ability-tip-kicker";
    kicker.textContent = WORDS.KICKER;
    const title = document.createElement("p");
    title.className = "ability-tip-title";
    title.textContent = tip.title;
    const text = document.createElement("p");
    text.className = "ability-tip-text";
    text.textContent = `${tip.text} ${tip.try}`;
    const row = document.createElement("div");
    row.className = "ability-tip-row";
    for (const [label, how] of [[WORDS.GOT_IT, "gotIt"], [WORDS.NOT_FOR_ME, "notForMe"]]) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = "ghost";
      b.textContent = label;
      b.addEventListener("click", () => {
        saveState(storage, answer(loadState(storage), tip.id, how));
        hide();
      });
      row.append(b);
    }
    card.append(kicker, title, text, row);
    anchor.parentNode.insertBefore(card, anchor.nextSibling);
  }

  function tryShow(attempt) {
    const cursor = document.getElementById("cursor");
    if (cursor && !cursor.hidden && attempt < 15) {
      timer = setTimeout(() => tryShow(attempt + 1), 2000);
      return;
    }
    const state = loadState(storage);
    const tip = pickTip(catalogue, state, said, new Date());
    said = null;
    if (!tip) return;
    // Remember it was shown BEFORE drawing: a crash must not make it repeat.
    if (saveState(storage, markShown(state, tip.id, new Date()))) draw(tip);
  }

  const remember = () => {
    const value = prompt.value || "";
    if (!value.trim()) return;
    said = wordsOf(value);
    hide();
    clearTimeout(timer);
    timer = setTimeout(() => tryShow(0), 2500);
  };
  prompt.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) remember();
  }, true);
}
