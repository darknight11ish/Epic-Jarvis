/**
 * Visual cards on the desktop (the owner's choice of 2026-12-08, the SAFE
 * version; backend jarvis_visuals.py; slice 2 of 3, the drawing). The phone
 * draws the same cards in VisualCards.kt / VisualCard.kt (slice 3).
 *
 * A visual card is a small CHECKED DESCRIPTION the PC sends - flashcards, a
 * bar or line chart, a flowchart, a quiz or a step-by-step guide (the last two
 * added 2026-12-12) - never code. This file draws it by hand:
 * plain elements and hand-made SVG, built with `createElement`,
 * `createElementNS` and `textContent` only. Nothing here ever sets markup,
 * loads a library or runs anything the description says. The one card with
 * links is the product list (2026-12-27): the PC's code, never the model,
 * pairs each name with its https address, and the bar's own link handler
 * opens it in the real browser.
 *
 * Rules this file keeps:
 * - It checks again what the PC already checked ([checkVisual]): an unknown
 *   type, key, shape or size, a web address, a control character or a
 *   character the PC strips is NOT drawn, and the card says UNREADABLE
 *   instead. The menu and its limits are the PC's own, held to it by
 *   tests/fixtures/visual-cards-cases.json (tools/gen_visual_cases.py).
 * - Five small rules are shared word for word with the phone, through that
 *   same file: where a flowchart's steps go ([flowRows]), how one step is said
 *   ([stepLine]), the scale a chart is drawn on ([chartScale]), how a value
 *   is said ([valueWords]) and the line a quiz shows after a tap ([quizLine]).
 * - The SVG is decoration for a screen reader (`aria-hidden`): every chart has
 *   a plain table under it with the same numbers, and every flowchart has the
 *   list of all its steps in words - the way the Galaxy keeps a list beside its
 *   picture.
 * - Every colour is a theme token (visual-card.css); colour is never the only
 *   signal (the current step is also outlined thicker and named in words).
 * - A chart's numbers came from the model's answer until data-backed charts
 *   land, so a chart says so under it ([WORDS].model_numbers) unless the
 *   caller says the numbers are the owner's own data (`source: "data"`).
 * - Flashcards are a preview: nothing here keeps or schedules a card.
 * - A quiz is marked here, on the screen, from the answer number the PC
 *   checked: a tap is said in words ([quizLine]), the tapped choice and the
 *   right one are named in words too, and nothing about the taps is kept or
 *   sent anywhere. (This is not "Quiz me on a text", which the model marks.)
 * - A step-by-step guide is shown one step at a time with Previous and Next,
 *   and the whole list is one tap away.
 *
 * Drawn under a chat answer by visual-chat.js (JARVIS-API.md section 270):
 * the PC's `show_visual` tool makes the card and the Jarvis bar fetches it.
 *
 * @module visual-card
 */

export const WORDS = Object.freeze({
  card_of: "Card {n} of {total}",
  front: "Front",
  back: "Back",
  turn_over: "Turn over",
  previous_card: "Previous card",
  next_card: "Next card",
  step_of: "Step {n} of {total}",
  previous_step: "Previous step",
  next_step: "Next step",
  all_steps: "All the steps",
  table_caption: "The numbers in this chart",
  table_label: "Label",
  table_value: "Value",
  tap_a_bar: "Tap a bar to see its value.",
  tap_a_point: "Tap a point to see its value.",
  model_numbers:
    "These numbers came from the model's answer, not from your own data. " +
    "Check them before you rely on them.",
  unreadable: "This picture could not be drawn, so it was left out.",
  question_of: "Question {n} of {total}",
  right: "Right.",
  not_quite: "Not quite.",
  the_answer: "The answer:",
  your_answer: "Your answer",
  right_answer: "Right answer",
  next_question: "Next question",
  see_score: "See your score",
  score: "You got {n} of {total} right.",
  try_again: "Try again",
  pick_an_answer: "Tap an answer to check it.",
  not_saved: "Your answers stay on this screen and are not saved.",
});

/** The PC's menu (jarvis_visuals.py), held to it by the shared cases file. */
export const MENU = Object.freeze({
  types: ["flashcards", "chart", "flowchart", "quiz", "steps"],
  chart_kinds: ["bar", "line"],
  shapes: ["start", "step", "decision", "end"],
  top_keys: {
    flashcards: ["type", "title", "cards"],
    chart: ["type", "title", "kind", "unit", "points"],
    flowchart: ["type", "title", "nodes", "edges"],
    quiz: ["type", "title", "questions"],
    steps: ["type", "title", "steps"],
  },
  required: {
    flashcards: ["type", "title", "cards"],
    chart: ["type", "title", "kind", "points"],
    flowchart: ["type", "title", "nodes", "edges"],
    quiz: ["type", "title", "questions"],
    steps: ["type", "title", "steps"],
  },
  limits: {
    title: 60, text: 80, front: 120, back: 300, unit: 12, cards: 20,
    points_bar: 12, points_line: 24, nodes: 12, edges: 20, value: 1e9,
    question: 160, choice: 80, explain: 240, choices_min: 2, choices: 4,
    questions: 10, step: 120, detail: 300, steps_min: 2, steps: 12,
  },
});

