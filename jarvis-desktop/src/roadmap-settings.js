/**
 * Settings -> "What's built and tested" (2026-12-30, GET /api/roadmap/status),
 * with the Roadmap under it (2026-12-16; jarvis_roadmap.py, GET /api/roadmap).
 *
 * The owner's ask: ideas and work in progress inside Atlas, by status, with
 * pictures shown and links to tap. Read-only: changes are made by chat, each
 * behind one approval card. Every word about an idea is the PC's own text and
 * is put on the page as text, never as markup.
 *
 * THREE Rust commands (src-tauri/src/roadmap_view.rs): get_testing_status,
 * get_roadmap and get_roadmap_file {slug, name}. Pictures and documents are fetched only when
 * an idea is opened.
 *
 * @module roadmap-settings
 */

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

export const PICTURE_MIMES = ["image/png", "image/jpeg", "image/gif", "image/webp"];

/** Only an http or https address becomes a link. */
export function webLink(url) {
  return /^https?:\/\/[^\s]+$/i.test(String(url || "")) ? String(url) : "";
}

/** The topic buttons: "All", then the PC's own topics with how many ideas each
 * has. None from a PC that sends no topics. */
export function topicChoices(view) {
  const topics = Array.isArray(view && view.topics) ? view.topics : [];
  const ideas = Array.isArray(view && view.ideas) ? view.ideas : [];
  if (!topics.length) return [];
  return [{ id: "", label: `All (${ideas.length})` }].concat(topics.map((t) => (
    { id: t.id, label: `${t.label} (${ideas.filter((i) => i.topic === t.id).length})` })));
}

/** The ideas under each status, in the PC's own status order, empty ones left
 * out; with a `topic`, only that topic's. */
export function groups(view, topic = "") {
  const ideas = (Array.isArray(view && view.ideas) ? view.ideas : [])
    .filter((i) => !topic || i.topic === topic);
  return (Array.isArray(view && view.statuses) ? view.statuses : [])
    .map((s) => ({ label: s.label, ideas: ideas.filter((i) => i.status === s.id) }))
    .filter((g) => g.ideas.length > 0);
}

/** A picture's `src`, or "" when the answer is not one of the four picture kinds. */
export function pictureSrc(file) {
  if (!file || !PICTURE_MIMES.includes(file.mime) || !/^[A-Za-z0-9+/=]+$/.test(file.data || "")) {
    return "";
  }
  return `data:${file.mime};base64,${file.data}`;
}

function node(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined) el.textContent = text;
  return el;
}

function para(into, label, text) {
  if (!text) return;
  const line = node("p", "sc-line", `${label}: ${text}`);
  line.style.whiteSpace = "pre-line"; // keep the idea file's line breaks
  into.append(line);
}

async function showFile(slug, name, into) {
  into.textContent = "Loading…";
  try {
    const file = await TAURI.core.invoke("get_roadmap_file", { slug, name });
    into.textContent = "";
    const src = pictureSrc(file);
    if (src) {
      const img = node("img", "");
      img.src = src;
      img.alt = name;
      img.style.maxWidth = "100%";
      into.append(img);
    } else if (typeof file.text === "string") {
      const pre = node("pre", "note", file.text);
      pre.style.whiteSpace = "pre-wrap";
      into.append(pre);
    } else {
      into.append(node("p", "note", `${name} is in the repository; open it there.`));
    }
  } catch (error) {
    into.textContent = String(error);
  }
}

function ideaBlock(idea) {
  const box = node("details", "");
  const waiting = idea.pending ? " (waiting to be merged)" : "";
  box.append(node("summary", "", `${idea.title}${waiting}`));
  para(box, "Asked", idea.asked);
  para(box, "Where it stands", idea.stands);
  for (const d of idea.decisions || []) para(box, "To decide", d);
  for (const link of idea.links || []) {
    const url = webLink(link.url);
    if (!url) continue;
    const a = node("a", "", link.label);
    a.href = url;
    a.dataset.external = "1";
    const line = node("p", "sc-line");
    line.append(a);
    box.append(line);
  }
  const files = node("div", "");
  box.append(files);
  let loaded = false;
  box.addEventListener("toggle", () => {
    if (!box.open || loaded) return;
    loaded = true;
    for (const att of idea.attachments || []) {
      const holder = node("div", "");
      if (att.kind === "picture") {
        files.append(holder);
        showFile(idea.slug, att.name, holder);
      } else {
        const open = node("button", "btn small", `Open ${att.name}`);
        open.type = "button";
        open.addEventListener("click", () => showFile(idea.slug, att.name, holder));
        files.append(open, holder);
      }
    }
  });
  return box;
}

let topic = "";

export function paint(view) {
  const choices = topicChoices(view);
  if (!choices.some((c) => c.id === topic)) topic = "";
  const bar = $("rm-topics");
  bar.textContent = "";
  bar.hidden = !choices.length;
  for (const choice of choices) {
    const button = node("button", "btn small choice", choice.label);
    button.type = "button";
    button.setAttribute("aria-pressed", String(choice.id === topic));
    button.addEventListener("click", () => {
      topic = choice.id;
      paint(view);
      bar.querySelector('[aria-pressed="true"]')?.focus();
    });
    bar.append(button);
  }
  const rows = $("rm-rows");
  const status = $("rm-status");
  rows.textContent = "";
  status.textContent = view && view.ok === false ? view.error || "The roadmap could not be read." : "";
  for (const group of groups(view, topic)) {
    rows.append(node("h4", "subhead", `${group.label} (${group.ideas.length})`));
    for (const idea of group.ideas) rows.append(ideaBlock(idea));
  }
}

