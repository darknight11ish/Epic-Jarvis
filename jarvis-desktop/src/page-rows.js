/**
 * page-rows.js - the card-of-rows the Privacy and Help pages share (the
 * owner's screen rework of 2026-12-30).
 *
 * A row is a name on the left and, on the right, either the state of the thing
 * or the word that opens it. Pressing a row only takes the owner to where the
 * thing already lives: nothing here changes a setting, so every switch stays
 * the one it was.
 *
 * Words reach the page through textContent only.
 */

function node(tag, className, text) {
  const n = document.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined) n.textContent = text;
  return n;
}

/**
 * One card: `spec` is `{ id, title, rows }`, a row `{ id, label, word, to }`.
 * `word` is what stands on the right until a state is read ("Open"); `to` is
 * null for a row that is only a sentence ("Say it"). `open(to, row)` is called
 * when a row with a destination is pressed.
 */
export function rowCard(spec, open) {
  const card = node("div", "card page-card");
  card.id = spec.id;
  card.append(node("h2", "", spec.title));
  for (const row of spec.rows) {
    const line = node(row.to ? "button" : "div", "page-row");
    line.dataset.row = row.id;
    if (row.to) {
      line.type = "button";
      line.addEventListener("click", () => open(row.to, row));
    }
    line.append(node("span", "page-row-label", row.label));
    line.append(node("span", "page-row-word", row.word));
    card.append(line);
  }
  return card;
}

/** Puts a state word ("On", "Kept, encrypted") on a row already drawn. */
export function setRowWord(root, rowId, word) {
  const cell = root.querySelector(`.page-row[data-row="${rowId}"] .page-row-word`);
  if (cell) cell.textContent = word;
}