/** Fill "{n}"-style holes in one of [WORDS]. */
export function fill(template, values) {
  return template.replace(/\{(\w+)\}/g, (m, k) => (k in values ? String(values[k]) : m));
}

/* ── The check ───────────────────────────────────────────────────────── */

const STRIPPED = /[<>{}`\\]/u;
const CONTROL = /[\p{C}\t\r\n\u2028\u2029]/u;
// The PC's own web-address pattern (jarvis_visuals._URL), case-insensitive.
const URL_LIKE = new RegExp(
  String.raw`(?:[a-z][a-z0-9+.\-]{1,15}://|\bwww\.|\b[a-z0-9\-]+(?:\.[a-z0-9\-]+)*` +
    String.raw`\.(?:com|net|org|io|app|dev|co|uk|ai|me|ly|xyz|info|gov|edu)\b|\bdata:|\bjavascript:)`,
  "i",
);
const NODE_ID = /^n[0-9]{1,2}$/;

function plainObject(v) {
  return v !== null && typeof v === "object" && !Array.isArray(v);
}

function onlyKeys(obj, allowed, required) {
  if (!plainObject(obj)) return false;
  for (const k of Object.keys(obj)) if (!allowed.includes(k)) return false;
  for (const k of required) if (!(k in obj)) return false;
  return true;
}

/** Text exactly as the PC's checker leaves it, or false. */
function goodText(v, cap, allowEmpty = false) {
  if (typeof v !== "string") return false;
  if ([...v].length > cap) return false;
  if (!allowEmpty && v.length === 0) return false;
  if (STRIPPED.test(v) || CONTROL.test(v) || URL_LIKE.test(v)) return false;
  // Spaces as the PC leaves them: single, none at either end.
  if (v !== v.split(/\s+/u).filter(Boolean).join(" ")) return false;
  return true;
}

function goodNumber(v) {
  return typeof v === "number" && Number.isFinite(v) && Math.abs(v) <= MENU.limits.value;
}

function goodList(v, lo, hi) {
  return Array.isArray(v) && v.length >= lo && v.length <= hi;
}

/* ── The product list (jarvis_products.py, 2026-12-27) ────────────────── */

export const PRODUCT_WORDS = Object.freeze({
  own_order: "Atlas's order",
  cheapest: "Cheapest",
  best_rated: "Best rated",
  sort_by: "Sort:",
  ad: "Ad",
  next: "Next:",
  ask_cloud: "Ask a cloud model to rank these",
  stars: "{stars} of 5 ({count})",
  stars_only: "{stars} of 5",
});

/** Words from a web page or shop, cleaned by the PC: no markup, one line. */
function outsideText(v, cap, allowEmpty = false) {
  if (typeof v !== "string" || [...v].length > cap) return false;
  if (!allowEmpty && v.length === 0) return false;
  if (STRIPPED.test(v) || CONTROL.test(v)) return false;
  return v === v.split(/\s+/u).filter(Boolean).join(" ");
}

const PRODUCT_URL = /^https:\/\/[^\s"<>\\`{}@/]+\.[^\s"<>\\`{}@/]+(?:[/?#][^\s"<>\\`{}]*)?$/u;
const PICTURE = /^data:image\/(?:jpeg|png|webp);base64,[A-Za-z0-9+/]+={0,2}$/;

function optionalNumber(v, lo, hi) {
  return v === null || (typeof v === "number" && Number.isFinite(v) && v >= lo && v <= hi);
}

function checkProducts(obj) {
  const keys = ["type", "title", "items", "note", "next", "cloud"];
  if (!onlyKeys(obj, keys, keys)) return null;
  if (!outsideText(obj.title, 61) || !outsideText(obj.note, 400)) return null;
  if (!goodList(obj.next, 0, 5) || !obj.next.every((n) => outsideText(n, 120))) return null;
  if (typeof obj.cloud !== "string" || (obj.cloud && !outsideText(obj.cloud, 600))) return null;
  if (!goodList(obj.items, 2, 6)) return null;
  const item = ["name", "url", "site", "ad", "why", "price", "price_words", "rating",
    "reviews", "image"];
  for (const it of obj.items) {
    if (!onlyKeys(it, item, item)) return null;
    if (!outsideText(it.name, 111) || !outsideText(it.site, 100) || !outsideText(it.why, 181, true)) return null;
    if (typeof it.url !== "string" || it.url.length > 600 || !PRODUCT_URL.test(it.url)) return null;
    if (typeof it.ad !== "boolean" || !outsideText(it.price_words, 21, true)) return null;
    if (!optionalNumber(it.price, 0, 1e7) || !optionalNumber(it.rating, 0, 5)) return null;
    if (!optionalNumber(it.reviews, 0, 1e9)) return null;
    if (it.image !== "" && !(it.image.length <= 220000 && PICTURE.test(it.image))) return null;
  }
  return obj;
}