// ---------------------------------------------- what is built and tested

const RESULT_WORDS = {
  passed: ["passed", "ok"],
  partly: ["partly worked", "some"],
  failed: ["failed", "bad"],
  blocked: ["blocked", "bad"],
};

/** "2026-12-21" as "21 Dec 2026"; anything else as it is. */
export function dayWords(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ""));
  const months = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
  return m && months[m[2] - 1] ? `${Number(m[3])} ${months[m[2] - 1]} ${m[1]}` : String(iso || "");
}

/** The words for one device. Nothing on record is "not tried", never a pass. */
export function deviceMark(row, device) {
  const name = device === "pc" ? "PC" : "Phone";
  const only = device === "pc" ? "phone" : "desktop";
  if (row.surface === only && !row[device]) return null;
  const seen = row[device];
  const known = seen && RESULT_WORDS[seen.result];
  if (!known) return { text: `${name}: not tried`, tone: "" };
  return { text: `${name}: ${known[0]} ${dayWords(seen.date)}`, tone: known[1] };
}

const LIVE_WORDS = {
  same: "Chat and Live",
  tap: "Chat; Live needs a tap",
  file: "Chat; needs a file or screen",
  no: "Not in Atlas Live",
  unchecked: "Live: not checked",
};

export function liveMark(row) {
  return { text: LIVE_WORDS[row.live] || LIVE_WORDS.unchecked,
           tone: row.live === "tap" || row.live === "file" || row.live === "no" ? "some" : "" };
}

/** Whether a row belongs under a filter button and the search box. */
export function shows(row, filter, find) {
  const q = String(find || "").trim().toLowerCase();
  if (q && !`${row.title} ${row.group}`.toLowerCase().includes(q)) return false;
  if (filter === "untested") return !row.pc && !row.phone;
  if (filter === "trouble") {
    return [row.pc, row.phone].some((d) => d && (d.result === "failed" || d.result === "blocked"));
  }
  if (filter === "live") return ["tap", "file", "no"].includes(row.live);
  return true;
}

export function summaryWords(view) {
  if (!view || view.ok === false) return (view && view.error) || "The test record could not be read.";
  const t = view.totals || {};
  return `${t.tried} of ${t.all} features and tools have been tried on a real device `
    + `(${t.passed} passed on every device tried, ${t.trouble} failed or blocked). Record checked ${dayWords(view.checked)}.`;
}

function mark(into, made) {
  if (!made) return;
  const el = node("span", "as-mark", made.text);
  el.dataset.tone = made.tone;
  into.append(el);
}

function statusRow(row) {
  const item = node("div", "as-item");
  item.append(node("span", "as-name", row.title));
  const marks = node("span", "as-marks");
  mark(marks, deviceMark(row, "pc"));
  mark(marks, deviceMark(row, "phone"));
  mark(marks, liveMark(row));
  item.append(marks);
  if (row.live_why) item.append(node("span", "as-why", row.live_why));
  for (const [device, name] of [["pc", "PC"], ["phone", "Phone"]]) {
    if (row[device] && row[device].note) {
      item.append(node("span", "as-why", `${name}: ${row[device].note}`));
    }
  }
  return item;
}

const state = { view: null, filter: "all", find: "" };

export function paintStatus() {
  const view = state.view;
  $("as-summary").textContent = summaryWords(view);
  const into = $("as-rows");
  into.textContent = "";
  const all = view && Array.isArray(view.rows) ? view.rows : [];
  const wanted = all.filter((r) => shows(r, state.filter, state.find));
  const groupsSeen = [...new Set(wanted.map((r) => r.group))];
  for (const name of groupsSeen) {
    const rows = wanted.filter((r) => r.group === name);
    const box = node("details", "");
    box.open = state.find.trim() !== "" || state.filter === "trouble";
    box.append(node("summary", "", `${name} (${rows.length})`));
    // Filled when first opened, so 300 rows are not all drawn at once.
    let filled = false;
    const fill = () => {
      if (filled || !box.open) return;
      filled = true;
      for (const row of rows) box.append(statusRow(row));
    };
    box.addEventListener("toggle", fill);
    fill();
    into.append(box);
  }
  if (all.length && !wanted.length) into.append(node("p", "note", "Nothing matches."));
}

async function loadStatus() {
  try {
    state.view = await TAURI.core.invoke("get_testing_status");
  } catch (error) {
    state.view = { ok: false, error: String(error), rows: [] };
  }
  paintStatus();
}

async function load() {
  try {
    paint(await TAURI.core.invoke("get_roadmap"));
  } catch (error) {
    $("rm-status").textContent = String(error);
  }
}

if (IS_TAURI && typeof document !== "undefined" && $("roadmap")) {
  $("rm-refresh").addEventListener("click", () => {
    load();
    loadStatus();
  });
  for (const button of document.querySelectorAll("#atlas-status [data-as]")) {
    button.addEventListener("click", () => {
      state.filter = button.dataset.as;
      for (const other of document.querySelectorAll("#atlas-status [data-as]")) {
        other.setAttribute("aria-pressed", String(other === button));
      }
      paintStatus();
    });
  }
  $("as-find").addEventListener("input", (event) => {
    state.find = event.target.value;
    paintStatus();
  });
  load();
  loadStatus();
}
