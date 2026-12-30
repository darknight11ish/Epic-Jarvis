/**
 * "How Atlas is doing" (the owner's ask, 2026-12-30): how fast and how often
 * Atlas answered. A simple page with a few figures first; one tap for the
 * detailed one, with filters, one chart at a time picked by chips, and tables
 * by model and by tool.
 *
 * Read by brain_speed_trends (src-tauri/src/brain/speed_trends.rs) from
 * `GET /api/speed/trends`: totals only, never a word of a conversation.
 * Nothing is kept here. The phone draws the same (net/SpeedTrends.kt).
 */

const MONTHS = ["January", "February", "March", "April", "May", "June", "July",
  "August", "September", "October", "November", "December"];

export const RANGES = [[7, "7 days"], [30, "30 days"], [90, "90 days"], [364, "1 year"]];

/** "3 October" from "2026-10-03". */
export function dayWords(day, short = false) {
  const [, m, d] = String(day || "").split("-").map(Number);
  if (!m || !d) return "";
  return `${d} ${short ? MONTHS[m - 1].slice(0, 3) : MONTHS[m - 1]}`;
}

export const seconds = (ms) => (typeof ms === "number" ? `${(ms / 1000).toFixed(1)} s` : "—");
const whole = (v) => (typeof v === "number" ? String(Math.round(v)) : "—");
const percent = (v) => (typeof v === "number" ? `${Math.round(v)}%` : "—");

/** The charts, in chip order: [id, chip, title, figure of a day, how to write it]. */
export const CHARTS = [
  ["answers", "Answers", "Answers", (d) => d.answers, whole],
  ["first", "Starts writing", "Time before Atlas started writing (usual)", (d) => d.first_word_ms, seconds],
  ["total", "Whole answer", "Time for a whole answer (usual)", (d) => d.total_ms, seconds],
  ["speed", "Writing speed", "Writing speed (words a second)", (d) => d.words_per_s, whole],
  ["card", "On graphics card", "Share of the model on the graphics card", (d) => d.on_gpu_percent, percent],
  ["reused", "Prompt reused", "Share of the prompt Atlas did not have to read again", (d) => d.reused_percent, percent],
];

/** "31 more than the 7 days before". */
export function moreWords(now, before) {
  const d = now - before;
  if (!d) return "the same as the 7 days before";
  return `${Math.abs(d)} ${d > 0 ? "more" : "fewer"} than the 7 days before`;
}

