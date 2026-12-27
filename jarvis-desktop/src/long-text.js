/*
 * Long explanations show three lines, with "Show more" (2026-12-27).
 *
 * The owner: a long continuous paragraph is messy. So any note longer than
 * LIMIT characters is clamped, and the button opens it. The words stay in the
 * page (only clipped), so search, screen readers and copy still reach them.
 *
 * NEVER folded: words about losing something or paying for it, warnings, and
 * anything marked data-nofold. Approval cards are not touched at all.
 *
 * @module long-text
 */

export const LIMIT = 300;
export const SELECTOR = "p.note, p.hint, span.hint, .toggle-detail, p.sc-line";
const KEEP = /cannot be undone|can't be undone|permanent|\bdelet|\berase|costs? money|charge[ds]?\b|\bwarning/i;
const DONE = new WeakMap(); // element -> its button

/** Whether these words are long enough to fold, and safe to. */
export function shouldFold(text) {
  const said = String(text || "").replace(/\s+/g, " ").trim();
  return said.length > LIMIT && !KEEP.test(said);
}

function exempt(el) {
  return !!el.closest("[data-nofold], [data-tone='bad'], [data-tone='warn'], [role='alert']");
}

function fold(el) {
  const want = !exempt(el) && shouldFold(el.textContent);
  let button = DONE.get(el);
  if (button && !button.isConnected) button = null;
  if (!want) {
    el.classList.remove("lt-clamp");
    if (button) button.remove();
    DONE.delete(el);
    return;
  }
  if (button) return;
  button = document.createElement("button");
  button.type = "button";
  button.className = "lt-more";
  const paint = (open) => {
    el.classList.toggle("lt-clamp", !open);
    button.textContent = open ? "Show less" : "Show more";
    button.setAttribute("aria-expanded", open ? "true" : "false");
  };
  button.addEventListener("click", (event) => {
    event.preventDefault(); // a note may sit inside a <label>
    paint(el.classList.contains("lt-clamp"));
  });
  paint(false);
  el.after(button);
  DONE.set(el, button);
}

function scan() {
  for (const el of document.querySelectorAll(SELECTOR)) fold(el);
}

if (typeof document !== "undefined") {
  let queued = false;
  const later = () => {
    if (queued) return;
    queued = true;
    queueMicrotask(() => {
      queued = false;
      scan();
    });
  };
  new MutationObserver(later).observe(document.body, {
    childList: true,
    characterData: true,
    subtree: true,
  });
  scan();
}
