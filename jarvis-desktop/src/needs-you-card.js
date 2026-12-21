/**
 * The floating "Atlas needs you" card on this computer (2026-12-19, the owner,
 * of Claude Duet's floating "Claude needs you" card: "I like this mini screen
 * preview that's interactive ... Can you integrate it into atlas for android
 * and the desktop app?").
 *
 * WHAT IT IS. An optional small card, OFF by default, floating in the bottom
 * corner of the Settings window and the Brain while approval cards wait. It
 * previews one card at a time - its title and the PC's own words for it,
 * which scroll inside the card - with arrows (or the Left and Right keys) to
 * step through the others, a count of how many wait, a close X, and Answer,
 * which opens that card in the HUD window. A chip at the bottom names where
 * the card came from. While it is on it takes the place of the "Open the card"
 * line (card-link.js), so a waiting card is never announced twice.
 *
 * IT DECIDES NOTHING. Answer is `openCardInBar` - the same call the line makes,
 * which only opens the card (behind App lock); Approve and Deny stay on the
 * opened card. There is no Approve here on purpose.
 *
 * WHAT IT SHOWS. Only words the PC builds from the action's name and its own
 * tables (`title`, `notice.body`), never `detail` or `prompt`; the chip is
 * `raised.source`, a name, never a quote.
 *
 * WHERE IT IS KEPT. This computer's own choice, localStorage
 * `jarvis.needsYouCard` ("on"/"off"), like the glass look. By chat: "turn on
 * the floating card" - the PC names it in X-Jarvis-Route's `app_setting` (key
 * `needs_you_card`) and app-settings-route.js calls `saveCardSetting`.
 *
 * The phone's twin is jarvis-client .../net/NeedsYouCard.kt, with the same
 * words. The view half is pure (tests/needs-you-card.mjs).
 */

export const CARD_KEY = "jarvis.needsYouCard";

export const WORDS = Object.freeze({
  kicker: "Atlas needs you",
  answer: "Answer",
  close: "Close",
  previous: "Previous card",
  next: "Next card",
  noWords: "Open it to read the whole card.",
  fromPc: "From your PC",
  label: "Floating needs-you card",
  line: "A small card in the corner of Settings and the Brain while approval cards wait: a preview you can scroll and step through, and Answer to open one. It never approves anything.",
});

/** Whether this computer has the card on. Unreadable storage is off. */
export function cardOn(storage = globalThis.localStorage) {
  try {
    return Boolean(storage) && storage.getItem(CARD_KEY) === "on";
  } catch {
    return false;
  }
}

/** Saves on or off. Returns whether it saved. */
export function saveCardSetting(value, storage = globalThis.localStorage) {
  if (value !== "on" && value !== "off") return false;
  try {
    if (!storage) return false;
    storage.setItem(CARD_KEY, value);
    return true;
  } catch {
    return false;
  }
}

/** The cards to preview, newest first. Pure. */
export function cardItems(queue) {
  const list = Array.isArray(queue) ? queue.filter((i) => i && i.id) : [];
  return list.slice().reverse().map((a) => {
    const title = String(a.title || "").trim() || WORDS.kicker;
    const body = String((a.notice && a.notice.body) || "").trim();
    const source = a.raised && typeof a.raised.source === "string" ? a.raised.source.trim() : "";
    return {
      id: String(a.id),
      title,
      body: body && body !== title ? body : WORDS.noWords,
      source: source ? `From ${source}` : WORDS.fromPc,
    };
  });
}

/** The cards still to show after a close. */
export function openItems(items, closed) {
  return items.filter((i) => !closed.has(i.id));
}

/** One step left or right, wrapping round. */
export function step(index, count, by) {
  if (count <= 0) return 0;
  return (((index + by) % count) + count) % count;
}

/** "1 of 3", or "" for one card. */
export function position(index, count) {
  return count > 1 ? `${index + 1} of ${count}` : "";
}

/** The badge: from two cards up, "9+" past nine. */
export function badge(count) {
  if (count < 2) return "";
  return count > 9 ? "9+" : String(count);
}

