/**
 * lab.js - Atlas Lab: the testing notes and the borrowed-from-GitHub list.
 *
 * The features come from features.json (the same list the Features page
 * draws), so a new feature shows up here as "Not tested" by itself. The notes
 * are kept by lab.rs in atlas-lab.json on this PC. Everything is written with
 * textContent.
 */

const THEMES = ["deep-space", "paper", "high-contrast"];
try {
  const saved = localStorage.getItem("jarvis.theme");
  if (THEMES.includes(saved)) document.documentElement.setAttribute("data-theme", saved);
} catch {
  /* private mode - the default theme is correct */
}

const invoke = (...args) => window.__TAURI__.core.invoke(...args);
const $ = (id) => document.getElementById(id);

/** What the owner can pick, and how a row says it. */
const RESULTS = [
  ["", "Not tested"],
  ["passed", "Passed"],
  ["partly", "Partly"],
  ["failed", "Failed"],
  ["blocked", "Blocked"],
];
const WORDS = Object.fromEntries(RESULTS);

let features = [];
let notes = {};
// What was already seen or missing (lab-known.json). Shown apart from the
// owner's own results and never counted as one.
let known = {};

function make(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}

function today() {
  const d = new Date();
  const two = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
}

const resultOf = (id) => (notes[id] && notes[id].status) || "";

function summaryLine() {
  const tested = features.filter((f) => resultOf(f.id)).length;
  const passed = features.filter((f) => resultOf(f.id) === "passed").length;
  $("lab-sub").textContent =
    `${features.length} features. ${tested} tested, ${passed} passed, ` +
    `${features.length - tested} not tested.`;
}

function row(entry) {
  const item = make("details", "lab-item");
  item.dataset.id = entry.id;
  const summary = make("summary", "", entry.title);
  const mark = make("span", "lab-mark", WORDS[resultOf(entry.id)]);
  summary.appendChild(mark);
  item.appendChild(summary);

  item.appendChild(make("p", "note", `How to try it: ${entry.where}`));
  if (entry.limit) item.appendChild(make("p", "note", `Known gap: ${entry.limit}`));
  if (known[entry.id]) item.appendChild(make("p", "note lab-known", `Already known: ${known[entry.id]}`));

  const controls = make("div", "lab-row");
  const pick = make("select");
  pick.setAttribute("aria-label", `Result for ${entry.title}`);
  for (const [value, words] of RESULTS) {
    const option = make("option", "", words);
    option.value = value;
    pick.appendChild(option);
  }
  pick.value = resultOf(entry.id);
  const note = make("input");
  note.type = "text";
  note.maxLength = 500;
  note.placeholder = "What happened, or what is missing";
  note.setAttribute("aria-label", `Note for ${entry.title}`);
  note.value = (notes[entry.id] && notes[entry.id].note) || "";
  const save = make("button", "btn", "Save");
  save.type = "button";
  const when = make("span", "lab-mark", notes[entry.id] ? notes[entry.id].when : "");
  save.addEventListener("click", async () => {
    const value = { status: pick.value, note: note.value.trim(), when: today() };
    try {
      await invoke("lab_set_result", {
        id: entry.id, status: value.status, note: value.note, date: value.when,
      });
    } catch (error) {
      $("lab-status").textContent = `Not saved: ${error}`;
      return;
    }
    if (value.status || value.note) notes[entry.id] = value;
    else delete notes[entry.id];
    mark.textContent = WORDS[value.status];
    when.textContent = value.when;
    $("lab-status").textContent = `Saved: ${entry.title}.`;
    summaryLine();
  });
  controls.append(pick, note, save, when);
  item.appendChild(controls);
  return item;
}

function draw() {
  const want = $("lab-filter").value;
  const shown = features.filter((f) => {
    const result = resultOf(f.id);
    if (want === "untested") return !result;
    if (want === "known") return Boolean(known[f.id]);
    if (want === "problems") return ["partly", "failed", "blocked"].includes(result);
    return true;
  });
  const list = $("lab-list");
  list.textContent = "";
  const groups = new Map();
  for (const entry of shown) {
    if (!groups.has(entry.group)) groups.set(entry.group, []);
    groups.get(entry.group).push(entry);
  }
  for (const [name, rows] of groups) {
    const section = make("section", "card");
    section.appendChild(make("h2", "", name));
    for (const entry of rows) section.appendChild(row(entry));
    list.appendChild(section);
  }
  if (!shown.length) list.appendChild(make("p", "note", "Nothing matches."));
  summaryLine();
}

function tab(name) {
  for (const id of ["testing", "market"]) {
    $(`lab-${id}`).hidden = id !== name;
    $(`lab-tab-${id}`).setAttribute("aria-pressed", String(id === name));
  }
}

async function read(file) {
  const answer = await fetch(file, { cache: "no-store" });
  if (!answer.ok) throw new Error(`${file} could not be read`);
  return answer.json();
}

async function start() {
  $("lab-tab-testing").addEventListener("click", () => tab("testing"));
  $("lab-tab-market").addEventListener("click", () => tab("market"));
  $("lab-filter").addEventListener("change", draw);
  try {
    const projects = await read("lab-market.json");
    for (const p of projects) {
      const words = [p.name, p.license ? `licence: ${p.license}` : "", p.url];
      $("lab-projects").appendChild(make("li", "", words.filter(Boolean).join(" — ")));
    }
    features = await read("features.json");
    notes = await invoke("lab_results");
    known = (await read("lab-known.json")).notes;
    draw();
  } catch (error) {
    $("lab-sub").textContent = "Atlas Lab could not be read.";
    $("lab-status").textContent = String(error && error.message ? error.message : error);
  }
}

start();
