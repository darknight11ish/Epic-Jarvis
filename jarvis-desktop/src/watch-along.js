/**
 * Watch a video together (2026-12-23; backend jarvis_watch_along.py, JARVIS-API
 * section 265; src-tauri/src/brain/watch_along.rs). Two pieces, one reading:
 *
 *  - the BLOCK on the Brain's Work tab: the link box, where the video is, the
 *    learning buttons and the switches;
 *  - the STRIP on the Atlas bar: while a video is on it says so, with Stop.
 *
 * THIS WINDOW KEEPS NOTHING: the link goes out once and the box is emptied. The PC
 * never sends a caption, so none can be here - except the study notes the owner
 * asked for, which are shown and let go. Every sentence about what happened is the
 * PC's own. The `watch_along` event carries no words; it only says to read again.
 *
 * Every string from the PC goes in with textContent.
 *
 * @module watch-along
 */

export const WA_EVENT = "watch_along";
export const WA_PLACEHOLDER = "Paste a YouTube video link";
export const WA_START = "Watch together";
export const WA_STOP = "Stop watching";
export const WA_MARK = "Save this moment";
export const WA_MISSING = "Your PC's Atlas cannot watch videos with you yet - run apply-patches.ps1 on the PC.";
export const WA_HERE = "The video is at (like 3:20)";
/** What the owner can learn from, and which part of the video each one is. */
export const WA_SPANS = Object.freeze([
  { id: "far", label: "The video so far" },
  { id: "last", label: "The last 5 minutes" },
  { id: "marks", label: "My saved moments" },
  { id: "all", label: "The whole video" },
]);
export const WA_LEARN = Object.freeze([
  { id: "quiz", label: "Quiz me" },
  { id: "notes", label: "Make study notes" },
  { id: "lesson", label: "Teach me" },
]);
/** While a video is on, the place in it is read again this often. */
export const WA_POLL_MS = 5000;

/** What the PC answered, or null when this page cannot read it. */
export function readStatus(answer) {
  if (!answer || typeof answer !== "object") return null;
  if (answer.available === false) return { available: false, state: "idle", on: false, options: [] };
  if (typeof answer.state !== "string" || typeof answer.message !== "string") return null;
  const s = answer.settings && typeof answer.settings === "object" ? answer.settings : {};
  const text = (v) => (typeof v === "string" ? v : "");
  return {
    available: true,
    state: answer.state,
    on: answer.on === true,
    message: answer.message,
    where: text(answer.where),
    find: answer.find === true,
    at: text(answer.at),
    playing: answer.playing === true,
    marks: Array.isArray(answer.marks) ? answer.marks.filter((m) => typeof m === "string") : [],
    notesReady: answer.notes_ready === true,
    warning: text(answer.warning),
    title: text(answer.title),
    intro: text(answer.intro),
    terms: text(answer.terms),
    outside: text(answer.outside),
    load: text(answer.load),
    waiting: answer.looks_waiting === true,
    enabled: s.enabled !== false,
    settings: s,
    options: (Array.isArray(answer.options) ? answer.options : [])
      .filter((o) => o && typeof o.key === "string" && typeof o.title === "string"),
  };
}

