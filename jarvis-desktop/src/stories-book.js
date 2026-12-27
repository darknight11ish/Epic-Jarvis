/**
 * stories-book.js - "See it as a book": the person's pages turned through like a real book,
 * and saved as a PDF.
 *
 * The PC lays the pages out (jarvis_story_book.py) and sends every line with its place, so
 * what is on screen is what the PDF holds. This draws them; it writes no words of its own
 * into the book. Looking changes nothing. "Save as PDF" writes one new file on the PC and
 * sends nothing anywhere.
 *
 * window.StoriesBook.open() shows it over the window; Escape or Close puts it away.
 * A chat answer ("show me Nana's story as a book") leaves the person's id under ASK_KEY,
 * which main.js writes and this reads.
 */
const S = window.Stories;
const { el, state } = S;

const SVG = "http://www.w3.org/2000/svg";
export const ASK_KEY = "atlas.story.book";
const FONTS = {
  "Times New Roman": '"Times New Roman", "Liberation Serif", serif',
  Georgia: "Georgia, serif",
  Courier: '"Courier New", Courier, monospace',
};

let root = null;
let book = null;
let owner = "";
let at = 0;
let asked = 0;
let back = null;

const narrow = () => window.matchMedia("(max-width: 899px)").matches;

/** What is open at once: the cover alone, the title page alone, then two facing pages. */
export function spreadsOf(count, single) {
  if (single) return Array.from({ length: count }, (_, i) => [i]);
  const out = [[0]];
  if (count > 1) out.push([null, 1]);
  for (let i = 2; i < count; i += 2) out.push(i + 1 < count ? [i, i + 1] : [i, null]);
  return out;
}

