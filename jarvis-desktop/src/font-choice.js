/* The Font setting (2026-12-22): Atlas's usual look, the computer's plain
   font, or an easy-to-read one. This computer's own, like Text size. Every
   window loads this file: it marks the page (font-choice.css does the rest)
   and follows a change made in another window. */

export const FONT_KEY = "jarvis.font";
export const FONTS = Object.freeze([
  Object.freeze({ id: "atlas", label: "Atlas" }),
  Object.freeze({ id: "system", label: "System" }),
  Object.freeze({ id: "easy", label: "Easy to read" }),
]);

export function currentFont() {
  try {
    const value = localStorage.getItem(FONT_KEY);
    return FONTS.some((f) => f.id === value) ? value : "atlas";
  } catch (error) {
    return "atlas";
  }
}

function paint(id) {
  const root = globalThis.document?.documentElement;
  if (!root) return;
  if (id === "atlas") root.removeAttribute("data-font");
  else root.setAttribute("data-font", id);
}

/** Shows the choice here and remembers it. False when it could not be saved. */
export function setFont(id) {
  if (!FONTS.some((f) => f.id === id)) return false;
  paint(id);
  try {
    localStorage.setItem(FONT_KEY, id);
  } catch (error) {
    return false;
  }
  return true;
}

paint(currentFont());
globalThis.addEventListener?.("storage", (event) => {
  if (event.key === FONT_KEY) paint(currentFont());
});
