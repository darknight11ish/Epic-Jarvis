/**
 * stories-cover.js - "Book cover", inside Finish. Helps someone with no design experience make
 * a very personal prompt for the cover picture and lettering, to copy into an image tool.
 *
 * window.StoriesCover.node() is one element that stays alive while this person is open; the
 * Finish screen puts it on the page. The answers are saved on the PC ("cover"), the prompt is
 * made by code there ("cover_prompt"). ATLAS SENDS NOTHING: copying is all that happens.
 * The little colour and look samples are SVG drawn here, so no colour sits in a stylesheet.
 */
const S = window.Stories;
const { el, state } = S;

const root = el("section", { class: "st-card st-cover", "aria-labelledby": "st-cover-title" });
const answers = el("div", { class: "st-cover-ask" });
const result = el("div", { class: "st-cover-out" });
root.append(el("h3", { id: "st-cover-title" }, "Book cover"),
  el("p", { class: "st-quiet-text" }, "Answer in everyday words. Atlas turns your answers into a detailed request you "
    + "can copy into a picture tool such as Gemini. Atlas sends nothing."),
  el("div", { class: "st-cover-two" }, answers, result));

let owner = "";
let kept = {};                // the answers, as last saved
let step = 0;
let made = null;              // the last cover_prompt answer
let madeFail = "";
let ideas = null;
let edited = null;            // the owner's own changes to the prompt
let asked = 0;
let timer = 0;

/* Typing in a box and then pressing a button saves first, and the redraw used to remove the
   button before the click landed. So a redraw waits until the pointer is up. */
let pressed = false;
let owed = false;
const release = () => {
  pressed = false;
  setTimeout(() => {
    if (!owed || pressed) return;
    owed = false;
    drawAnswers();
  }, 0);
};
document.addEventListener("pointerdown", () => (pressed = true), true);
document.addEventListener("pointerup", release, true);
document.addEventListener("pointercancel", release, true);

const desk = () => state.desk || {};
const choices = (k) => (desk().cover_choices || {})[k] || [];

/* ---- little pictures --------------------------------------------------- */

const NS = "http://www.w3.org/2000/svg";
function svg(w, h, shapes) {
  const root_ = document.createElementNS(NS, "svg");
  root_.setAttribute("viewBox", `0 0 ${w} ${h}`);
  root_.setAttribute("width", w);
  root_.setAttribute("height", h);
  root_.setAttribute("aria-hidden", "true");
  for (const [tag, attrs] of shapes) {
    const node = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (tag === "text") node.textContent = attrs.words;
    root_.append(node);
  }
  return root_;
}
const rect = (x, y, width, height, fill, extra) => ["rect", { x, y, width, height, fill, ...extra }];
const dot = (cx, cy, r, fill, extra) => ["circle", { cx, cy, r, fill, ...extra }];
const path = (d, fill, extra) => ["path", { d, fill, ...extra }];
const stroke = (colour, width, extra) => ({ stroke: colour, "stroke-width": width,
  "stroke-linecap": "round", ...extra });

const COLOURS = {
  earth: ["#c48a2c", "#a64b35", "#6f7a34", "#efe3c6"], sea: ["#0f5e66", "#56718c", "#eef4f4", "#d8c393"],
  sun: ["#d99a2b", "#dd7f6b", "#7a4a2b", "#f6e2b8"], night: ["#14213d", "#33373d", "#1f3a5f", "#f2b544"],
  garden: ["#3f7a3a", "#d9728a", "#f3d568", "#eef3df"], faded: ["#8a6a48", "#e6d7b4", "#8d9fae", "#c9b48a"],
  bold: ["#c8201e", "#14213d", "#f7f3e8", "#f7f3e8"],
};
const swatch = (id) => svg(72, 24, (COLOURS[id] || []).map((c, i) => rect(i * 18, 0, 18, 24, c)));