function sheet(page) {
  const svg = document.createElementNS(SVG, "svg");
  if (!page) {
    svg.setAttribute("class", "st-page st-page-none");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("viewBox", `0 0 ${book.width} ${book.height}`);
    return svg;
  }
  svg.setAttribute("class", "st-page");
  svg.setAttribute("viewBox", `0 0 ${book.width} ${book.height}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label",
    page.lines.map((l) => l.r.map((r) => r[3]).join(" ")).join(" ") || "A blank page");
  const paper = document.createElementNS(SVG, "rect");
  paper.setAttribute("class", "st-page-paper");
  paper.setAttribute("width", book.width);
  paper.setAttribute("height", book.height);
  svg.append(paper);
  const family = FONTS[book.font] || "serif";
  for (const line of page.lines) {
    for (const [x, w, style, words] of line.r) {
      const t = document.createElementNS(SVG, "text");
      t.setAttribute("class", "st-page-ink");
      t.setAttribute("x", x);
      t.setAttribute("y", line.y);
      t.setAttribute("font-size", line.s);
      t.setAttribute("font-family", family);
      if (style & 1) t.setAttribute("font-weight", "bold");
      if (style & 2) t.setAttribute("font-style", "italic");
      // Held to the width the PC measured, so the lines end where the PDF's do.
      t.setAttribute("textLength", w);
      t.setAttribute("lengthAdjust", "spacingAndGlyphs");
      t.textContent = words;
      svg.append(t);
    }
  }
  return svg;
}

function where(spread) {
  const shown = spread.filter((i) => i !== null);
  const inside = book.pages.length - 1;
  if (shown.length === 1 && shown[0] === 0) return "Cover";
  return `${shown.length === 1 ? "Page" : "Pages"} ${shown.join(" and ")} of ${inside}`;
}

function draw() {
  if (!root || !book) return;
  const spreads = spreadsOf(book.pages.length, narrow());
  at = Math.max(0, Math.min(at, spreads.length - 1));
  const spread = spreads[at];
  root.querySelector(".st-book-leaves").replaceChildren(
    ...spread.map((i) => sheet(i === null ? null : book.pages[i])));
  root.querySelector(".st-book-where").textContent = where(spread);
  root.querySelector("[data-k=book-prev]").disabled = at === 0;
  root.querySelector("[data-k=book-next]").disabled = at >= spreads.length - 1;
  const warn = root.querySelector(".st-book-warn");
  // The warnings name people, so they stay off the screen while family is here.
  warn.hidden = state.family || !book.warnings.length;
  warn.replaceChildren(...(warn.hidden ? [] : book.warnings.map((w) => el("li", {}, w))));
}

/** Turns by `step` openings. */
function turn(step) {
  at += step;
  draw();
}

async function load() {
  const ask = ++asked;
  const person = owner;
  const res = await S.get({ what: "book", person });
  if (ask !== asked || !root || person !== owner) return;
  if (!res.ok) {
    S.say(res);
    close();
    return;
  }
  book = res;
  const select = root.querySelector("[data-k=book-size]");
  select.value = res.size;
  root.querySelector(".st-book-about").textContent = res.said;
  root.querySelector("[data-k=book-save]").disabled = false;
  draw();
}

async function resize(size) {
  const res = await S.do({ do: "publish_set", person: owner, size });
  if (!res.ok) S.say(res);
  at = 0;
  await load();
}

async function save(button) {
  button.disabled = true;
  const res = await S.do({ do: "book_pdf", person: owner });
  button.disabled = false;
  S.say(res);
}

function keys(e) {
  if (e.key === "Escape") close();
  else if (e.target && e.target.tagName === "SELECT") return;
  else if (e.key === "ArrowRight" || e.key === "PageDown") turn(1);
  else if (e.key === "ArrowLeft" || e.key === "PageUp") turn(-1);
  else return;
  e.preventDefault();
  e.stopPropagation();
}

export function close() {
  if (!root) return;
  window.removeEventListener("resize", draw);
  document.removeEventListener("keydown", keys, true);
  root.remove();
  root = null;
  book = null;
  asked++;
  if (back && back.isConnected) back.focus();
}

export async function open() {
  const person = state.personId;
  if (!person) return;
  if (root) close();
  back = document.activeElement;
  owner = person;
  at = 0;
  const sizes = (state.desk && state.desk.print_sizes) || [];
  const size = el("select", { "data-k": "book-size", "aria-label": "Page size",
    onchange: (e) => resize(e.target.value) }, sizes.map((o) => el("option", { value: o.id }, o.name)));
  const button = (k, label, onclick, cls = "st-btn", extra = {}) =>
    el("button", { type: "button", class: cls, "data-k": k, onclick, ...extra }, label);
  const shut = button("book-close", "Close", close);
  root = el("div", { class: "st-book", role: "dialog", "aria-modal": "true", "aria-label": "See it as a book" },
  el("header", { class: "st-book-head" }, el("h2", {}, "See it as a book"),
    el("span", { class: "st-book-about st-quiet-text" }, "Laying out the pages…"), el("span", { class: "st-spacer" }),
    size, button("book-save", "Save as PDF", (e) => save(e.currentTarget), "st-btn st-primary", { disabled: true }),
    shut),
  el("ul", { class: "st-book-warn", hidden: true }),
  el("div", { class: "st-book-leaves" }),
  el("footer", { class: "st-book-foot" }, button("book-prev", "Back a page", () => turn(-1), "st-btn", { disabled: true }),
    el("span", { class: "st-book-where", "aria-live": "polite" }),
    button("book-next", "Turn the page", () => turn(1), "st-btn", { disabled: true })));
  document.body.append(root);
  window.addEventListener("resize", draw);
  // On the document: Save greys out its own button, so focus can leave the book.
  document.addEventListener("keydown", keys, true);
  shut.focus();
  await load();
}

/** A chat answer asked for one person's book: open it once, if the ask is fresh. */
async function takeAsk() {
  let got = null;
  try {
    got = JSON.parse(localStorage.getItem(ASK_KEY) || "null");
    if (got) localStorage.removeItem(ASK_KEY);
  } catch {
    return;
  }
  if (!got || !/^p_[0-9a-f]{1,40}$/.test(got.person) || Math.abs(Date.now() - got.at) > 60_000) return;
  await S.openPerson(got.person, "finish");
  if (state.personId === got.person) await open();
}

S.on("open", () => close());
S.on("family", () => draw());
let first = true;
S.on("desk", () => {
  if (!first) return;
  first = false;
  setTimeout(takeAsk, 0);
});
window.addEventListener("storage", (e) => {
  if (e.key === ASK_KEY && e.newValue && state.desk) takeAsk();
});

window.StoriesBook = { open, close };