/** The ranges worth offering: a year only once the records reach past 90 days. */
export function ranges(data) {
  const start = Date.parse(data?.records_start || "");
  const today = Date.parse(data?.today || "");
  const old = today - start > 90 * 86400000;
  return RANGES.filter(([days]) => days !== 364 || old);
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function press(label, pressed, onClick, className = "btn small") {
  const b = el("button", className, label);
  b.type = "button";
  if (pressed !== null) b.setAttribute("aria-pressed", pressed ? "true" : "false");
  b.addEventListener("click", onClick);
  return b;
}

/** One chart: the figure above each bar, the date below, today marked unfinished. */
function bars(data, figure, write) {
  const list = el("ul", "trends-bars");
  const entries = data.days || [];
  const most = Math.max(0, ...entries.map((d) => figure(d) || 0));
  entries.forEach((d, i) => {
    const value = figure(d);
    const last = i === entries.length - 1;
    const item = el("li");
    item.append(el("span", "trends-value", typeof value === "number" ? write(value) : "—"));
    const room = el("span", "trends-room");
    const bar = el("span", `trends-bar${last ? " unfinished" : ""}`);
    bar.style.height = most && value ? `${Math.max(2, (value * 100) / most)}%` : "0";
    room.append(bar);
    item.append(room);
    const week = data.step_days > 1;
    item.append(el("span", "trends-day",
      last ? (week ? "Last 7 days" : "Today, so far") : `${week ? "from " : ""}${dayWords(d.day, true)}`));
    list.append(item);
  });
  return list;
}

function box(title, ...children) {
  const node = el("section", "trends-box");
  node.append(el("h3", "subhead", title), ...children);
  return node;
}

function big(title, figure, under) {
  return box(title, el("p", "trends-big", figure), el("p", "note", under));
}

function table(head, lines) {
  const wrap = el("div", "trends-table");
  const t = el("table");
  const top = el("tr");
  head.forEach((h) => {
    const th = el("th", null, h);
    th.scope = "col";
    top.append(th);
  });
  t.append(top);
  lines.forEach((cells) => {
    const tr = el("tr");
    cells.forEach((c) => tr.append(el("td", null, c)));
    t.append(tr);
  });
  wrap.append(t);
  return wrap;
}

const startsOn = (data) =>
  data.records_start ? `Records start on ${dayWords(data.records_start)}.` : "No answers are recorded yet.";

function simplePage(data, more) {
  const week = data.this_week || {};
  const before = data.last_week || {};
  const was = (ms) => (typeof ms === "number" ? `usual; was ${seconds(ms)} the 7 days before` : "usual");
  const stats = el("div", "trends-stats");
  stats.append(
    big("Answers, last 7 days", whole(week.answers), moreWords(week.answers || 0, before.answers || 0)),
    big("Before Atlas started writing, last 7 days", seconds(week.first_word_ms), was(before.first_word_ms)),
    big("A whole answer, last 7 days", seconds(week.total_ms), was(before.total_ms)),
  );
  return [
    stats,
    box("Answers each day, last 7 days", bars(data, (d) => d.answers, whole)),
    box("In short", el("p", null, data.sentence || ""),
      el("p", "note", `${data.counted || ""} ${startsOn(data)}`)),
    press("More detail", null, more),
  ];
}

function select(label, options, value, onChange) {
  const wrap = el("label", "trends-filter", `${label} `);
  const s = el("select");
  options.forEach(([v, words]) => {
    const o = el("option", null, words);
    o.value = v;
    s.append(o);
  });
  s.value = value;
  s.addEventListener("change", () => onChange(s.value));
  wrap.append(s);
  return wrap;
}

function detailPage(data, state, change) {
  const [, , title, figure, write] = CHARTS.find((c) => c[0] === state.chart) || CHARTS[0];
  const rangeWords = (RANGES.find(([d]) => d === state.days) || RANGES[0])[1];
  const each = data.step_days > 1 ? "each week" : "each day";
  const shown = data.shown || {};

  const range = el("div", "row-actions trends-chips");
  range.setAttribute("role", "group");
  range.setAttribute("aria-label", "How far back");
  ranges(data).forEach(([days, words]) =>
    range.append(press(words, days === state.days, () => change({ days }))));

  const models = [["", "all"], ...(data.model_names || []).map((m) => [m, m])];
  if (state.model && !(data.model_names || []).includes(state.model)) models.push([state.model, state.model]);
  const filters = el("div", "row-actions trends-chips");
  filters.append(
    select("Model:", models, state.model, (model) => change({ model })),
    select("Needed a tool:", [["", "either"], ["with", "yes"], ["without", "no"]], state.tools,
      (tools) => change({ tools })),
  );

  const chips = el("div", "row-actions trends-chips");
  chips.setAttribute("role", "group");
  chips.setAttribute("aria-label", "Which chart");
  CHARTS.forEach(([id, chip]) =>
    chips.append(press(chip, id === state.chart, () => change({ chart: id }))));

  const under = [];
  if (!shown.answers) {
    under.push("No answers match these choices.");
  } else {
    under.push(`${shown.answers} ${shown.answers === 1 ? "answer" : "answers"} in these ${rangeWords}.`);
    if (typeof shown.first_word_ms === "number") {
      under.push(`Usually ${seconds(shown.first_word_ms)} before Atlas started writing.`);
    }
    if (typeof shown.slow_first_word_ms === "number") {
      under.push(`The slowest 1 in 20 took over ${seconds(shown.slow_first_word_ms)}.`);
    }
    if (state.tools === "with") under.push("Speeds use answers that needed no tools, so this shows counts only.");
  }
  under.push(startsOn(data));

  const byModel = (data.models || []).map((m) => [m.model, whole(m.answers), seconds(m.first_word_ms),
    seconds(m.total_ms), whole(m.words_per_s), percent(m.on_gpu_percent)]);
  const byTool = (data.tools || []).map((t) => [t.label || t.tool, whole(t.answers), seconds(t.total_ms)]);
  const tools = data.tools_hidden
    ? el("p", "note", data.tools_hidden)
    : byTool.length
      ? table(["Tool", "Answers that used it", "Those answers took"], byTool)
      : el("p", "empty", "No tools were used in these answers.");

  return [
    press("Back to the simple page", null, () => change({ detail: false, days: 7, model: "", tools: "" })),
    range,
    filters,
    chips,
    box(`${title}, ${each}, last ${rangeWords}`, bars(data, figure, write),
      el("p", "note", under.join(" "))),
    box(`By model, last ${rangeWords}`,
      byModel.length
        ? table(["Model", "Answers", "Starts writing", "Whole answer", "Words a second", "On graphics card"], byModel)
        : el("p", "empty", "No answers match these choices.")),
    box(`By tool, last ${rangeWords}`, tools,
      el("p", "note", "Times for tools include any wait for your Approve.")),
    el("p", "note", data.counted || ""),
  ];
}

/**
 * Draws the pages into `body`. `open()` starts on the simple page; every
 * change of range or filter reads again, and only the newest read is drawn.
 */
export function createTrends(body, invoke) {
  let state;
  let data = null;
  let asked = 0;

  const fresh = () => ({ detail: false, days: 7, model: "", tools: "", chart: "answers" });
  state = fresh();

  function draw() {
    const page = state.detail ? detailPage(data, state, change) : simplePage(data, () => change({ detail: true }));
    body.replaceChildren(...page);
    // A long range scrolls sideways; start at today.
    body.querySelectorAll(".trends-bars").forEach((b) => { b.scrollLeft = b.scrollWidth; });
  }

  async function read() {
    const mine = ++asked;
    try {
      const got = await invoke("brain_speed_trends",
        { days: state.days, model: state.model || null, tools: state.tools || null });
      if (mine !== asked) return;
      if (!got || got.available === false) {
        body.replaceChildren(el("p", "empty", got?.why || "Those numbers are not available."));
        return;
      }
      data = got;
      draw();
    } catch (error) {
      if (mine !== asked) return;
      body.replaceChildren(el("p", "empty", String(error)), press("Try again", null, read));
    }
  }

  function change(next) {
    const again = ["days", "model", "tools"].some((k) => k in next && next[k] !== state[k]);
    state = { ...state, ...next };
    if (again) read();
    else draw();
  }

  return {
    open() {
      state = fresh();
      data = null;
      body.replaceChildren(el("p", "note", "Reading the numbers…"));
      return read();
    },
  };
}