const HILL = "M0 44 Q18 20 36 32 T72 30 L72 48 L0 48 Z";
const HOUSE = "M24 34 L24 24 L33 17 L42 24 L42 34 Z";
const LOOKS = {
  photo: () => [rect(0, 0, 72, 48, "#d9c6a0"), path(HILL, "#8c7350"), path(HOUSE, "#5a4630"),
    ...[[9, 8], [50, 12], [62, 24], [16, 40], [44, 42], [30, 6]].map(([x, y]) => dot(x, y, 0.8, "#4a3a28"))],
  water: () => [rect(0, 0, 72, 48, "#fbf7ee"), dot(52, 14, 11, "#f2b36b", { opacity: 0.55 }),
    path(HILL, "#6fa8b8", { opacity: 0.55 }), dot(20, 38, 15, "#8fb07a", { opacity: 0.45 }),
    path(HOUSE, "#c46a55", { opacity: 0.65 })],
  oil: () => [rect(0, 0, 72, 48, "#2d4a6b"), path("M4 10 Q20 4 34 11", "none", stroke("#e7b04a", 6)),
    path("M30 18 Q48 12 68 20", "none", stroke("#d9793a", 6)), path(HILL, "#3f6b3a"),
    path("M2 42 Q22 34 40 42 T70 40", "none", stroke("#c9a23c", 5)), path(HOUSE, "#e8dcc0")],
  cut: () => [rect(0, 0, 72, 48, "#f4e6cc"), dot(54, 13, 9, "#e2702f"), path(HILL, "#1f6f6a"),
    path("M0 48 Q24 32 72 42 L72 48 Z", "#123f4a"), path(HOUSE, "#fff8ea", { stroke: "#00000033", "stroke-width": 2 })],
  shapes: () => [rect(0, 0, 72, 48, "#f3ede0"), dot(54, 14, 10, "#e4572e"),
    path("M6 48 L30 16 L54 48 Z", "#17395c"), rect(46, 30, 16, 18, "#f2b134")],
  stitch: () => [rect(0, 0, 72, 48, "#e9dfc9"),
    path(HILL, "none", stroke("#3d7a4d", 2.5, { "stroke-dasharray": "4 3" })),
    path(HOUSE + " M30 34 L30 28 L36 28 L36 34", "none", stroke("#a63d40", 2, { "stroke-dasharray": "3 2.5" })),
    dot(55, 13, 8, "none", stroke("#c98a1f", 2.5, { "stroke-dasharray": "3 3" }))],
  print: () => [rect(0, 0, 72, 48, "#efe6d2"), path(HILL, "#23211e"), dot(52, 14, 9, "#b23a2a"), path(HOUSE, "#b23a2a"),
    path("M4 40 H30 M40 42 H68 M8 45 H50", "none", stroke("#efe6d2", 1.4))],
  pencil: () => [rect(0, 0, 72, 48, "#fcfbf7"), dot(54, 13, 9, "#f0d9a0", { opacity: 0.6 }),
    path("M0 42 Q18 20 36 32 T72 30", "none", stroke("#4a4a4a", 1)),
    path(HOUSE, "none", stroke("#4a4a4a", 1)), path("M8 44 l8 -6 M14 45 l8 -6 M20 46 l8 -6", "none",
      stroke("#8a8a8a", 0.8))],
};
const FEELINGS = {
  warm: ["#7a4024", "#f2b866"], wistful: ["#6e7c8c", "#d6dde2"], brave: ["#101418", "#c9752e"],
  funny: ["#4cb6e8", "#ffe36b"], grand: ["#1d3a66", "#f29a5c"], calm: ["#7fa79a", "#e6efe4"],
  mystery: ["#0e1430", "#3b2f5c"],
};
const feelingPic = (id) => {
  const [sky, glow] = FEELINGS[id] || ["#555555", "#999999"];
  return svg(48, 32, [rect(0, 0, 48, 32, sky),
    dot(24, 26, 10, glow), path("M0 26 Q24 18 48 26 L48 32 L0 32 Z", "#1a1a1a",
    { opacity: 0.55 })]);
};
const page = (w, h, inner) => svg(48, 48, [rect((48 - w) / 2, (48 - h) / 2, w, h, "#e9e4d8", { rx: 2 }), ...inner]);
const SHAPE_PICS = {
  book: () => page(28, 42, []), square: () => page(38, 38, []), tall: () => page(22, 44, []),
};
const PLACE_PICS = {
  centre: () => page(30, 42, [dot(24, 26, 9, "#33465e")]), small: () => page(30, 42, [dot(24, 37, 4, "#33465e")]),
  close: () => page(30, 42, [rect(9, 19, 30, 26, "#33465e")]),
  far: () => page(30, 42, [path("M9 36 H39", "none", stroke("#33465e", 2)), dot(27, 33, 2.5, "#33465e")]),
};
function sample(key, id) {
  if (key === "colours") return swatch(id);
  if (key === "look") return LOOKS[id] ? svg(72, 48, LOOKS[id]()) : null;
  if (key === "feeling") return feelingPic(id);
  if (key === "shape") return SHAPE_PICS[id] ? SHAPE_PICS[id]() : null;
  if (key === "place") return PLACE_PICS[id] ? PLACE_PICS[id]() : null;
  if (key === "letters") return el("span", { class: `st-type st-type-${id}`, "aria-hidden": "true" }, "Our Story");
  return null;
}