/** The items in one of the three orders; unknown prices or stars go last. */
export function sortItems(items, how) {
  const list = items.map((it, i) => [it, i]);
  const value = {
    cheapest: (it) => (it.price === null ? Infinity : it.price),
    best_rated: (it) => (it.rating === null ? Infinity : -it.rating),
  }[how];
  if (value) list.sort((a, b) => value(a[0]) - value(b[0]) || a[1] - b[1]);
  return list.map(([it]) => it);
}

function drawProducts(doc, v, root, { onSend = null, onCloud = null } = {}) {
  const list = el(doc, "ol", "vc-products");
  const paint = (how) => {
    list.replaceChildren();
    for (const it of sortItems(v.items, how)) {
      const li = el(doc, "li", "vc-product");
      if (it.image) {
        const img = el(doc, "img", "vc-picture");
        img.src = it.image;
        img.alt = "";
        li.append(img);
      }
      const text = el(doc, "div", "vc-product-text");
      const name = el(doc, "a", "vc-product-name", it.name);
      name.href = it.url;
      name.setAttribute("data-external", "");
      name.rel = "noopener noreferrer";
      text.append(name);
      const facts = [];
      if (it.ad) facts.push(PRODUCT_WORDS.ad);
      if (it.price_words) facts.push(it.price_words);
      if (it.rating !== null) {
        facts.push(fill(it.reviews === null ? PRODUCT_WORDS.stars_only : PRODUCT_WORDS.stars,
          { stars: String(it.rating), count: String(it.reviews) }));
      }
      facts.push(it.site);
      text.append(el(doc, "p", "vc-product-facts", facts.join(" \u00b7 ")));
      if (it.why) text.append(el(doc, "p", "vc-detail", it.why));
      li.append(text);
      list.append(li);
    }
  };
  const orders = ["own_order"];
  if (v.items.filter((i) => i.price !== null).length > 1) orders.push("cheapest");
  if (v.items.filter((i) => i.rating !== null).length > 1) orders.push("best_rated");
  if (orders.length > 1) {
    const row = el(doc, "div", "vc-row");
    row.append(el(doc, "span", "vc-hint", PRODUCT_WORDS.sort_by));
    const buttons = orders.map((how) => {
      const b = button(doc, PRODUCT_WORDS[how], () => {
        for (const other of buttons) other.setAttribute("aria-pressed", String(other === b));
        paint(how);
      });
      b.setAttribute("aria-pressed", String(how === "own_order"));
      return b;
    });
    row.append(...buttons);
    root.append(row);
  }
  paint("own_order");
  root.append(list);
  if ((onSend && v.next.length) || (onCloud && v.cloud)) {
    const row = el(doc, "div", "vc-row vc-next");
    row.append(el(doc, "span", "vc-hint", PRODUCT_WORDS.next));
    if (onSend) for (const words of v.next) row.append(button(doc, words, () => onSend(words)));
    if (onCloud && v.cloud) {
      row.append(button(doc, PRODUCT_WORDS.ask_cloud, () => onCloud(v.cloud)));
    }
    root.append(row);
  }
  root.append(el(doc, "p", "vc-note", v.note));
}

/**
 * A visual card as the PC checked it, or null. Nothing is cleaned or fixed
 * here: a description that is not exactly what the PC's checker produces is
 * left out whole.
 */