/** The strip's one line: what is happening, and where the video is. */
export function stripLine(status) {
  if (!status || !status.available || status.state === "idle") return "";
  return status.at ? `${status.message} ${status.at}` : status.message;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

function button(label, className = "btn small") {
  const b = el("button", className, label);
  b.type = "button";
  return b;
}

/**
 * The reading both pieces share: the status, kept fresh by the PC's event and, while
 * a video is on and somebody is looking, by a slow poll.
 */
function reader({ invoke, listen, paint, looking }) {
  const S = { status: null, timer: null, reading: false, again: false };
  async function read() {
    if (S.reading) { S.again = true; return; }
    S.reading = true;
    try {
      const got = readStatus(await invoke("watch_along_get", {}));
      if (got) S.status = got;
    } catch {
      /* the last thing the PC said stands; the link pill says the link is down */
    }
    S.reading = false;
    paint(S.status);
    if (S.again) { S.again = false; read(); return; }
    clearTimeout(S.timer);
    S.timer = S.status && S.status.state !== "idle" && looking() ? setTimeout(read, WA_POLL_MS) : null;
  }
  if (listen) {
    listen("jarvis-event", (event) => {
      const f = event && event.payload;
      if (!f || f.kind !== WA_EVENT || (f.data && f.data.state === "moment")) return;
      read();
    });
  }
  return { S, read, take(answer) { const got = readStatus(answer); if (got) { S.status = got; paint(got); } } };
}

/** The strip on the Atlas bar. `root` is the hidden section in index.html. */
export function createWatchStrip({ root, invoke, listen, announce }) {
  if (!root) return null;
  const line = el("strong", null, "");
  const sign = el("div", "watch-sign");
  const dot = el("span", "watch-dot");
  dot.setAttribute("aria-hidden", "true");
  sign.append(dot, line);
  const mark = button(WA_MARK, "text-button");
  const stop = button(WA_STOP, "text-button");
  const actions = el("div", "watch-actions");
  actions.append(mark, stop);
  const said = el("p", "watch-note");
  said.setAttribute("role", "status");
  said.hidden = true;
  root.append(sign, said, actions);
  let was = "";
  const R = reader({ invoke, listen, looking: () => !document.hidden, paint(status) {
    const words = stripLine(status);
    root.hidden = !words;
    line.textContent = words;
    root.dataset.tone = status && status.playing ? "on" : "paused";
    mark.hidden = !(status && status.on);
    const now = status ? status.message : "";
    if (words && now !== was && announce) announce(now);
    was = words ? now : "";
    if (!words) said.hidden = true;
  } });
  const act = (body) => async () => {
    try {
      const out = await invoke("watch_along_do", { body });
      said.textContent = (out && out.said) || "";
      said.hidden = !said.textContent;
      if (out && out.status) R.take(out.status);
    } catch (error) {
      said.textContent = String((error && error.message) || error);
      said.hidden = false;
    }
  };
  mark.addEventListener("click", act({ do: "mark" }));
  stop.addEventListener("click", act({ do: "stop" }));
  document.addEventListener("visibilitychange", () => { if (!document.hidden) R.read(); });
  R.read();
  return R;
}

/**
 * The block on the Brain's Work tab.
 *
 * @param {object} deps root, invoke, listen, canAct, staleLine, view, covered,
 *   adopt(quiz), errorText, announce - as youtube.js's block takes them.
 */
export function createWatchBlock(deps) {
  const { root } = deps;
  const S = { busy: false, said: "", preview: "" };
  const missing = el("p", "note", WA_MISSING);
  const title = el("h3", "subhead");
  const intro = el("p", "note");
  const status = el("p", "yt-status");
  status.setAttribute("role", "status");
  const warning = el("p", "note");
  const form = el("form", "yt-form");
  form.autocomplete = "off";
  const input = el("input", "field yt-input");
  Object.assign(input, { type: "text", id: "watch-link", maxLength: 301, spellcheck: false, autocomplete: "off",
    placeholder: WA_PLACEHOLDER });
  input.setAttribute("aria-label", WA_PLACEHOLDER);
  const terms = el("p", "note");
  const outside = el("p", "note");
  const start = el("button", "btn small", WA_START);
  start.type = "submit";
  const startRow = el("div", "goal-actions");
  startRow.append(start);
  form.append(input, terms, outside, startRow);

  const live = el("div", "wa-live");
  const here = el("form", "goal-actions wa-here");
  const at = el("input", "field wa-at");
  Object.assign(at, { type: "text", maxLength: 12, placeholder: "3:20", autocomplete: "off", id: "watch-at" });
  const atLabel = el("label", "quiz-lab", WA_HERE);
  atLabel.htmlFor = at.id;
  const atSet = el("button", "btn small", "Follow from here");
  atSet.type = "submit";
  const auto = button("Find it on this PC");
  here.append(atLabel, at, atSet, auto);
  const mark = button(WA_MARK);
  const stop = button(WA_STOP);
  const marks = el("p", "note");
  const row = el("div", "goal-actions");
  row.append(mark, stop);
  const span = el("select", "field");
  span.id = "watch-span";
  for (const o of WA_SPANS) span.append(new Option(o.label, o.id));
  const spanLabel = el("label", "quiz-lab", "Learn from");
  spanLabel.htmlFor = span.id;
  const learnRow = el("div", "goal-actions");
  const learn = WA_LEARN.map((o) => {
    const b = button(o.label);
    b.addEventListener("click", () => doLearn(o.id));
    learnRow.append(b);
    return b;
  });
  const save = button("Save the study notes");
  learnRow.append(save);
  const preview = el("pre", "wa-notes");
  live.append(warning, row, marks, here, spanLabel, span, learnRow, preview);
  const said = el("p", "note yt-said");
  said.setAttribute("role", "status");
  const options = el("div", "wa-options");
  root.append(missing, title, intro, status, form, live, said, options);
  root.hidden = true;

  const R = reader({ invoke: deps.invoke, listen: deps.listen, looking: () => deps.view() === "work" && !document.hidden,
    paint });

  function paintOptions(s) {
    // Built once per answer, not per poll, so a switch being pressed is not swapped out.
    const key = JSON.stringify([s.options, s.settings, s.waiting, s.load, S.busy]);
    if (options.dataset.key === key) return;
    options.dataset.key = key;
    options.replaceChildren(...s.options.map((o) => {
      const label = el("label", "wa-option");
      const box = el("input");
      box.type = "checkbox";
      box.checked = s.settings[o.key] === true;
      const waits = o.key === "looks" && s.waiting && !box.checked;
      box.disabled = S.busy || waits;
      box.addEventListener("change", () => {
        const want = box.checked;
        box.checked = !want;              // drawn from what the PC says, never from the click
        send({ do: "settings", key: o.key, value: want });
      });
      const words = el("span");
      words.append(el("strong", null, o.title), el("span", "note", ` ${o.detail || ""}`));
      if (waits) words.append(el("span", "note", " Waiting for your yes on the approval card."));
      if (o.key === "looks" && box.checked && s.load) words.append(el("span", "note", ` ${s.load}`));
      label.append(box, words);
      return label;
    }));
  }

  function paint(s = R.S.status) {
    if (!s || deps.covered()) {
      root.hidden = true;
      return;
    }
    root.hidden = false;
    missing.hidden = s.available;
    for (const n of [title, intro, status, form, live, said, options]) n.hidden = !s.available;
    if (!s.available) return;
    title.textContent = s.title;
    intro.textContent = s.intro;
    terms.textContent = s.terms;
    outside.textContent = s.outside;
    const idle = s.state === "idle";
    status.textContent = s.at ? `${s.message} ${s.at}` : s.message;
    form.hidden = !idle || !s.enabled;
    live.hidden = idle;
    warning.textContent = s.warning;
    warning.hidden = !s.warning;
    for (const n of [mark, marks, here, spanLabel, span, learnRow]) n.hidden = !s.on;
    marks.textContent = s.marks.length ? `Saved moments: ${s.marks.join(", ")}` : "";
    marks.hidden = !s.on || !s.marks.length;
    auto.hidden = s.where === "pc" && !s.find;
    save.hidden = !s.notesReady;
    if (!s.notesReady) S.preview = "";
    preview.textContent = S.preview;
    preview.hidden = !S.preview;
    said.textContent = S.said;
    said.hidden = !S.said;
    for (const b of [start, atSet, auto, mark, save, ...learn]) b.disabled = S.busy || !deps.canAct();
    stop.disabled = false;                 // stopping is never held
    paintOptions(s);
  }

  async function send(body, meanwhile = "") {
    S.busy = true;
    S.said = meanwhile;
    paint();
    let out = null;
    try {
      out = await deps.invoke("watch_along_do", { body });
      S.said = (out && out.said) || "";
      if (out && out.status) R.take(out.status);
    } catch (error) {
      S.said = deps.errorText(error);
    }
    S.busy = false;
    paint();
    if (deps.announce && S.said) deps.announce(S.said, "polite");
    R.read();
    return out;
  }

  async function doLearn(what) {
    const body = { do: "learn", what, span: span.value };
    if (span.value === "last") body.minutes = 5;
    const out = await send(body, "Working on it...");
    if (!out || out.ok !== true) return;
    if (what === "notes") { S.preview = String(out.preview || ""); paint(); }
    if (what === "quiz" && out.quiz) deps.adopt(out.quiz);
    if (what === "lesson") {
      S.said = `${out.said} Carry on in chat${out.door === false ? ", after turning on \"Quiz me\" in Settings, Tools" : ""}.`;
      paint();
    }
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const url = input.value.trim();
    if (!url || S.busy) return;
    if (!deps.canAct()) { S.said = deps.staleLine; paint(); return; }
    const out = await send({ do: "start", url, where: "pc" });
    if (out && out.ok === true) input.value = "";      // sent once, kept nowhere
  });
  here.addEventListener("submit", (event) => {
    event.preventDefault();
    if (at.value.trim()) send({ do: "at", at: at.value.trim() });
  });
  auto.addEventListener("click", () => send({ do: "at", where: "pc" }));
  mark.addEventListener("click", () => send({ do: "mark" }));
  stop.addEventListener("click", () => send({ do: "stop" }));
  save.addEventListener("click", () => send({ do: "save_notes" }));

  return { enter() { R.read(); }, sync() { paint(); }, linkChanged() { paint(); } };
}