/* ---- the questions ----------------------------------------------------- */

function steps() {
  const q = Object.fromEntries((desk().cover_questions || []).map((x) => [x.id, x]));
  const own = (id, parts) => ({ id, ask: (q[id] || {}).ask || id, why: (q[id] || {}).why || "", parts });
  return [
    { id: "words", ask: "What words go on the front?", why: "Leave any box empty to leave those words off.",
      parts: [["text", "title", "The title", 120], ["text", "subtitle", "A second line, if you like", 160],
        ["text", "author", "Whose name goes on it", 80]] },
    own("picture", [["text", "picture", "The one thing", 300, true], ["pictures"], ["ideas"]]),
    own("feeling", [["chips", "feeling"], ["text", "own_feeling", "Or say it your way", 160]]),
    own("detail", [["text", "detail", "The tiny detail", 300, true]]),
    own("era", [["text", "era", "When and where", 120]]),
    own("look", [["chips", "look"], ["text", "own_look", "Or describe the look yourself", 160]]),
    own("colours", [["chips", "colours"], ["text", "own_colours", "Or name your own colours", 160]]),
    own("letters", [["chips", "letters"]]),
    { id: "shape", ask: "What shape, and where does the thing sit?", why: "A book cover is taller than it is wide.",
      parts: [["chips", "shape", "Shape"], ["chips", "place", "Where it sits"]] },
    own("never", [["text", "never", "What to keep out", 300, true]]),
  ];
}

const done = (s) => s.parts.some(([kind, key]) => (kind === "chips" || kind === "text") && !!kept[key]);

/* The newest save, so "Give me three ideas" waits for the answer still on its way. */
let saving = Promise.resolve();

function keep(change) {
  saving = save(change);
  return saving;
}

async function save(change) {
  const person = owner;
  if (Object.entries(change).every(([k, v]) => (kept[k] || "") === v)) return true;
  Object.assign(kept, change);
  const res = await S.do({ do: "cover", person, ...change });
  if (person !== owner) return false;
  if (!res.ok) {
    S.say(res);
    return false;
  }
  kept = { ...res.cover };
  if (pressed) owed = true;
  else drawAnswers();
  clearTimeout(timer);
  timer = setTimeout(build, 150);
  return true;
}

async function build() {
  const person = owner;
  const ask = ++asked;
  const res = await S.do({ do: "cover_prompt", person });
  if (ask !== asked || person !== owner) return;
  made = res.ok ? res : null;
  madeFail = res.ok ? "" : res.said;
  drawResult();
}

function chips(key, label) {
  const own = { feeling: "own_feeling", look: "own_look", colours: "own_colours" }[key];
  return el("fieldset", { class: "st-chips" }, el("legend", { class: label ? "" : "st-sr" }, label || key),
    choices(key).map((c) => el("button", { type: "button", class: `st-chip chip-${key}`, "data-k": `cv-${key}-${c.id}`,
      "aria-pressed": String(kept[key] === c.id), title: c.about,
      onclick: () => keep({ [key]: kept[key] === c.id ? "" : c.id, ...(own && kept[own] ? { [own]: "" } : {}) }) },
    sample(key, c.id), el("span", {}, c.name))));
}