export function checkVisual(obj) {
  if (plainObject(obj) && obj.type === "products") return checkProducts(obj);
  if (!plainObject(obj) || !MENU.types.includes(obj.type)) return null;
  const t = obj.type;
  const L = MENU.limits;
  if (!onlyKeys(obj, MENU.top_keys[t], MENU.required[t])) return null;
  if (!goodText(obj.title, L.title)) return null;
  if (t === "flashcards") {
    if (!goodList(obj.cards, 1, L.cards)) return null;
    for (const c of obj.cards) {
      if (!onlyKeys(c, ["front", "back"], ["front", "back"])) return null;
      if (!goodText(c.front, L.front) || !goodText(c.back, L.back)) return null;
    }
    return obj;
  }
  if (t === "chart") {
    if (!MENU.chart_kinds.includes(obj.kind)) return null;
    const hi = obj.kind === "line" ? L.points_line : L.points_bar;
    if (!goodList(obj.points, 1, hi)) return null;
    for (const p of obj.points) {
      if (!onlyKeys(p, ["label", "value"], ["label", "value"])) return null;
      if (!goodText(p.label, L.text) || !goodNumber(p.value)) return null;
    }
    if ("unit" in obj && !goodText(obj.unit, L.unit, true)) return null;
    return obj;
  }
  if (t === "quiz") {
    if (!goodList(obj.questions, 1, L.questions)) return null;
    for (const q of obj.questions) {
      if (!onlyKeys(q, ["question", "choices", "answer", "explain"], ["question", "choices", "answer"])) {
        return null;
      }
      if (!goodText(q.question, L.question)) return null;
      if (!goodList(q.choices, L.choices_min, L.choices)) return null;
      const seen = new Set();
      for (const c of q.choices) {
        if (!goodText(c, L.choice)) return null;
        const key = c.toLowerCase();
        if (seen.has(key)) return null;
        seen.add(key);
      }
      if (!Number.isInteger(q.answer) || q.answer < 0 || q.answer >= q.choices.length) return null;
      // The PC drops an empty explanation, so one that arrives empty was not checked by it.
      if ("explain" in q && !goodText(q.explain, L.explain)) return null;
    }
    return obj;
  }
  if (t === "steps") {
    if (!goodList(obj.steps, L.steps_min, L.steps)) return null;
    for (const st of obj.steps) {
      if (!onlyKeys(st, ["text", "detail"], ["text"])) return null;
      if (!goodText(st.text, L.step)) return null;
      if ("detail" in st && !goodText(st.detail, L.detail)) return null;
    }
    return obj;
  }
  // flowchart
  if (!goodList(obj.nodes, 1, L.nodes) || !goodList(obj.edges, 0, L.edges)) return null;
  const ids = new Set();
  for (const n of obj.nodes) {
    if (!onlyKeys(n, ["id", "text", "shape"], ["id", "text", "shape"])) return null;
    if (typeof n.id !== "string" || !NODE_ID.test(n.id) || ids.has(n.id)) return null;
    if (!MENU.shapes.includes(n.shape) || !goodText(n.text, L.text)) return null;
    ids.add(n.id);
  }
  const seen = new Set();
  for (const e of obj.edges) {
    if (!onlyKeys(e, ["from", "to", "label"], ["from", "to"])) return null;
    if (!ids.has(e.from) || !ids.has(e.to) || e.from === e.to) return null;
    const key = `${e.from}>${e.to}`;
    if (seen.has(key)) return null;
    seen.add(key);
    if ("label" in e && !goodText(e.label, L.text)) return null;
  }
  const hasIn = new Set(obj.edges.map((e) => e.to));
  if (obj.nodes.length > 1 && !obj.nodes.some((n) => !hasIn.has(n.id) || n.shape === "start")) {
    return null;
  }
  return obj;
}

/* ── The five shared rules ───────────────────────────────────────────── */

/**
 * The line a quiz shows once choice `picked` is tapped: "Right." or "Not
 * quite. The answer: <the right choice>." (no second full stop when the choice
 * already ends in one), then the explanation, if any, after a space.
 */
export function quizLine(question, picked) {
  let out;
  if (picked === question.answer) {
    out = WORDS.right;
  } else {
    const answer = question.choices[question.answer];
    out = `${WORDS.not_quite} ${WORDS.the_answer} ${answer}`;
    if (!/[.?!]$/u.test(answer)) out += ".";
  }
  if (question.explain) out += ` ${question.explain}`;
  return out;
}

/** Rows of a flowchart, top to bottom, and the order "Next step" walks. */
export function flowRows(visual) {
  const ids = visual.nodes.map((n) => n.id);
  const shape = Object.fromEntries(visual.nodes.map((n) => [n.id, n.shape]));
  const hasIn = new Set(visual.edges.map((e) => e.to));
  let starts = ids.filter((i) => shape[i] === "start");
  starts = starts.concat(ids.filter((i) => !hasIn.has(i) && !starts.includes(i)));
  if (starts.length === 0) starts = ids.slice(0, 1);
  const row = new Map(starts.map((i) => [i, 0]));
  const queue = [...starts];
  while (queue.length) {
    const a = queue.shift();
    for (const e of visual.edges) {
      if (e.from === a && !row.has(e.to)) {
        row.set(e.to, row.get(a) + 1);
        queue.push(e.to);
      }
    }
  }
  const last = row.size ? Math.max(...row.values()) : -1;
  for (const i of ids) if (!row.has(i)) row.set(i, last + 1);
  const rows = [];
  const deepest = Math.max(...row.values());
  for (let r = 0; r <= deepest; r += 1) {
    const here = ids.filter((i) => row.get(i) === r);
    if (here.length) rows.push(here);
  }
  return { rows, order: rows.flat() };
}

