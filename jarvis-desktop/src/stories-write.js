/**
 * The Story desk's Listen and Write tabs. It fills #st-listen and #st-write.
 *
 * Listen: the person's recordings, a player, the transcript in step with the sound, marks,
 * "Keep out", and a "Listen with me" column that is off until it is pressed.
 * Write: their pages in a calm, large writing page, saved as they type; talk words in; hear a
 * page read back; and an Editor column that points at places. It never writes the story: no
 * button here puts words from the model into a page. A spelling fix and a quotation from the
 * recording go in only when the person presses them.
 */

import { openShareCopy, SHARE_BUTTON } from "./share-copy.js";

const S = window.Stories;
const A = window.StoriesAudio;

const make = (tag, attrs, ...children) => S.el(tag, attrs, ...children);
/** Like replaceChildren, but leaves out the parts that are not there. */
const fill = (node, ...kids) => node.replaceChildren(...kids.flat().filter((k) => k !== null && k !== undefined));
const fmt = (seconds) => {
  const total = Math.max(0, Math.floor(seconds || 0));
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = String(total % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
};
const lengthWords = (seconds) => {
  if (!seconds) return "length not known";
  return seconds < 60 ? `${Math.round(seconds)} sec` : `${Math.round(seconds / 60)} min`;
};
const reducedMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const stored = (key, fallback) => {
  try {
    const got = localStorage.getItem(key);
    return got === null ? fallback : got;
  } catch {
    return fallback;
  }
};
const keep = (key, value) => {
  try {
    localStorage.setItem(key, value);
  } catch {
    /* private mode: the choice lasts until the window closes */
  }
};
const family = () => !!S.state.family;
const person = () => S.state.person;
const personId = () => S.state.personId;
const desk = () => S.state.desk || {};

function button(label, onclick, cls = "st-btn", attrs = {}) {
  return make("button", { type: "button", class: cls, onclick, ...attrs }, label);
}

function select(options, value, onchange, label) {
  const node = make("select", { "aria-label": label, onchange: () => onchange(node.value) },
    ...options.map((o) => make("option", { value: o.id }, o.name)));
  node.value = value;
  if (node.selectedIndex < 0 && options.length) node.selectedIndex = 0;
  return node;
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch {
    const box = make("textarea", { class: "sw-offscreen" });
    box.value = text;
    document.body.append(box);
    box.select();
    document.execCommand("copy");
    box.remove();
  }
  S.toast("Copied.");
}

/* ======================================================================
   One player for both tabs
   ====================================================================== */

const P = A.player();
const L = {
  rec: "", data: null, keepFrom: null, listening: false, heardFor: 0, asking: false, log: [], names: {},
};
let offs = [];

/** Play, back and forward 10 seconds, a slider and the speed. Both tabs show one. */
function playerBar(compact) {
  const play = button("Play", () => P.toggle(), "st-btn st-primary sw-play");
  const back = button("-10 s", () => P.skip(-10), "st-btn", { "aria-label": "Back 10 seconds" });
  const forth = button("+10 s", () => P.skip(10), "st-btn", { "aria-label": "Forward 10 seconds" });
  const now = make("span", { class: "sw-time" }, "0:00");
  const end = make("span", { class: "sw-time" }, "0:00");
  const range = make("input", { type: "range", min: "0", max: "1", step: "1", value: "0", class: "sw-seek",
    "aria-label": "Place in the recording" });
  let held = false;
  range.addEventListener("input", () => {
    held = true;
    now.textContent = fmt(Number(range.value));
  });
  range.addEventListener("change", () => {
    held = false;
    P.seek(Number(range.value));
  });
  const speed = select([0.75, 0.9, 1, 1.15, 1.25, 1.5].map((v) => ({ id: String(v), name: `${v}x` })),
    stored("stories.speed", "1"), (v) => {
      keep("stories.speed", v);
      P.setSpeed(Number(v));
    }, "Speed");
  const said = make("p", { class: "sw-said", role: "status" });
  const node = make("div", { class: compact ? "sw-player sw-compact" : "sw-player" },
    make("div", { class: "sw-seekline" }, now, range, end),
    make("div", { class: "sw-controls" }, back, play, forth, make("span", { class: "sw-grow" }), speed), said);
  offs.push(P.on((st) => {
    play.textContent = st.playing ? "Pause" : "Play";
    play.disabled = !st.rec;
    range.max = String(Math.max(1, Math.round(st.duration || st.time + 15)));
    if (!held) {
      range.value = String(Math.round(st.time));
      now.textContent = fmt(st.time);
    }
    range.setAttribute("aria-valuetext", fmt(st.time));
    end.textContent = st.duration ? fmt(st.duration) : "";
    said.textContent = st.said || (st.loading ? "Getting the sound..." : "");
  }));
  P.setSpeed(Number(stored("stories.speed", "1")));
  return node;
}

const currentLine = (time) => {
  const lines = (L.data && L.data.lines) || [];
  let found = null;
  for (const line of lines) {
    if (line.at <= time + 0.2) found = line;
    else break;
  }
  return found;
};

/** The transcript, line by line, keeping in step with the sound. */
function transcriptView(compact) {
  const list = make("ol", { class: "sw-lines" });
  const scroll = make("div", { class: "sw-scroll", tabindex: "0", "aria-label": "Transcript" }, list);
  const back = button("Go to the line playing", () => {
    away = false;
    back.hidden = true;
    follow(true);
  }, "st-btn sw-follow", { hidden: true });
  const node = make("div", { class: "sw-transcript" }, scroll, back);
  let away = false;
  let lit = null;
  const wandered = () => {
    away = true;
    back.hidden = false;
  };
  scroll.addEventListener("wheel", wandered, { passive: true });
  scroll.addEventListener("touchstart", wandered, { passive: true });
  scroll.addEventListener("pointerdown", (e) => {
    if (e.target === scroll) wandered();                    // the scroll bar itself
  });
  scroll.addEventListener("keydown", (e) => {
    if (["ArrowUp", "ArrowDown", "PageUp", "PageDown", "Home", "End"].includes(e.key)) wandered();
  });

  function follow(force) {
    if (!lit || (away && !force)) return;
    const top = lit.offsetTop - scroll.clientHeight / 3;
    scroll.scrollTo({ top: Math.max(0, top), behavior: reducedMotion() ? "auto" : "smooth" });
  }

  function paint(time) {
    const line = currentLine(time);
    const next = line ? list.querySelector(`[data-i="${line.i}"]`) : null;
    if (next === lit) return;
    if (lit) lit.classList.remove("on");
    lit = next;
    if (lit) lit.classList.add("on");
    follow(false);
  }

  function goTo(line) {
    away = false;
    back.hidden = true;
    P.seek(line.at);
  }

  function editRow(row, line) {
    const box = make("textarea", { rows: "2", class: "sw-fix", "aria-label": "What was said" });
    box.value = line.words;
    const done = () => render();
    const save = button("Save", async () => {
      const reply = await S.do({ do: "fix_line", person: personId(), rec: L.rec, line: line.i,
        was: line.words, words: box.value });
      S.toast(reply.said, !reply.ok);
      if (reply.ok) await reloadRecording();
    }, "st-btn st-primary");
    fill(row, box, make("div", { class: "sw-row" }, save, button("Cancel", done), S.talkButton(box)));
    box.focus();
  }

  function render() {
    lit = null;
    const data = L.data;
    if (!data) {
      fill(list);
      return;
    }
    if (!data.lines.length) {
      fill(list, make("li", { class: "sw-empty" }, data.transcript === "waiting"
        || data.transcript === "working" ? "The transcript is being made. You can listen meanwhile."
        : "There is no transcript yet. Make one to see the words here."));
      return;
    }
    fill(list, ...data.lines.map((line, n) => {
      const until = data.lines[n + 1] ? data.lines[n + 1].at : 1e9;
      const row = make("li", { class: "sw-line", dataset: { i: String(line.i) } });
      const words = make("button", { type: "button", class: "sw-words", onclick: () => goTo(line) },
        make("span", { class: "sw-time" }, fmt(line.at)),
        make("span", { class: "sw-who" }, line.speaker), make("span", { class: "sw-text" }, line.words));
      if (marksShown().some((m) => m.out && m.rec === L.rec && line.at <= m.until && until > m.at)) {
        row.classList.add("out");
        row.append(make("span", { class: "sw-kept" }, "Kept out"));
      }
      const tools = make("div", { class: "sw-tools" },
        button("Fix", () => editRow(row, line), "st-btn st-quiet", { "aria-label": `Fix the line at ${fmt(line.at)}` }),
        W.page ? button("Quote into my page", () => quoteInto(line), "st-btn st-quiet") : null);
      row.append(words, tools);
      return row;
    }));
    paint(P.state.time);
  }

  offs.push(P.on((st) => paint(st.time)));
  return { node, render };
}

let views = [];                                             // every transcript on screen
const redrawLines = () => views.forEach((view) => view.render());

async function loadRecording(rec, play) {
  const pid = personId();
  const reply = await S.get({ what: "recording", person: pid, rec });
  if (pid !== personId()) return;
  if (!reply.ok) {
    S.toast(reply.said, true);
    return;
  }
  L.rec = rec;
  L.data = reply;
  L.keepFrom = null;
  L.log = [];
  L.heardFor = 0;
  P.load(pid, rec, reply.seconds);
  renderListenMid();
  renderListenSide();
  renderRecList();
  renderSplit();
  if (play) P.play();
}

async function reloadRecording() {
  const rec = L.rec;
  const pid = personId();
  if (!rec) return;
  const reply = await S.get({ what: "recording", person: pid, rec });
  if (!reply.ok || rec !== L.rec || pid !== personId()) return;
  const before = L.data;
  L.data = reply;
  if (before && !before.seconds && reply.seconds) P.load(pid, rec, reply.seconds);
  renderListenMid();
  renderMarks();
  renderSplit();
}

function quoteInto(line) {
  if (!W.page || !W.text) return;
  if (!$write.isVisible()) S.showTab("write");
  A.insertAtCaret(W.text, `"${line.words}" - ${line.speaker}`);
}

/* ======================================================================
   Listen
   ====================================================================== */

const listenPanel = document.getElementById("st-listen");
const listenRoot = make("div", { class: "sw-listen" });
const $listen = {};
listenPanel.append(listenRoot);

function buildListen() {
  $listen.record = make("section", { class: "sw-card sw-record" });
  $listen.list = make("section", { class: "sw-card sw-list" });
  $listen.mid = make("div", { class: "sw-mid" });
  $listen.side = make("aside", { class: "sw-side", "aria-label": "Listen with me and marks" });
  fill(listenRoot, make("div", { class: "sw-left" }, $listen.record, $listen.list), $listen.mid,
    $listen.side);
  renderRecordCard();
  renderRecList();
  renderListenMid();
  renderListenSide();
}

/* -- recording and adding ------------------------------------------------ */

let recording = null;                                       // lives on while you move between tabs
let recordingState = { status: "idle" };
const bar = make("div", { class: "sw-recbar", hidden: true, role: "status" });
document.body.append(bar);

function onRecorder(st) {
  const was = recordingState.status;
  recordingState = st;
  renderRecBar();
  if (was !== st.status || st.status === "recording") renderRecordCard();
  if (was !== st.status && st.status === "done") {
    S.toast(st.said || "The recording is saved on this PC.");
    const rec = st.rec;
    recording = null;
    recordingState = { status: "idle" };
    renderRecBar();
    renderRecordCard();
    S.reload().then(() => rec && loadRecording(rec));
  }
}

async function startRecording() {
  if (recording && recordingState.status !== "idle" && recordingState.status !== "error") return;
  P.pause();
  const title = $listen.title ? $listen.title.value : "";
  recording = A.recorder({ person: personId(), title, onUpdate: onRecorder });
  recording.personName = (person() && person().name) || "";
  await recording.start();
}

function recordControls() {
  const st = recordingState;
  const on = st.status === "recording";
  const meter = make("div", { class: "sw-meter", role: "meter", "aria-label": "Microphone level",
    "aria-valuemin": "0", "aria-valuemax": "100", "aria-valuenow": String(Math.round((st.level || 0) * 100)) },
  make("span", { class: "sw-meter-fill" }));
  meter.firstChild.style.width = `${Math.round((st.level || 0) * 100)}%`;
  const clock = make("strong", { class: "sw-clock" }, fmt(st.seconds));
  const row = make("div", { class: "sw-row" },
    on ? button("Pause", () => recording.pause()) : null,
    st.status === "paused" ? button("Carry on", () => recording.resume()) : null,
    on || st.status === "paused" ? button("Stop and keep", () => recording.stop(), "st-btn st-primary") : null,
    st.status === "finishing" ? make("span", {}, "Saving...") : null,
    on || st.status === "paused" ? S.confirmButton("Throw away", "Really throw it away?", async () => {
      await recording.cancel();
      recording = null;
      recordingState = { status: "idle" };
      renderRecBar();
      renderRecordCard();
    }) : null);
  return [make("div", { class: "sw-row" }, clock, make("span", { class: "sw-grow" }, meter)), row];
}

function renderRecBar() {
  const st = recordingState;
  const show = ["recording", "paused", "finishing"].includes(st.status);
  bar.hidden = !show;
  if (!show) return;
  const who = recording && recording.personName;
  fill(bar, make("span", { class: st.status === "recording" ? "sw-dot live" : "sw-dot" }),
    make("strong", {}, `${st.status === "paused" ? "Paused" : "Recording"}${who ? ` ${who}` : ""} ${fmt(st.seconds)}`),
    make("span", {}, "Keep this window open."),
    st.status === "finishing" ? make("span", {}, "Saving...")
      : button("Stop and keep", () => recording.stop(), "st-btn st-primary"));
}

function renderRecordCard() {
  const node = $listen.record;
  if (!node) return;
  const p = person();
  if (!p) {
    fill(node, make("p", {}, "Loading..."));
    return;
  }
  const st = recordingState;
  const other = recording && recording.person !== personId();
  const busy = ["starting", "recording", "paused", "finishing"].includes(st.status);
  const parts = [make("h3", {}, "Record")];
  if (busy && other) {
    parts.push(make("p", { class: "sw-said" }, `A recording of ${recording.personName} is still going.`));
  } else if (busy && st.status !== "starting") {
    parts.push(...recordControls());
  } else {
    const title = make("input", { type: "text", placeholder: "About what? (optional)",
      "aria-label": "Title for the new recording" });
    title.value = ($listen.title && $listen.title.value) || "";
    $listen.title = title;
    parts.push(make("div", { class: "sw-row" }, title, S.talkButton(title)),
      button(st.status === "starting" ? "Starting..." : "Start recording", startRecording,
        "st-btn st-primary sw-big", { disabled: st.status === "starting" }));
    if (p.consent !== "yes") {
      parts.push(make("p", { class: "sw-hint" },
        `${p.name} has not said yes to being recorded yet. Ask them, then set it on their profile.`));
    }
  }
  if (st.said) parts.push(make("p", { class: "sw-said", role: "alert" }, st.said));
  if (st.status === "error" && recording && recording.hasSound) {
    parts.push(make("div", { class: "sw-row" }, button("Send it again", () => recording.retry(), "st-btn st-primary"),
      button("Save a copy", () => {
        const link = make("a", { href: recording.copyUrl(), download: "recording.webm" });
        document.body.append(link);
        link.click();
        link.remove();
      })));
  }
  parts.push(addFileBox());
  fill(node, ...parts);
}

function addFileBox() {
  const progress = make("progress", { max: "100", value: "0", hidden: true, "aria-label": "Adding the recording" });
  const pick = make("input", { type: "file", accept: "audio/*,video/*", class: "sw-offscreen", tabindex: "-1",
    "aria-hidden": "true" });
  const zone = make("div", { class: "sw-drop" });
  const add = async (files) => {
    for (const file of files) {
      progress.hidden = false;
      progress.value = 0;
      const reply = await A.uploadFile(file, { person: personId(), title: file.name.replace(/\.[^.]+$/, ""),
        onProgress: (part) => { progress.value = Math.round(part * 100); } });
      progress.hidden = true;
      S.toast(reply.said, !reply.ok);
      if (reply.ok) await S.reload();
    }
  };
  pick.addEventListener("change", () => add([...pick.files]));
  zone.addEventListener("dragover", (e) => {
    e.preventDefault();
    zone.classList.add("over");
  });
  zone.addEventListener("dragleave", () => zone.classList.remove("over"));
  zone.addEventListener("drop", (e) => {
    e.preventDefault();
    zone.classList.remove("over");
    add([...e.dataTransfer.files]);
  });
  zone.append(button("Add a recording", () => pick.click()), make("span", {}, "or drop a file here"), pick, progress);
  return zone;
}

/* -- the list of recordings ---------------------------------------------- */

const STATES = { ready: "Transcript ready", waiting: "Transcript waiting", working: "Making transcript",
  failed: "Transcript did not work", none: "No transcript" };

function renderRecList() {
  const node = $listen.list;
  const p = person();
  if (!node || !p) return;
  const items = (p.recordings || []).map((r) => make("li", {},
    make("button", { type: "button", class: r.id === L.rec ? "sw-item on" : "sw-item",
      "aria-current": r.id === L.rec ? "true" : null, onclick: () => loadRecording(r.id) },
    make("strong", {}, r.title),
    make("span", { class: "sw-meta" }, `${r.added} - ${lengthWords(r.seconds)}`),
    make("span", { class: `sw-meta sw-state-${r.transcript}` }, STATES[r.transcript] || ""))));
  const aside = p.aside || [];
  fill(node, make("h3", {}, "Recordings"),
    items.length ? make("ul", { class: "sw-items" }, ...items)
      : make("p", { class: "sw-hint" }, "Nothing recorded yet. Start with one easy question."),
    aside.length ? make("details", {}, make("summary", {}, `Put aside (${aside.length})`),
      make("ul", { class: "sw-items" }, ...aside.map((r) => make("li", { class: "sw-row" }, make("span", {}, r.title),
        button("Put back", async () => {
          const reply = await S.do({ do: "recording_aside", person: personId(), rec: r.id, back: true });
          S.toast(reply.said, !reply.ok);
          await S.reload();
        }))))) : null);
}

/* -- the big middle: player and transcript ------------------------------- */

function cardNote() {
  const card = person() && person().card;
  if (!card || !card.said) return null;
  return make("p", { class: card.waiting ? "sw-card-wait" : "sw-hint", role: "status" }, card.said);
}

async function makeThing(what, words) {
  const reply = await S.do({ do: "make", what, person: personId(), rec: L.rec, words });
  S.toast(reply.said, !reply.ok);
  if (reply.ok) await S.reload();
}

/** While a card waits, or a transcript is being made, look again every few seconds. */
let watching = 0;
function watch() {
  const p = person();
  const busy = p && ((p.card && p.card.waiting)
    || (p.recordings || []).some((r) => r.transcript === "waiting" || r.transcript === "working"));
  if (busy && !watching) {
    watching = window.setTimeout(async () => {
      watching = 0;
      await S.reload();
    }, 3000);
  }
  if (!busy && watching) {
    clearTimeout(watching);
    watching = 0;
  }
}

function namesForm() {
  const speakers = (L.data && L.data.speakers) || [];
  const boxes = speakers.map((name) => {
    const box = make("input", { type: "text", "aria-label": `Real name for ${name}`, placeholder: "Their name" });
    box.value = L.names[name] || "";
    box.addEventListener("input", () => { L.names[name] = box.value; });
    return make("label", { class: "sw-row" }, make("span", {}, `${name} is`), box);
  });
  return make("details", { class: "sw-names" }, make("summary", {}, "Name the speakers"), ...boxes,
    button("Ask to rename them", () => {
      const words = speakers.filter((n) => (L.names[n] || "").trim() && L.names[n].trim() !== n)
        .map((n) => `${n} = ${L.names[n].trim()}`).join("; ");
      if (!words) S.toast("Type a name for at least one speaker.", true);
      else makeThing("names", words);
    }));
}

function renderListenMid() {
  const node = $listen.mid;
  if (!node) return;
  const data = L.data;
  views = views.filter((v) => v.node.isConnected && !node.contains(v.node));
  if (!data) {
    fill(node, make("div", { class: "sw-welcome" },
      make("h2", {}, "Listen back"),
      make("p", {}, "Pick a recording from the list. The words follow along as it plays, and you can mark "
        + "the moments that stay with you.")));
    return;
  }
  const title = make("h2", {}, data.title);
  const rename = button("Rename", () => {
    const box = make("input", { type: "text", "aria-label": "New title" });
    box.value = data.title;
    const save = button("Save", async () => {
      const reply = await S.do({ do: "recording_set", person: personId(), rec: L.rec, title: box.value });
      S.toast(reply.said, !reply.ok);
      await reloadRecording();
      await S.reload();
    }, "st-btn st-primary");
    fill(head, box, S.talkButton(box), save, button("Cancel", renderListenMid));
    box.focus();
  }, "st-btn st-quiet");
  const aside = S.confirmButton("Put aside", "Put it aside? It is not deleted", async () => {
    const reply = await S.do({ do: "recording_aside", person: personId(), rec: L.rec });
    S.toast(reply.said, !reply.ok);
    if (!reply.ok) return;
    closeRecording();
    await S.reload();
  });
  const head = make("div", { class: "sw-head" }, title, rename, aside);
  const busy = data.transcript === "waiting" || data.transcript === "working";
  const makeRow = make("div", { class: "sw-row" },
    data.transcript === "ready" ? button("Make a clean copy", () => makeThing("clean"))
      : button(busy ? "Making the transcript..." : "Make a transcript", () => makeThing("transcribe"),
        "st-btn st-primary", { disabled: busy }),
    data.transcript === "ready" && data.speakers.length ? namesForm() : null);
  const markButton = button("Mark this moment", addMark, "st-btn st-primary");
  const keeping = L.keepFrom !== null;
  const keepButton = button(keeping ? `Keep out: end here (from ${fmt(L.keepFrom)})` : "Keep out: start here",
    keepOut, keeping ? "st-btn sw-armed" : "st-btn");
  const transcript = transcriptView(false);
  views.push(transcript);
  fill(node, head, ...(data.transcript_said ? [make("p", { class: "sw-said" }, data.transcript_said)] : []),
    makeRow, ...[cardNote()].filter(Boolean), playerBar(false),
    make("div", { class: "sw-row sw-actions" }, markButton, keepButton,
      L.keepFrom === null ? null : button("Cancel", () => {
        L.keepFrom = null;
        renderListenMid();
      }, "st-btn st-quiet"),
      make("span", { class: "sw-hint" }, "Space plays and pauses.")),
    transcript.node);
  transcript.render();
}

function closeRecording() {
  P.stop();
  L.rec = "";
  L.data = null;
  L.log = [];
  L.listening = false;
  renderListenMid();
  renderListenSide();
  renderRecList();
  renderSplit();
}

async function addMark() {
  const at = P.state.time;
  const line = currentLine(at);
  const reply = await S.do({ do: "mark", person: personId(), rec: L.rec, at, words: line ? line.words : "" });
  S.toast(reply.said, !reply.ok);
  if (reply.ok) {
    await reloadRecording();
    S.reload();
  }
}

async function keepOut() {
  if (L.keepFrom === null) {
    L.keepFrom = P.state.time;
    renderListenMid();
    return;
  }
  const at = Math.min(L.keepFrom, P.state.time);
  const until = Math.max(L.keepFrom, P.state.time);
  L.keepFrom = null;
  const line = currentLine(at);
  const reply = await S.do({ do: "mark", person: personId(), rec: L.rec, at, until, out: true,
    words: line ? line.words : "" });
  S.toast(reply.said, !reply.ok);
  await reloadRecording();
  renderListenMid();
  S.reload();
}

/* -- marks, and Listen with me ------------------------------------------- */

function marksShown() {
  return ((L.data && L.data.marks) || []).filter((m) => !(family() && m.out));
}

function markRows(editable) {
  const marks = marksShown();
  if (!marks.length) return make("p", { class: "sw-hint" }, "No marks yet.");
  return make("ul", { class: "sw-marks" }, ...marks.map((m) => make("li", { class: m.out ? "out" : "" },
    make("button", { type: "button", class: "sw-jump", onclick: () => P.seek(m.at) },
      make("span", { class: "sw-time" }, m.out ? `Keep out ${fmt(m.at)}-${fmt(m.until)}` : fmt(m.at)),
      make("span", {}, m.words)),
    editable ? button("Remove", async () => {
      const reply = await S.do({ do: "mark", person: personId(), remove: m.id });
      S.toast(reply.said, !reply.ok);
      await reloadRecording();
      S.reload();
    }, "st-btn st-quiet", { "aria-label": `Remove the mark at ${fmt(m.at)}` }) : null)));
}

function renderMarks() {
  if ($listen.marks) fill($listen.marks, make("h3", {}, "Marks"), markRows(true));
}

async function putOnBoard(text, extra = {}) {
  const reply = await S.do({ do: "card", person: personId(), text, col: "ask", tag: "question", by: "atlas", ...extra });
  S.toast(reply.ok ? "On the board, under \"To ask\"." : reply.said, !reply.ok);
  if (reply.ok) S.reload();
}

function logEntry(entry) {
  const parts = [];
  if (entry.asked) parts.push(make("p", { class: "sw-asked" }, entry.asked));
  if (entry.answer) parts.push(make("p", {}, entry.answer));
  for (const line of entry.lines || []) {
    parts.push(make("button", { type: "button", class: "sw-jump sw-quote", onclick: () => P.seek(line.at) },
      make("span", { class: "sw-time" }, fmt(line.at)), make("span", {}, `"${line.words}"`)));
  }
  if (entry.why) parts.push(make("p", { class: "sw-hint" }, entry.why));
  if (entry.question) {
    parts.push(make("p", { class: "sw-question" }, entry.question),
      button("Put this question on the board", () => putOnBoard(entry.question, { rec: L.rec, at: entry.at }),
        "st-btn"));
  }
  return make("li", {}, ...parts);
}

function renderLog() {
  const node = $listen.log;
  if (!node) return;
  fill(node, ...L.log.slice().reverse().map(logEntry));
}

async function askListen(question) {
  if (L.asking || !L.rec) return;
  const rec = L.rec;
  const at = P.state.time;
  L.asking = true;
  if ($listen.thinking) $listen.thinking.textContent = "Atlas is thinking on this PC...";
  const reply = await S.do(question ? { do: "listen", person: personId(), rec, at, question }
    : { do: "listen", person: personId(), rec, at });
  L.asking = false;
  if ($listen.thinking) $listen.thinking.textContent = "";
  if (rec !== L.rec) return;
  if (!reply.ok) {
    S.toast(reply.said, true);
    return;
  }
  if (question) L.log.push({ asked: question, answer: reply.answer, lines: reply.lines, at });
  else if (reply.line || reply.question) {
    L.log.push({ lines: reply.line ? [reply.line] : [], why: reply.why, question: reply.question, at });
  } else if ($listen.thinking) $listen.thinking.textContent = reply.said || "Listening.";
  renderLog();
}

window.setInterval(() => {
  if (!L.listening || !P.state.playing) return;
  L.heardFor += 1;
  if (L.heardFor >= 120) {
    L.heardFor = 0;
    askListen("");
  }
}, 1000);

function renderListenSide() {
  const node = $listen.side;
  if (!node) return;
  $listen.marks = make("section", { class: "sw-card" });
  $listen.log = make("ul", { class: "sw-log", "aria-live": "polite" });
  $listen.thinking = make("p", { class: "sw-hint", role: "status" });
  const toggle = button(L.listening ? "Listen with me: on" : "Listen with me: off", () => {
    L.listening = !L.listening;
    L.heardFor = 0;
    renderListenSide();
  }, L.listening ? "st-btn sw-toggle on" : "st-btn sw-toggle", { "aria-pressed": String(L.listening),
    disabled: !L.data });
  const box = make("input", { type: "text", placeholder: "Ask about this", "aria-label": "Ask Atlas" });
  const ask = () => {
    const question = box.value.trim();
    if (!question) return;
    box.value = "";
    askListen(question);
  };
  box.addEventListener("keydown", (e) => {
    if (e.key === "Enter") ask();
  });
  const withMe = make("section", { class: "sw-card sw-withme" }, make("h3", {}, "Listen with me"), toggle,
    make("p", { class: "sw-hint" }, "When it is on, about every 2 minutes of playing, Atlas points at one line "
      + "and offers one open question."),
    L.listening ? button("Ask Atlas now", () => askListen("")) : null,
    make("div", { class: "sw-row" }, box, S.talkButton(box), button("Ask", ask, "st-btn", { disabled: !L.data })),
    $listen.thinking, $listen.log);
  fill(node, withMe, $listen.marks);
  renderMarks();
  renderLog();
}

// Never two voices at once: playing a recording (button, space bar, "Hear it")
// ends the read-back, as on the phone.
P.on((st) => {
  if (st.playing && W.reading) stopReading();
});

/* -- space bar ------------------------------------------------------------ */

document.addEventListener("keydown", (e) => {
  if (e.key !== " " || e.repeat || e.ctrlKey || e.altKey || e.metaKey || !L.rec) return;
  if (e.target.closest && e.target.closest("input, textarea, select, button, summary, a")) return;
  if (!["listen", "write"].includes(S.state.tab)) return;
  e.preventDefault();
  P.toggle();
});

/* ======================================================================
   Write
   ====================================================================== */

const writePanel = document.getElementById("st-write");
const writeRoot = make("div", { class: "sw-write" });
writePanel.append(writeRoot);
const $write = { isVisible: () => !writePanel.hidden };
const W = {
  page: null, text: null, dirty: false, timer: 0, saving: null, conflict: "", state: null, editor: null,
  split: stored("stories.split", "no") === "yes", focus: false, reading: null, pieces: [], grammarGone: false,
};

function buildWrite() {
  $write.pages = make("nav", { class: "sw-pages sw-card", "aria-label": "Pages" });
  $write.center = make("div", { class: "sw-center" });
  $write.splitCol = make("div", { class: "sw-splitcol", hidden: true });
  $write.editor = make("aside", { class: "sw-editor", "aria-label": "Editor" });
  fill(writeRoot, $write.pages, $write.center, $write.splitCol, $write.editor);
  layout();
  renderPages();
  renderCenter();
  renderEditor();
  renderSplit();
}

function layout() {
  writeRoot.classList.toggle("sw-focus", W.focus);
  writeRoot.classList.toggle("sw-splitting", W.split && !W.focus);
  if ($write.splitCol) $write.splitCol.hidden = !W.split || W.focus;
}

/* -- the list of pages ---------------------------------------------------- */

const stateName = (id) => {
  const got = (desk().page_states || []).find((s) => s.id === id);
  return got ? got.name : id;
};

function renderPages() {
  const node = $write.pages;
  const p = person();
  if (!node || !p) return;
  const title = make("input", { type: "text", placeholder: "New page title", "aria-label": "New page title" });
  const add = async () => {
    const name = title.value.trim();
    if (!name) {
      S.toast("Give the page a title.", true);
      return;
    }
    if (!(await leavePage())) return;
    const reply = await S.do({ do: "page_new", person: personId(), title: name });
    S.toast(reply.said, !reply.ok);
    if (!reply.ok) return;
    await S.reload();
    await openPage(reply.page, true);
  };
  title.addEventListener("keydown", (e) => {
    if (e.key === "Enter") add();
  });
  const items = (p.pages || []).map((g) => make("li", {},
    make("button", { type: "button", class: W.page && W.page.id === g.id ? "sw-item on" : "sw-item",
      "aria-current": W.page && W.page.id === g.id ? "page" : null,
      onclick: async () => {
        if (await leavePage()) openPage(g.id);
      } },
    make("strong", {}, g.title),
    make("span", { class: "sw-meta" }, `${g.words} words - ${stateName(g.state)}`),
    g.changed_since ? make("span", { class: "sw-meta sw-state-failed" }, "Changed since they agreed") : null)));
  fill(node, make("h3", {}, "Pages"),
    make("div", { class: "sw-row" }, title, S.talkButton(title)), button("New page", add, "st-btn st-primary"),
    items.length ? make("ul", { class: "sw-items" }, ...items)
      : make("p", { class: "sw-hint" }, "No pages yet. Give one a title to begin."),
    W.page ? S.confirmButton("Set this page aside", "Set it aside? It is not deleted", setPageAside) : null,
    (p.pages_aside || []).length ? make("details", {},
      make("summary", {}, `Pages put aside (${p.pages_aside.length})`),
      make("ul", { class: "sw-items" }, ...p.pages_aside.map((g) => make("li", { class: "sw-row" },
        make("span", {}, g.title), button("Put back", async () => {
          const reply = await S.do({ do: "page_aside", person: personId(), page: g.id, back: true });
          S.toast(reply.said, !reply.ok);
          if (reply.ok) await S.reload();
        }))))) : null);
}

async function setPageAside() {
  if (!W.page || !(await savePage())) return;
  const page = W.page;
  const reply = await S.do({ do: "page_aside", person: page.person, page: page.id });
  S.toast(reply.said, !reply.ok);
  if (!reply.ok || W.page !== page) return;
  stopReading();
  Object.assign(W, { page: null, text: null, dirty: false, conflict: "", editor: null });
  clearTimeout(W.timer);
  renderCenter();
  renderEditor();
  redrawLines();
  await S.reload();
}

async function openPage(id, fresh) {
  stopReading();
  const pid = personId();
  const reply = await S.get({ what: "page", person: pid, page: id });
  if (pid !== personId()) return;
  if (!reply.ok) {
    S.toast(reply.said, true);
    return;
  }
  W.page = { id, person: pid, title: reply.title, sha: reply.sha, state: reply.state, editor: reply.editor,
    changed: reply.changed_since, saved: reply.text };
  W.dirty = false;
  W.conflict = "";
  W.editor = null;
  renderCenter(reply.text);
  renderPages();
  renderEditor();
  redrawLines();
  if (fresh && W.text) {
    W.text.focus();
    W.text.setSelectionRange(W.text.value.length, W.text.value.length);
  }
}

/* -- saving --------------------------------------------------------------- */

const saveNote = (text, bad) => {
  if ($write.saved) {
    $write.saved.textContent = text;
    $write.saved.classList.toggle("bad", !!bad);
  }
};

async function savePage() {
  if (W.saving) await W.saving;
  const page = W.page;
  if (!page || !W.text || !W.dirty || W.conflict) return !W.conflict;
  clearTimeout(W.timer);
  const text = W.text.value;
  saveNote("Saving...");
  W.saving = (async () => {
    const reply = await S.do({ do: "page_save", person: page.person, page: page.id, text, was: page.sha });
    if (W.page !== page) return reply.ok;
    if (reply.ok) {
      page.sha = reply.sha;
      page.saved = text;
      W.countsStale = true;
      W.dirty = W.text.value !== text;
      saveNote(W.dirty ? "Saving soon..." : "Saved");
      if (W.dirty) scheduleSave();
    } else if (/changed somewhere else/i.test(reply.said)) {
      W.conflict = reply.said;
      saveNote("Not saved", true);
      renderConflict();
    } else {
      saveNote(`Not saved: ${reply.said}`, true);
      scheduleSave(8000);
    }
    return reply.ok;
  })();
  const ok = await W.saving;
  W.saving = null;
  return ok;
}

function scheduleSave(after = 2000) {
  clearTimeout(W.timer);
  W.timer = window.setTimeout(savePage, after);
}

/** Before going to another page: keep what was typed. False means "stay here". */
let leaveWarned = false;
async function leavePage() {
  await savePage();
  if ((W.conflict || W.dirty) && !leaveWarned) {
    leaveWarned = true;
    S.toast("These words are not saved yet. Copy them first, or press again to leave.", true);
    return false;
  }
  leaveWarned = false;
  return true;
}

S.guard(leavePage);

/* The window's close button (windows.rs): the app cannot rely on "beforeunload", so the
   PC side asks here first. Pressing close a second time closes anyway. */
S.beforeClose = async () => {
  if (!(await leavePage())) return false;           // the words are saved first, whatever else
  if (S.recordingBusy && S.recordingBusy()) {
    S.toast("A recording is still going. Stop it before you close, or press close again.", true);
    return false;
  }
  const core = window.__TAURI__ && window.__TAURI__.core;
  if (core) await core.invoke("stories_close");
  return true;
};

window.addEventListener("beforeunload", (e) => {
  if (!W.dirty) return;
  savePage();
  e.preventDefault();
  e.returnValue = "A page is not saved yet.";
});

function renderConflict() {
  const node = $write.conflict;
  if (!node) return;
  node.hidden = !W.conflict;
  if (!W.conflict) return;
  fill(node, make("p", {}, W.conflict),
    make("div", { class: "sw-row" }, button("Copy my words", () => copyText(W.text.value), "st-btn st-primary"),
      S.confirmButton("Open the other version", "My words here will go. Open it?", () => openPage(W.page.id))));
}

/* -- the writing page ----------------------------------------------------- */

function grow() {
  const box = W.text;
  if (!box || box.hidden) return;
  const scroller = $write.scroller;
  const at = scroller.scrollTop;
  box.style.height = "auto";
  box.style.height = `${box.scrollHeight + 4}px`;
  scroller.scrollTop = at;
}

function typed() {
  W.dirty = !W.page || W.text.value !== W.page.saved;
  grow();
  if (!W.dirty) return;
  saveNote("Saving soon...");
  if (!W.conflict) scheduleSave();
}

function setSize(delta) {
  const now = Math.max(15, Math.min(34, Number(stored("stories.textSize", "20")) + delta));
  keep("stories.textSize", String(now));
  writeRoot.style.setProperty("--sw-size", `${now}px`);
  grow();
}

async function setState(id) {
  if (!(await savePage())) return;
  const page = W.page;
  const reply = await S.do({ do: "page_state", person: page.person, page: page.id, state: id });
  S.toast(reply.said, !reply.ok);
  if (!reply.ok) return;
  const fresh = await S.get({ what: "page", person: page.person, page: page.id });
  if (fresh.ok && W.page === page) Object.assign(page, { state: fresh.state, editor: fresh.editor, changed: false });
  renderStates();
  renderEditor();
  S.reload();
}

function renderStates() {
  const node = $write.states;
  if (!node || !W.page) return;
  fill(node, ...(desk().page_states || []).map((s) => button(s.name, () => setState(s.id),
    s.id === W.page.state ? "st-btn sw-chip on" : "st-btn sw-chip",
    { "aria-pressed": String(s.id === W.page.state) })));
}

const talking = (on) => {
  if (!$write.talk) return;
  $write.talk.textContent = on ? "Stop talking" : "Talk it in";
  $write.talk.classList.toggle("on", on);
  $write.talk.setAttribute("aria-pressed", String(on));
};
window.addEventListener("stories:dictation", (e) => {
  if (e.detail.input === W.text) talking(e.detail.state === "listening" || e.detail.state === "starting");
});

function renderCenter(text) {
  const node = $write.center;
  if (!node) return;
  if (!W.page) {
    fill(node, make("div", { class: "sw-welcome" }, make("h2", {}, "Write"),
      make("p", {}, "Pick a page from the list, or give a new one a title. The words are yours: Atlas only "
        + "points at things and asks.")));
    return;
  }
  W.text = make("textarea", { class: "sw-page", spellcheck: "true", "aria-label": `Page: ${W.page.title}` });
  W.text.value = text !== undefined ? text : W.page.saved;
  W.text.addEventListener("input", typed);
  const reading = make("div", { class: "sw-reading", hidden: true, tabindex: "0", "aria-label": "Reading view" });
  $write.reading = reading;
  $write.saved = make("span", { class: "sw-saved", role: "status" }, "Saved");
  $write.states = make("div", { class: "sw-row sw-states", role: "group", "aria-label": "Where this page is" });
  $write.conflict = make("div", { class: "sw-conflict", role: "alert", hidden: true });
  $write.talk = button("Talk it in", () => A.dictateInto(W.text), "st-btn st-primary sw-talk",
    { "aria-pressed": "false" });
  const focus = button(W.focus ? "Leave focus" : "Focus", () => {
    W.focus = !W.focus;
    focus.textContent = W.focus ? "Leave focus" : "Focus";
    layout();
    grow();
  }, "st-btn");
  const split = button(W.split ? "Hide the recording" : "Show the recording", () => {
    W.split = !W.split;
    keep("stories.split", W.split ? "yes" : "no");
    split.textContent = W.split ? "Hide the recording" : "Show the recording";
    layout();
    renderSplit();
    grow();
  }, "st-btn");
  const tools = make("div", { class: "sw-row sw-bar" }, $write.talk, split, focus,
    button("A-", () => setSize(-1), "st-btn", { "aria-label": "Smaller writing" }),
    button("A+", () => setSize(1), "st-btn", { "aria-label": "Bigger writing" }),
    button(SHARE_BUTTON, () => openShareCopy({
      kind: "page", id: `${W.page.person}/${W.page.id}`,
      invoke: (command, args) => window.__TAURI__.core.invoke(command, args),
    }), "st-btn", { title: "Shows exactly what would leave. Atlas sends nothing." }),
    make("span", { class: "sw-grow" }), $write.saved);
  $write.scroller = make("div", { class: "sw-sheet" }, W.text, reading);
  $write.read = make("div", { class: "sw-readbar" });
  fill(node, make("div", { class: "sw-head" }, make("h2", {}, W.page.title), $write.states), tools,
    $write.conflict, $write.scroller, $write.read);
  renderStates();
  renderReadBar();
  renderConflict();
  writeRoot.style.setProperty("--sw-size", `${stored("stories.textSize", "20")}px`);
  requestAnimationFrame(grow);
}

/* -- read it to me -------------------------------------------------------- */

let readState = "stopped";

function renderReadBar() {
  const node = $write.read;
  if (!node) return;
  const manners = desk().manners || [{ id: "story", name: "Like a story" }];
  const voices = desk().voices || [{ id: "same", name: "Same as Atlas" }];
  const manner = select(manners, stored("stories.manner", "story"), (v) => keep("stories.manner", v), "How to read");
  const voice = select(voices, stored("stories.voice", "same"), (v) => keep("stories.voice", v), "Voice");
  const theirs = make("input", { type: "checkbox", checked: stored("stories.real", "yes") === "yes" });
  theirs.addEventListener("change", () => keep("stories.real", theirs.checked ? "yes" : "no"));
  const playing = readState === "reading" || readState === "preparing" || readState === "paused";
  fill(node, make("strong", {}, "Read it to me"),
    playing
      ? button(readState === "paused" ? "Carry on" : "Pause", () => {
        if (readState === "paused") W.reading.resume();
        else W.reading.pause();
      }, "st-btn st-primary", { disabled: readState === "preparing" })
      : button("Read", () => startReading(W.text.selectionStart || 0), "st-btn st-primary"),
    playing ? button("Stop", stopReading) : null,
    manner, voice, make("label", { class: "sw-check" }, theirs, make("span", {}, "Their own voice for quotes")),
    make("span", { class: "sw-hint sw-grow" }, readState === "preparing" ? "Getting the voice ready..."
      : readState === "reading" || readState === "paused" ? "Click a sentence to start from it." : ""));
}

function showReading(text, pieces) {
  const view = $write.reading;
  const parts = [];
  let at = 0;
  pieces.forEach((piece, i) => {
    if (piece.from > at) parts.push(text.slice(at, piece.from));
    parts.push(make("span", { class: piece.real ? "sw-piece real" : "sw-piece", dataset: { n: String(i) },
      onclick: () => W.reading && W.reading.jumpTo(i), tabindex: "0",
      onkeydown: (e) => {
        if (e.key === "Enter" && W.reading) W.reading.jumpTo(i);
      } }, text.slice(piece.from, piece.to)));
    at = piece.to;
  });
  parts.push(text.slice(at));
  fill(view, ...parts);
  view.hidden = false;
  W.text.hidden = true;
}

async function startReading(from) {
  if (!W.page) return;
  await A.stopDictation();
  await savePage();
  P.pause();
  stopReading();
  const text = W.text.value;
  let mine = null;
  mine = A.readAloud({
    person: W.page.person, page: W.page.id, text,
    manner: stored("stories.manner", "story"), voice: stored("stories.voice", "same"),
    real: stored("stories.real", "yes") === "yes", startAt: from > 0 && from < text.length ? from : 0,
    onPieces: (pieces) => showReading(text, pieces),
    onPiece: (i, piece) => {
      for (const node of $write.reading.querySelectorAll(".sw-piece.now")) node.classList.remove("now");
      const span = $write.reading.querySelector(`[data-n="${i}"]`);
      if (!span) return;
      span.classList.add("now");
      span.scrollIntoView({ block: "center", behavior: reducedMotion() ? "auto" : "smooth" });
      span.title = piece.real ? "Their own voice" : "";
    },
    onState: (state, said) => {
      if (mine && W.reading !== mine) return;
      readState = state;
      if (state === "error") S.toast(said, true);
      if (state === "done" || state === "error" || state === "stopped") endReading();
      else renderReadBar();
    },
  });
  W.reading = mine;
  readState = "preparing";
  renderReadBar();
}

function endReading() {
  readState = "stopped";
  W.reading = null;
  if ($write.reading) {
    $write.reading.hidden = true;
    fill($write.reading);
  }
  if (W.text) W.text.hidden = false;
  renderReadBar();
  grow();
}

function stopReading() {
  const now = W.reading;
  W.reading = null;
  if (now) now.stop();
  if (readState !== "stopped") endReading();
}

/* -- jumping to a place on the page --------------------------------------- */

/** The same paragraphs the PC counts: headings and marks-only blocks are left out. */
function paragraphs(text) {
  const out = [];
  for (const m of text.matchAll(/(?:(?!\n\s*\n)[\s\S])+/g)) {
    const block = m[0].replace(/^\s+/, "");
    const lead = m[0].length - block.length;
    if (block && !block.startsWith("#") && /\w/.test(block)) {
      out.push({ from: m.index + lead, to: m.index + m[0].length });
    }
  }
  return out;
}

function findQuote(text, quote, para) {
  const paras = paragraphs(text);
  const range = para ? paras[para - 1] : null;
  if (quote) {
    const pattern = quote.trim().split(/\s+/).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("\\s+");
    const inRange = (m) => m && (!range || (m.index >= range.from - 1 && m.index < range.to));
    const all = [...text.matchAll(new RegExp(pattern, "gi"))];
    const got = all.find(inRange) || all[0];
    if (got) return { from: got.index, to: got.index + got[0].length };
  }
  return range;
}

/** Select the words and bring them to the middle of the page. */
function showPlace(from, to) {
  if (!W.text) return;
  stopReading();
  W.text.focus({ preventScroll: true });
  W.text.setSelectionRange(from, to);
  const mirror = make("div", { class: "sw-page sw-mirror", "aria-hidden": "true" });
  mirror.style.width = `${W.text.clientWidth}px`;
  const spot = make("span", {}, W.text.value.slice(from, to) || ".");
  mirror.append(W.text.value.slice(0, from), spot);
  $write.scroller.append(mirror);
  const top = spot.offsetTop;
  mirror.remove();
  const scroller = $write.scroller;
  scroller.scrollTo({ top: Math.max(0, W.text.offsetTop + top - scroller.clientHeight / 3),
    behavior: reducedMotion() ? "auto" : "smooth" });
}

function jump(quote, para) {
  const got = findQuote(W.text.value, quote, para);
  if (got) showPlace(got.from, got.to);
  else S.toast("I can't find those words on the page any more.", true);
}

/* -- the editor column ---------------------------------------------------- */

const HELP = {
  check: "Look for slips", sources: "Check names and years", read: "Read it like a reader",
  outline: "What each paragraph does", questions: "Ask me questions",
};
const LOOKING = {
  slowed: "A reader slowed here", confused: "This may confuse", jump: "A jump in time or place",
  who: "Who is this?", curious: "A reader wants to know more",
};
const NOTE_KINDS = {
  double: "Same word twice", long_sentence: "Long sentence", long_paragraph: "Long paragraph",
  tag: "Strong word for said", echo: "Repeated word", rhythm: "Even rhythm", source: "Where is this from?",
  care: "Left out on purpose?",
};

const jumper = (label, quote, para) => make("button", { type: "button", class: "sw-jump sw-quote",
  onclick: () => jump(quote, para) }, label);

function noteItem(n) {
  return make("li", { class: n.kind === "care" ? "care" : "" },
    make("strong", {}, NOTE_KINDS[n.kind] || LOOKING[n.kind] || "Worth a look"),
    jumper(n.quote ? `"${n.quote}"` : `Paragraph ${n.para}`, n.quote, n.para),
    make("p", {}, n.say), make("p", { class: "sw-hint" }, n.why));
}

function results(kind, out) {
  const parts = [];
  if (kind === "eyes") {
    parts.push(make("p", { class: "sw-note-said" }, out.said), make("p", { class: "sw-stage" }, out.viewpoint),
      make("ul", { class: "sw-notes" }, ...out.notes.map((n) => make("li", {},
        jumper(`"${n.quote}"`, n.quote), make("p", {}, n.might),
        n.ask ? make("p", { class: "sw-question" }, n.ask) : null,
        n.ask ? button("Put on the board", () => putOnBoard(n.ask, { page: W.page.id })) : null))));
  } else if (kind === "people") {
    parts.push(make("p", { class: "sw-note-said" }, out.said), out.people.length
      ? make("ul", { class: "sw-notes" }, ...out.people.map((row) => make("li", {},
        make("strong", {}, row.times > 1 ? `${row.name} (${row.times} times)` : row.name),
        ...row.lines.map((line) => jumper(`"${line}"`, line)))))
      : make("p", {}, "I did not find any names on this page."));
    if (out.differ.length) {
      parts.push(make("p", { class: "sw-stage" }, "People remember these differently"),
        make("ul", { class: "sw-notes" }, ...out.differ.map((f) => make("li", {}, make("p", {}, f.words),
          make("p", {}, `Or: ${f.other}`)))));
    }
  } else if (kind === "outline") {
    parts.push(make("p", { class: "sw-hint" }, out.said),
      make("ol", { class: "sw-outline" }, ...out.paragraphs.map((r) => make("li", { value: String(r.n) },
        make("button", { type: "button", class: "sw-jump", onclick: () => jump("", r.n) },
          make("span", { class: `sw-kind sw-kind-${r.kind}` }, r.kind), make("span", {}, r.does))))));
  } else if (kind === "questions") {
    parts.push(make("p", { class: "sw-hint" }, out.said),
      make("ul", { class: "sw-notes" }, ...out.questions.map((q) => make("li", {},
        make("p", { class: "sw-question" }, q),
        button("Put on the board", () => putOnBoard(q, { page: W.page.id }))))));
  } else {
    const rows = (out.notes || []).filter((n) => !(family() && n.kind === "care"));
    if (out.good) {
      parts.push(make("div", { class: "sw-good" }, make("strong", {}, "What works"),
        jumper(`"${out.good.quote}"`, out.good.quote), make("p", {}, out.good.why)));
    }
    if (out.sizes) {
      parts.push(make("p", { class: "sw-hint" }, `${out.sizes.words} words, about ${out.sizes.minutes} min to read, `
        + `${out.sizes.paragraphs} paragraphs, ${out.sizes.average} words in an average sentence.`));
    }
    parts.push(rows.length ? make("ul", { class: "sw-notes" }, ...rows.map(noteItem))
      : make("p", {}, "I did not notice anything this time."),
    make("p", { class: "sw-hint" }, out.said));
  }
  if (out.parts > 1) {
    parts.push(make("p", { class: "sw-row" }, `Part ${out.part + 1} of ${out.parts}.`,
      out.part + 1 < out.parts ? button("Next part", () => askEditor(kind, out.part + 1, W.editor.who)) : null));
  }
  return parts;
}

async function askEditor(kind, part, who) {
  if (!W.page || (W.editor && W.editor.busy)) return;
  const page = W.page;
  W.editor = { kind, who, busy: true };
  renderEditor();
  const reply = await S.do({ do: "feedback", person: page.person, page: page.id, kind, part, who,
    text: W.text.value });
  if (W.page !== page) return;
  W.editor = reply.ok ? { kind, who, out: reply } : { kind, who, failed: reply.said };
  renderEditor();
}

/** Read the page as someone else might, and see who is named in it. */
function otherEyes() {
  const eyes = desk().eyes || [];
  const on = (kind) => (W.editor && W.editor.kind === kind ? "st-btn on" : "st-btn");
  const pick = eyes.length ? select(eyes, stored("stories.eyes", eyes[0].id), (v) => keep("stories.eyes", v),
    "Whose eyes") : null;
  return make("div", { class: "sw-help" },
    pick, pick ? button("Through other eyes", () => askEditor("eyes", 0, pick.value), on("eyes")) : null,
    button("Who is in this", () => askEditor("people"), on("people")));
}

/* spelling and grammar: checked on this PC by the desktop app, never by the model */
async function spelling() {
  const text = W.text.value;
  let found;
  try {
    found = await window.__TAURI__.core.invoke("story_grammar", { text });
  } catch {
    W.grammarGone = true;
    W.editor = null;
    renderEditor();
    return;
  }
  W.editor = { kind: "grammar", found: found.map((f) => ({ ...f, was: text.slice(f.from, f.to) })) };
  renderEditor();
}

function applyFix(item, word) {
  const box = W.text;
  if (box.value.slice(item.from, item.to) !== item.was) {
    S.toast("The page changed. Press Spelling again.", true);
    return;
  }
  box.focus({ preventScroll: true });
  box.setSelectionRange(item.from, item.to);
  const done = word ? document.execCommand("insertText", false, word) : document.execCommand("delete");
  if (!done) {
    box.setRangeText(word, item.from, item.to, "end");
    box.dispatchEvent(new Event("input", { bubbles: true }));
  }
  const shift = word.length - (item.to - item.from);
  W.editor.found = W.editor.found.filter((f) => f !== item).map((f) => (f.from >= item.to
    ? { ...f, from: f.from + shift, to: f.to + shift } : f));
  renderEditor();
}

function grammarList(found) {
  if (!found.length) return [make("p", {}, "No spelling slips that I know of. I can miss some.")];
  return [make("ul", { class: "sw-notes" }, ...found.map((f) => make("li", {},
    make("button", { type: "button", class: "sw-jump sw-quote", onclick: () => showPlace(f.from, f.to) },
      `"${f.was}"`),
    make("p", {}, f.say),
    make("div", { class: "sw-row" }, ...f.words.map((w) => button(w ? `Use "${w}"` : "Take it out",
      () => applyFix(f, w)))))))];
}

/* facts about this person's life, kept with their stories */
function factsBox() {
  const p = person();
  const facts = (p && p.facts) || [];
  const kinds = desk().fact_kinds || [];
  const words = make("textarea", { rows: "2", "aria-label": "The fact" });
  const other = make("textarea", { rows: "2", "aria-label": "The other version", hidden: true });
  const from = make("input", { type: "text", placeholder: "Who or what says so", "aria-label": "From" });
  const kind = select(kinds, "memory", (v) => { other.hidden = v !== "differ"; }, "Where it comes from");
  const add = button("Save this fact", async () => {
    const reply = await S.do({ do: "fact", person: personId(), kind: kind.value, words: words.value,
      other: other.value, from: from.value });
    S.toast(reply.said, !reply.ok);
    if (reply.ok) await S.reload();
  }, "st-btn st-primary");
  const list = make("ul", { class: "sw-notes" }, ...facts.map((f) => make("li", {}, make("p", {}, f.words),
    f.other ? make("p", {}, `Or: ${f.other}`) : null,
    make("p", { class: "sw-hint" }, [(kinds.find((k) => k.id === f.kind) || {}).name, f.from]
      .filter(Boolean).join(" - ")))));
  return make("details", { class: "sw-card sw-facts" }, make("summary", {}, `Facts (${facts.length})`), list,
    make("div", { class: "sw-row" }, words, S.talkButton(words)), kind, other, from, add);
}

function renderEditor() {
  const node = $write.editor;
  if (!node) return;
  const open = node.querySelector(".sw-facts");
  const wasOpen = open && open.open;
  const facts = factsBox();
  facts.open = !!wasOpen;
  if (!W.page) {
    fill(node, facts);
    return;
  }
  const info = W.page.editor || { stage: "", say: "", try: [] };
  const order = [...info.try, ...Object.keys(HELP).filter((k) => !info.try.includes(k))];
  const spell = W.grammarGone ? null : button("Spelling", spelling, W.editor && W.editor.kind === "grammar"
    ? "st-btn on" : "st-btn");
  const buttons = make("div", { class: "sw-help" }, ...order.map((k) => button(HELP[k], () => askEditor(k),
    [ "st-btn", info.try.includes(k) ? "st-primary" : "", W.editor && W.editor.kind === k ? "on" : "" ]
      .filter(Boolean).join(" "))), spell);
  const e = W.editor;
  let body = [];
  if (e && e.busy) body = [make("p", { role: "status" }, "Atlas is reading on this PC...")];
  else if (e && e.failed) body = [make("p", { class: "sw-said", role: "alert" }, e.failed)];
  else if (e && e.kind === "grammar") body = grammarList(e.found);
  else if (e && e.out) body = results(e.kind, e.out);
  fill(node, make("section", { class: "sw-card sw-advice" }, make("h3", {}, "Editor"),
    make("p", { class: "sw-stage" }, info.stage), make("p", { class: "sw-hint" }, info.say), buttons, otherEyes(),
    make("div", { class: "sw-results", "aria-live": "polite" }, ...body)), facts);
}

/* -- the recording beside the page ---------------------------------------- */

function renderSplit() {
  const node = $write.splitCol;
  if (!node) return;
  views = views.filter((v) => !node.contains(v.node));
  fill(node);
  layout();
  if (!W.split || W.focus) return;
  const p = person();
  const recs = (p && p.recordings) || [];
  if (!recs.length) {
    node.append(make("p", { class: "sw-hint" }, "There are no recordings for this person yet."));
    return;
  }
  const pick = select([{ id: "", name: "Choose a recording" }, ...recs.map((r) => ({ id: r.id, name: r.title }))],
    L.rec, (v) => v && loadRecording(v), "Recording to listen to");
  node.append(pick);
  if (!L.data) return;
  const transcript = transcriptView(true);
  views.push(transcript);
  const marks = make("details", { class: "sw-card" }, make("summary", {}, `Marks (${marksShown().length})`),
    markRows(false));
  node.append(playerBar(true), button("Mark this moment", addMark), transcript.node, marks);
  transcript.render();
}

/* ======================================================================
   Wiring to the shell
   ====================================================================== */

let builtFor = null;

function reset() {
  stopReading();
  A.stopDictation();
  P.stop();
  for (const off of offs.splice(0)) off();
  views = [];
  Object.assign(L, { rec: "", data: null, keepFrom: null, listening: false, log: [], names: {} });
  Object.assign(W, { page: null, text: null, dirty: false, conflict: "", editor: null });
  clearTimeout(W.timer);
}

S.on("open", () => {
  savePage();
  reset();
  builtFor = null;
});

S.on("person", () => {
  if (builtFor !== personId()) {
    builtFor = personId();
    buildListen();
    buildWrite();
  } else {
    renderRecordCard();
    renderRecList();
    renderPages();
    if (!W.page || !$write.editor.contains(document.activeElement)) renderEditor();
    const card = person().card || {};
    const stateNow = (person().recordings || []).find((r) => r.id === L.rec);
    if (L.data && stateNow && stateNow.transcript !== L.data.transcript) reloadRecording();
    else if (L.data && card.said !== L.cardSaid) renderListenMid();
    L.cardSaid = card.said;
  }
  watch();
});

S.on("family", () => {
  if (!builtFor) return;
  renderListenMid();
  renderListenSide();
  renderEditor();
  renderSplit();
});

// "Hear it at 0:09" and "Open this page" from a profile or the last check.
async function jumped() {
  const want = S.state.jump;
  if (!want) return;
  S.state.jump = null;
  if (L.rec !== want.rec) await loadRecording(want.rec);
  if (L.rec !== want.rec) return;
  P.seek(want.at || 0);
  P.play();
}
async function wanted() {
  const page = S.state.pageWanted;
  if (!page) return;
  S.state.pageWanted = null;
  await openPage(page);
}
S.on("jump", () => { jumped(); });
S.on("openpage", () => { wanted(); });

S.on("tab", (name) => {
  if (name !== "listen" && name !== "write") stopReading();
  // Word counts and the tree are read from the PC, so read them again after a
  // page was saved. Not while still writing: that would redraw around the words.
  if (name !== "write") {
    savePage().then(() => {
      if (!W.countsStale) return;
      W.countsStale = false;
      S.reload();
    });
  }
  requestAnimationFrame(grow);
});
window.addEventListener("resize", grow);