function textBox([, key, label, max, long]) {
  const input = el(long ? "textarea" : "input", { type: long ? null : "text", maxlength: max, rows: long ? 2 : null,
    "data-k": `cv-${key}`, id: `st-cv-${key}`, value: kept[key] || "" });
  input.addEventListener("change", () => keep({ [key]: input.value.trim() }));
  return S.box(label, input);
}

function pictureChips() {
  const list = (state.person && state.person.pictures) || [];
  if (!list.length) return null;
  return el("div", { class: "st-fromstory" }, el("h4", {}, "Things that keep coming back in their story"),
    el("div", { class: "st-row" }, list.map((p) => el("button", { type: "button", class: "st-chip plain",
      "data-k": `cv-pic-${p.words}`, "aria-pressed": String(kept.picture === p.words), title: p.from,
      onclick: () => keep({ picture: p.words }) }, el("span", {}, p.words), el("small", {}, p.from)))));
}

function ideasBlock() {
  const go = el("button", { type: "button", class: "st-btn", "data-k": "cv-ideas", onclick: async () => {
    const person = owner;
    go.disabled = true;
    go.textContent = "Thinking…";
    await saving;                 // typing then pressing this: the save goes first
    const res = await S.do({ do: "cover_ideas", person });
    if (person !== owner) return;
    if (!res.ok) S.say(res);
    else ideas = res;
    drawAnswers();
  } }, "Give me three ideas");
  return el("div", { class: "st-ideas" }, go,
    ideas ? el("p", { class: "st-quiet-text" }, ideas.said) : null,
    ideas ? el("ul", {}, ideas.scenes.map((s, i) => el("li", { class: kept.scene === s.scene ? "picked" : "" },
      el("strong", {}, s.name), el("span", {}, s.scene), s.why ? el("span", { class: "st-quiet-text" }, s.why) : null,
      el("button", { type: "button", class: "st-btn", "data-k": `cv-idea-${i}`, "aria-label": `Use: ${s.name}`,
        onclick: () => keep({ scene: s.scene }) }, "Use this one")))) : null,
    kept.scene ? textBox(["text", "scene", "The scene, change it as you like", 700, true]) : null);
}

function drawAnswers() {
  const all = steps();
  step = Math.max(0, Math.min(step, all.length - 1));
  const s = all[step];
  const go = (n) => {
    step = n;
    drawAnswers();
    const first = answers.querySelector(".st-cover-q input, .st-cover-q textarea, .st-cover-q button");
    if (first) first.focus();
  };
  const at = document.activeElement;
  const focus = at && answers.contains(at) ? at.dataset.k : "";
  answers.replaceChildren(
    el("ol", { class: "st-steps", "aria-label": "The questions" }, all.map((x, i) => el("li", {},
      el("button", { type: "button", class: done(x) ? "done" : "", "aria-current": i === step ? "step" : null,
        "data-k": `cv-step-${i}`, "aria-label": `Question ${i + 1}: ${x.ask}${done(x) ? " (answered)" : ""}`,
        onclick: () => go(i) }, String(i + 1))))),
    el("div", { class: "st-cover-q" }, el("p", { class: "st-quiet-text" }, `Question ${step + 1} of ${all.length}`),
      el("h4", {}, s.ask), s.why ? el("p", { class: "st-quiet-text" }, s.why) : null,
      ...s.parts.map((part) => (part[0] === "chips" ? chips(part[1], part[2]) : part[0] === "text" ? textBox(part)
        : part[0] === "pictures" ? pictureChips() : ideasBlock())).filter(Boolean)),
    el("div", { class: "st-row" },
      el("button", { type: "button", class: "st-btn", disabled: step === 0, "data-k": "cv-back",
        onclick: () => go(step - 1) }, "Back"),
      el("button", { type: "button", class: "st-btn st-primary", disabled: step === all.length - 1, "data-k": "cv-next",
        onclick: () => go(step + 1) }, "Next question")));
  if (focus) {
    const back = answers.querySelector(`[data-k="${CSS.escape(focus)}"]`);
    if (back) back.focus({ preventScroll: true });
  }
}

/* ---- the prompt -------------------------------------------------------- */