/** One step in words: its text, then each labelled arrow out of it. */
export function stepLine(visual, nodeId) {
  const text = Object.fromEntries(visual.nodes.map((n) => [n.id, n.text]));
  let out = text[nodeId];
  for (const e of visual.edges) {
    if (e.from === nodeId && e.label) out += `; ${e.label}: ${text[e.to]}`;
  }
  return out;
}

/** The range a chart is drawn on: always includes zero; a flat chart gets one. */
export function chartScale(visual) {
  const vals = visual.points.map((p) => p.value);
  const lo = Math.min(0, ...vals);
  let hi = Math.max(0, ...vals);
  if (hi === lo) hi = lo + 1;
  return { lo, hi };
}

/** How a value is said: hundredths, no trailing zeros, thousands commas, the unit. */
export function valueWords(value, unit = "") {
  const cents = Math.floor(Math.abs(value) * 100 + 0.5);
  const whole = Math.floor(cents / 100);
  const frac = cents % 100;
  let text = String(whole).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  if (frac) text += "." + String(frac).padStart(2, "0").replace(/0+$/, "");
  if (value < 0 && cents) text = "-" + text;
  return unit ? `${text} ${unit}` : text;
}

/* ── Geometry (pure, so the tests read it without a browser) ─────────── */

export const CHART = Object.freeze({ width: 560, height: 220, pad: 12, labels: 26 });
export const FLOW = Object.freeze({ width: 560, box: 44, gap: 36, side: 24, maxBox: 168 });

/** Shorten a label to fit a width in the SVG; the full text is in the words below it. */
export function shorten(text, chars) {
  const cps = [...text];
  if (cps.length <= chars) return text;
  return cps.slice(0, Math.max(1, chars - 1)).join("").trimEnd() + "…";
}

/** Where every bar or point goes, and the zero line. */
export function chartGeometry(visual) {
  const { width, height, pad, labels } = CHART;
  const { lo, hi } = chartScale(visual);
  const top = pad;
  const bottom = height - labels;
  const y = (v) => bottom - ((v - lo) / (hi - lo)) * (bottom - top);
  const n = visual.points.length;
  const band = (width - 2 * pad) / n;
  const marks = visual.points.map((p, i) => {
    const cx = pad + band * (i + 0.5);
    const bw = band * 0.7;
    const y0 = y(0);
    const yv = y(p.value);
    return {
      i, cx, cy: yv,
      x: cx - bw / 2, w: bw,
      // A bar grows from the zero line, up or down.
      by: Math.min(y0, yv), bh: Math.max(1, Math.abs(y0 - yv)),
      label: shorten(p.label, Math.max(3, Math.floor(band / 7))),
    };
  });
  return { width, height, zero: y(0), labelY: height - 8, marks };
}

/** Where every flowchart box and arrow goes. */
export function flowGeometry(visual) {
  const { width, box, gap, side, maxBox } = FLOW;
  const { rows } = flowRows(visual);
  const inner = width - 2 * side;
  const pos = new Map();
  rows.forEach((ids, r) => {
    const k = ids.length;
    const bw = Math.min(maxBox, (inner - 12 * (k - 1)) / k);
    const slot = inner / k;
    ids.forEach((id, i) => {
      const cx = side + slot * (i + 0.5);
      pos.set(id, { id, row: r, x: cx - bw / 2, y: 8 + r * (box + gap), w: bw, h: box, cx });
    });
  });
  const height = 8 + rows.length * (box + gap) - gap + 8;
  const arrows = visual.edges.map((e) => {
    const a = pos.get(e.from);
    const b = pos.get(e.to);
    if (b.row > a.row) {
      const x1 = a.cx, y1 = a.y + a.h, x2 = b.cx, y2 = b.y;
      return { from: e.from, to: e.to, label: e.label || "", d: `M${x1} ${y1} L${x2} ${y2}`,
        tip: [x2, y2], dir: [x2 - x1, y2 - y1], lx: (x1 + x2) / 2 + 4, ly: (y1 + y2) / 2 };
    }
    // Back (or sideways) arrows go round the right-hand side, so they never cross a box.
    const edge = width - 6;
    const x1 = a.x + a.w, y1 = a.y + a.h / 2, x2 = b.x + b.w, y2 = b.y + b.h / 2;
    return { from: e.from, to: e.to, label: e.label || "",
      d: `M${x1} ${y1} L${edge} ${y1} L${edge} ${y2} L${x2} ${y2}`,
      tip: [x2, y2], dir: [-1, 0], lx: edge - 4, ly: (y1 + y2) / 2, back: true };
  });
  return { width, height, boxes: [...pos.values()], arrows };
}