/**
 * Builds the card in `doc` and keeps it in step with the queue and the
 * setting. `deps`: { onQueue, openCard, storage, win } - jarvis-link.js's own
 * by default in the windows, fakes in the test. Returns a function that stops.
 */
export function mountNeedsYouCard(doc, deps) {
  const { onQueue, openCard } = deps;
  const storage = deps.storage ?? globalThis.localStorage;
  const win = deps.win ?? globalThis.window;
  const el = (tag, cls, text) => {
    const n = doc.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
  };

  const root = el("aside", "needs-you");
  root.setAttribute("aria-label", WORDS.kicker);
  root.hidden = true;
  const head = el("div", "needs-you-head");
  const close = el("button", "needs-you-close", "✕");
  close.type = "button";
  close.setAttribute("aria-label", WORDS.close);
  const kick = el("div", "needs-you-kicker", WORDS.kicker);
  const answer = el("button", "needs-you-answer", `${WORDS.answer} →`);
  answer.type = "button";
  const titles = el("div", "needs-you-titles");
  titles.append(kick, answer);
  head.append(close, titles);
  const body = el("div", "needs-you-body");
  body.tabIndex = 0;
  const title = el("p", "needs-you-title");
  const words = el("p", "needs-you-words");
  body.append(title, words);
  const prev = el("button", "needs-you-arrow needs-you-prev", "‹");
  prev.type = "button";
  prev.setAttribute("aria-label", WORDS.previous);
  const next = el("button", "needs-you-arrow needs-you-next", "›");
  next.type = "button";
  next.setAttribute("aria-label", WORDS.next);
  const foot = el("div", "needs-you-foot");
  const chip = el("span", "needs-you-chip");
  const where = el("span", "needs-you-where");
  foot.append(chip, where);
  const count = el("span", "needs-you-badge");
  const said = el("p", "needs-you-said");
  said.setAttribute("role", "status");
  root.append(count, head, body, prev, next, foot, said);
  doc.body.append(root);

  let all = [];
  let shown = [];
  let index = 0;
  const closed = new Set();

  function paint() {
    shown = openItems(all, closed);
    const on = cardOn(storage);
    root.hidden = !on || shown.length === 0;
    if (root.hidden) return;
    if (index >= shown.length) index = 0;
    const item = shown[index];
    title.textContent = item.title;
    words.textContent = item.body;
    chip.textContent = item.source;
    where.textContent = position(index, shown.length);
    count.textContent = badge(shown.length);
    count.hidden = !count.textContent;
    prev.hidden = next.hidden = shown.length < 2;
    root.classList.toggle("needs-you-stacked", shown.length > 1);
    body.scrollTop = 0;
  }

  const move = (by) => {
    index = step(index, shown.length, by);
    said.textContent = "";
    paint();
  };
  prev.addEventListener("click", () => move(-1));
  next.addEventListener("click", () => move(1));
  root.addEventListener("keydown", (e) => {
    if (e.key === "ArrowLeft") move(-1);
    else if (e.key === "ArrowRight") move(1);
  });
  close.addEventListener("click", () => {
    for (const i of shown) closed.add(i.id);
    paint();
  });
  answer.addEventListener("click", async () => {
    const item = shown[index];
    if (!item) return;
    said.textContent = "";
    try {
      await openCard(item.id);
    } catch (error) {
      said.textContent = `Could not open the card: ${String((error && error.message) || error)}`;
    }
  });

  const stopQueue = onQueue((queue) => {
    all = cardItems(queue && queue.items);
    // A closed card that is no longer waiting is forgotten, so a new card
    // with the same id one day is not hidden by an old close.
    const live = new Set(all.map((i) => i.id));
    for (const id of [...closed]) if (!live.has(id)) closed.delete(id);
    paint();
  });
  const onStorage = (e) => {
    if (!e || e.key === null || e.key === CARD_KEY) paint();
  };
  if (win && typeof win.addEventListener === "function") {
    win.addEventListener("storage", onStorage);
    win.addEventListener("focus", paint);
  }
  return () => {
    if (typeof stopQueue === "function") stopQueue();
    if (win && typeof win.removeEventListener === "function") {
      win.removeEventListener("storage", onStorage);
      win.removeEventListener("focus", paint);
    }
    root.remove();
  };
}