async function copy(text, what) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const area = el("textarea", { class: "st-sr", value: text });
    document.body.append(area);
    area.select();
    const ok = document.execCommand("copy");
    area.remove();
    if (!ok) return S.toast("It could not be copied. Select the words and press Ctrl and C.", true);
  }
  S.toast(`${what} copied. Paste it into the picture tool you choose.`);
}

const copyButton = (label, text, what, cls, key) => el("button", { type: "button", class: cls || "st-btn",
  "data-k": key, onclick: () => copy(text(), what) }, label);

async function addPicture(file) {
  const person = owner;
  S.toast(`Saving ${file.name}…`);
  S.say(await S.upload(file, { into: "files", person }));
  await S.reload();
}

function drawResult() {
  if (!made) {
    result.replaceChildren(el("h4", {}, "Your request"), el("p", { class: "st-quiet-text" },
      (state.family && /kept private/i.test(madeFail) ? "Your answers touch something private, so no request was made."
        : madeFail) || "It appears here as you answer, starting with question 2."));
    return;
  }
  const look = made.look.filter((l) => !state.family || !(made.private_look || []).includes(l));
  const box = el("textarea", { class: "st-prompt", "data-k": "cv-prompt", 
    "aria-label": "The request, you can change it",
    rows: 16, value: edited === null ? made.prompt : edited });
  box.addEventListener("input", () => (edited = box.value));
  const file = el("input", { type: "file", id: "st-cover-file", class: "st-file-pick", accept: ".jpg,.jpeg,.png,.webp",
    "data-k": "cv-file", onchange: (e) => e.target.files[0] && addPicture(e.target.files[0]) });
  result.replaceChildren(...[el("h4", {}, "Your request"),
    made.said ? el("p", { class: "st-quiet-text" }, made.said) : null, box,
    edited === null ? null : el("div", { class: "st-row" }, el("span", { class: "st-quiet-text" },
      "Your own changes are kept."), el("button", { type: "button", class: "st-btn", "data-k": "cv-fresh",
      onclick: () => {
        edited = null;
        drawResult();
      } }, "Start again from my answers")),
    el("div", { class: "st-before", role: "note" }, el("h4", {}, "Before you copy"), el("p", {}, made.sent),
      look.length ? el("ul", {}, look.map((l) => el("li", {}, l))) : null),
    el("div", { class: "st-row" },
      copyButton("Copy", () => box.value, "The request", "st-btn st-primary", "cv-copy"),
      copyButton("Copy without lettering", () => made.plain,
        "The version without lettering", "st-btn", "cv-copy-plain")),
    made.missing.length ? el("p", { class: "st-quiet-text" }, `Still open: ${made.missing.join(" ")}`) : null,
    el("h4", {}, "Then, to change one thing at a time"),
    el("ul", { class: "st-follow" }, made.next.map((n, i) => el("li", {}, el("span", {}, n),
      copyButton("Copy", () => n, "That line", "st-btn", `cv-next-${i}`)))),
    el("h4", {}, "How to use it"), el("ol", { class: "st-how" }, made.how.map((h) => el("li", {}, h))),
    el("p", {}, el("label", { for: "st-cover-file", class: "st-btn" },
      "Add the finished picture to their files"), file)]
    .filter(Boolean));
}

/* ---- wiring ------------------------------------------------------------ */

function load(person) {
  const fresh = owner !== person.id;
  if (fresh) {
    owner = person.id;
    step = 0;
    made = null;
    madeFail = "";
    ideas = null;
    edited = null;
  }
  // Never redraw under someone who is typing here.
  if (!fresh && root.contains(document.activeElement)) return;
  const changed = fresh || JSON.stringify(kept) !== JSON.stringify(person.cover || {});
  kept = { ...(person.cover || {}) };
  drawAnswers();
  if (fresh) drawResult();
  if (changed && (kept.picture || kept.scene)) build();
}

S.on("open", () => {
  owner = "";
  kept = {};
  asked++;
  clearTimeout(timer);
  answers.replaceChildren();
  result.replaceChildren();
});
S.on("person", load);
S.on("family", () => { if (owner) drawResult(); });

window.StoriesCover = { node: () => root };