/** The three points of an arrowhead at `tip`, pointing along `dir`. */
export function arrowHead(tip, dir, size = 7) {
  const len = Math.hypot(dir[0], dir[1]) || 1;
  const ux = dir[0] / len, uy = dir[1] / len;
  const bx = tip[0] - ux * size, by = tip[1] - uy * size;
  const px = -uy * size * 0.6, py = ux * size * 0.6;
  const r = (v) => Math.round(v * 10) / 10;
  return `${r(tip[0])},${r(tip[1])} ${r(bx + px)},${r(by + py)} ${r(bx - px)},${r(by - py)}`;
}

/* ── Drawing ─────────────────────────────────────────────────────────── */

const SVG = "http://www.w3.org/2000/svg";

function el(doc, tag, cls, text) {
  const node = doc.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

function svgEl(doc, tag, attrs = {}, cls) {
  const node = doc.createElementNS(SVG, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  if (cls) node.setAttribute("class", cls);
  return node;
}

function button(doc, label, onClick) {
  const b = el(doc, "button", "vc-btn", label);
  b.type = "button";
  b.addEventListener("click", onClick);
  return b;
}

function svgRoot(doc, width, height) {
  return svgEl(doc, "svg", {
    viewBox: `0 0 ${width} ${height}`, width, height, "aria-hidden": "true", focusable: "false",
  }, "vc-svg");
}

function drawFlashcards(doc, v, root) {
  let at = 0;
  let back = false;
  const count = el(doc, "p", "vc-count");
  const side = el(doc, "p", "vc-side");
  const face = el(doc, "p", "vc-face");
  face.setAttribute("aria-live", "polite");
  const prev = button(doc, WORDS.previous_card, () => { at = Math.max(0, at - 1); back = false; paint(); });
  const turn = button(doc, WORDS.turn_over, () => { back = !back; paint(); });
  const next = button(doc, WORDS.next_card, () => {
    at = Math.min(v.cards.length - 1, at + 1);
    back = false;
    paint();
  });
  function paint() {
    const card = v.cards[at];
    count.textContent = fill(WORDS.card_of, { n: at + 1, total: v.cards.length });
    side.textContent = back ? WORDS.back : WORDS.front;
    face.textContent = back ? card.back : card.front;
    face.classList.toggle("is-back", back);
    turn.setAttribute("aria-pressed", back ? "true" : "false");
    prev.disabled = at === 0;
    next.disabled = at === v.cards.length - 1;
  }
  const card = el(doc, "div", "vc-flashcard");
  card.append(side, face);
  const row = el(doc, "div", "vc-row");
  row.append(prev, turn, next);
  root.append(count, card, row);
  paint();
}

function drawChart(doc, v, root, source) {
  const unit = v.unit || "";
  const g = chartGeometry(v);
  const svg = svgRoot(doc, g.width, g.height);
  svg.append(svgEl(doc, "line", { x1: 0, x2: g.width, y1: g.zero, y2: g.zero }, "vc-axis"));
  const said = el(doc, "p", "vc-value");
  said.setAttribute("aria-live", "polite");
  const marks = [];
  const pick = (i) => {
    marks.forEach((m, j) => m.classList.toggle("is-picked", j === i));
    const p = v.points[i];
    said.textContent = `${p.label}: ${valueWords(p.value, unit)}`;
  };
  if (v.kind === "line") {
    const pts = g.marks.map((m) => `${m.cx},${m.cy}`).join(" ");
    svg.append(svgEl(doc, "polyline", { points: pts }, "vc-line"));
  }
  for (const m of g.marks) {
    const group = svgEl(doc, "g", {}, "vc-mark");
    if (v.kind === "bar") {
      group.append(svgEl(doc, "rect", { x: m.x, y: m.by, width: m.w, height: m.bh, rx: 3 }, "vc-bar"));
    } else {
      group.append(svgEl(doc, "circle", { cx: m.cx, cy: m.cy, r: 14 }, "vc-hit"));
      group.append(svgEl(doc, "circle", { cx: m.cx, cy: m.cy, r: 5 }, "vc-dot"));
    }
    const label = svgEl(doc, "text", { x: m.cx, y: g.labelY, "text-anchor": "middle" }, "vc-label");
    label.textContent = m.label;
    group.append(label);
    group.addEventListener("click", () => pick(m.i));
    marks.push(group);
    svg.append(group);
  }
  const hint = el(doc, "p", "vc-hint", v.kind === "bar" ? WORDS.tap_a_bar : WORDS.tap_a_point);
  hint.setAttribute("aria-hidden", "true");
  // The table carries the same numbers in words, for a screen reader and for anyone.
  const table = el(doc, "table", "vc-table");
  table.append(el(doc, "caption", "", WORDS.table_caption));
  const head = el(doc, "tr");
  head.append(el(doc, "th", "", WORDS.table_label), el(doc, "th", "", WORDS.table_value));
  const thead = el(doc, "thead");
  thead.append(head);
  const tbody = el(doc, "tbody");
  for (const p of v.points) {
    const tr = el(doc, "tr");
    const th = el(doc, "th", "", p.label);
    th.setAttribute("scope", "row");
    tr.append(th, el(doc, "td", "", valueWords(p.value, unit)));
    tbody.append(tr);
  }
  table.append(thead, tbody);
  root.append(svg, hint, said, table);
  if (source !== "data") root.append(el(doc, "p", "vc-note", WORDS.model_numbers));
}

function drawFlowchart(doc, v, root) {
  const g = flowGeometry(v);
  const { order } = flowRows(v);
  const svg = svgRoot(doc, g.width, g.height);
  for (const a of g.arrows) {
    const group = svgEl(doc, "g", {}, a.back ? "vc-arrow is-back" : "vc-arrow");
    group.append(svgEl(doc, "path", { d: a.d }, "vc-arrow-line"));
    group.append(svgEl(doc, "polygon", { points: arrowHead(a.tip, a.dir) }, "vc-arrow-tip"));
    if (a.label) {
      const t = svgEl(doc, "text", { x: a.lx, y: a.ly, "text-anchor": a.back ? "end" : "start" },
        "vc-arrow-label");
      t.textContent = shorten(a.label, 14);
      group.append(t);
    }
    svg.append(group);
  }
  const boxes = new Map();
  const shapeOf = Object.fromEntries(v.nodes.map((n) => [n.id, n.shape]));
  const textOf = Object.fromEntries(v.nodes.map((n) => [n.id, n.text]));
  for (const b of g.boxes) {
    const shape = shapeOf[b.id];
    const group = svgEl(doc, "g", {}, `vc-node is-${shape}`);
    if (shape === "decision") {
      const c = 10;
      const pts = [[b.x + c, b.y], [b.x + b.w - c, b.y], [b.x + b.w, b.y + b.h / 2],
        [b.x + b.w - c, b.y + b.h], [b.x + c, b.y + b.h], [b.x, b.y + b.h / 2]];
      group.append(svgEl(doc, "polygon", { points: pts.map((p) => p.join(",")).join(" ") }, "vc-box"));
    } else {
      const rx = shape === "start" || shape === "end" ? b.h / 2 : 4;
      group.append(svgEl(doc, "rect", { x: b.x, y: b.y, width: b.w, height: b.h, rx }, "vc-box"));
    }
    const t = svgEl(doc, "text", { x: b.cx, y: b.y + b.h / 2 + 4, "text-anchor": "middle" }, "vc-box-text");
    t.textContent = shorten(textOf[b.id], Math.max(4, Math.floor((b.w - 12) / 7)));
    group.append(t);
    boxes.set(b.id, group);
    svg.append(group);
  }
  let at = 0;
  const count = el(doc, "p", "vc-count");
  const line = el(doc, "p", "vc-step");
  line.setAttribute("aria-live", "polite");
  const prev = button(doc, WORDS.previous_step, () => { at = Math.max(0, at - 1); paint(); });
  const next = button(doc, WORDS.next_step, () => { at = Math.min(order.length - 1, at + 1); paint(); });
  function paint() {
    const id = order[at];
    for (const [k, node] of boxes) node.classList.toggle("is-current", k === id);
    count.textContent = fill(WORDS.step_of, { n: at + 1, total: order.length });
    line.textContent = stepLine(v, id);
    prev.disabled = at === 0;
    next.disabled = at === order.length - 1;
  }
  const row = el(doc, "div", "vc-row");
  row.append(prev, next);
  const details = el(doc, "details", "vc-all");
  details.append(el(doc, "summary", "", WORDS.all_steps));
  const list = el(doc, "ol");
  for (const id of order) list.append(el(doc, "li", "", stepLine(v, id)));
  details.append(list);
  root.append(svg, count, line, row, details);
  paint();
}

function drawQuiz(doc, v, root) {
  let at = 0;
  let picked = -1;
  let right = 0;
  const count = el(doc, "p", "vc-count");
  const ask = el(doc, "p", "vc-face");
  const hint = el(doc, "p", "vc-hint", WORDS.pick_an_answer);
  const choices = el(doc, "div", "vc-choices");
  const said = el(doc, "p", "vc-step");
  said.setAttribute("aria-live", "polite");
  const next = button(doc, WORDS.next_question, () => {
    if (at < v.questions.length - 1) {
      at += 1;
      picked = -1;
      paint();
    } else {
      score();
    }
  });
  const body = el(doc, "div", "vc-quiz");
  const row = el(doc, "div", "vc-row");
  row.append(next);
  body.append(count, ask, hint, choices, said, row);
  const end = el(doc, "div", "vc-quiz-end");
  const total = el(doc, "p", "vc-value");
  total.setAttribute("aria-live", "polite");
  const again = button(doc, WORDS.try_again, () => {
    at = 0;
    picked = -1;
    right = 0;
    end.hidden = true;
    body.hidden = false;
    paint();
  });
  end.append(total, again);
  end.hidden = true;
  function pick(i) {
    if (picked !== -1) return;
    picked = i;
    if (i === v.questions[at].answer) right += 1;
    paint();
  }
  function paint() {
    const q = v.questions[at];
    const last = at === v.questions.length - 1;
    count.textContent = fill(WORDS.question_of, { n: at + 1, total: v.questions.length });
    ask.textContent = q.question;
    choices.replaceChildren();
    q.choices.forEach((c, i) => {
      const b = button(doc, c, () => pick(i));
      if (picked !== -1) {
        b.disabled = true;
        const marks = [];
        if (i === picked) marks.push(WORDS.your_answer);
        if (i === q.answer) marks.push(WORDS.right_answer);
        if (marks.length) b.textContent = `${c} (${marks.join(", ")})`;
        b.setAttribute("aria-pressed", i === picked ? "true" : "false");
        b.classList.toggle("is-right", i === q.answer);
      }
      choices.append(b);
    });
    hint.hidden = picked !== -1;
    said.textContent = picked === -1 ? "" : quizLine(q, picked);
    next.textContent = last ? WORDS.see_score : WORDS.next_question;
    next.disabled = picked === -1;
  }
  function score() {
    total.textContent = fill(WORDS.score, { n: right, total: v.questions.length });
    body.hidden = true;
    end.hidden = false;
  }
  root.append(body, end, el(doc, "p", "vc-note", WORDS.not_saved));
  paint();
}

/** One guide step in the list of all the steps: its text, then its detail (with a
 * full stop between them unless the text already ends in one). */
function stepWords(st) {
  if (!st.detail) return st.text;
  return /[.?!:]$/u.test(st.text) ? `${st.text} ${st.detail}` : `${st.text}. ${st.detail}`;
}

function drawSteps(doc, v, root) {
  let at = 0;
  const count = el(doc, "p", "vc-count");
  const line = el(doc, "p", "vc-step");
  line.setAttribute("aria-live", "polite");
  const detail = el(doc, "p", "vc-detail");
  const prev = button(doc, WORDS.previous_step, () => { at = Math.max(0, at - 1); paint(); });
  const next = button(doc, WORDS.next_step, () => { at = Math.min(v.steps.length - 1, at + 1); paint(); });
  function paint() {
    const st = v.steps[at];
    count.textContent = fill(WORDS.step_of, { n: at + 1, total: v.steps.length });
    line.textContent = st.text;
    detail.textContent = st.detail || "";
    detail.hidden = !st.detail;
    prev.disabled = at === 0;
    next.disabled = at === v.steps.length - 1;
  }
  const row = el(doc, "div", "vc-row");
  row.append(prev, next);
  const details = el(doc, "details", "vc-all");
  details.append(el(doc, "summary", "", WORDS.all_steps));
  const list = el(doc, "ol");
  for (const st of v.steps) list.append(el(doc, "li", "", stepWords(st)));
  details.append(list);
  root.append(count, line, detail, row, details);
  paint();
}

/**
 * Draw one visual card. `raw` is what the PC sent; it is checked again here
 * and anything off the menu becomes the UNREADABLE line. `source` is "data"
 * only when the caller knows a chart's numbers are the owner's own data.
 * Returns one element; nothing is added to the page by this function.
 */
export function drawVisual(doc, raw, { source = "model", onSend = null, onCloud = null } = {}) {
  const root = el(doc, "section", "vc-card");
  const v = checkVisual(raw);
  if (!v) {
    root.classList.add("is-unreadable");
    root.append(el(doc, "p", "vc-note", WORDS.unreadable));
    return root;
  }
  root.dataset.type = v.type;
  const title = el(doc, "h3", "vc-title", v.title);
  root.append(title);
  if (v.type === "flashcards") drawFlashcards(doc, v, root);
  else if (v.type === "chart") drawChart(doc, v, root, source);
  else if (v.type === "quiz") drawQuiz(doc, v, root);
  else if (v.type === "steps") drawSteps(doc, v, root);
  else if (v.type === "products") drawProducts(doc, v, root, { onSend, onCloud });
  else drawFlowchart(doc, v, root);
  return root;
}
