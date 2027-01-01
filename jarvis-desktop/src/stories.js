/**
 * stories.js - the Story desk window's shell and the small helpers every part uses.
 *
 * Load order (all modules): stories.js, stories-audio.js, stories-write.js, stories-people.js.
 * Nothing starts until DOMContentLoaded, so every part has had its say first.
 *
 * THE CONTRACT (window.Stories)
 *   get(query), do(body)   the PC's answer as one object: {ok, said, http, ...}. Never throws;
 *                          a failure is {ok:false, said:"plain words"}.
 *   say(res)               show res.said as a small message (red when not ok). Returns res.ok.
 *   state                  {desk, person, personId, family, tab}
 *   on(event, fn) / emit(event, data)
 *        "desk"    state.desk was read again
 *        "open"    another person was chosen (data: id or "")
 *        "person"  state.person was read (again)      "tab"  data: the tab's name
 *        "family"  data: true/false - re-draw and hide what family must not see
 *   openPerson(id, tab)    showTab(name)    refresh()  (desk, then the person)    reload() (person only)
 *   el(tag, attrs, ...children)   text only, never innerHTML. attrs: class, text, onclick..., dataset
 *   toast(text, bad)       drawer(title, ...nodes) / closeDrawer()
 *   talkButton(input)      a "Say it" button for one text box (empty when audio is not there)
 *   box(label, input)      a labelled box with its Talk button
 *   confirmButton(label, sure, fn, cls)   asks once before doing something that removes
 *   upload(file, {into, title, recorded, onProgress})   sends a file in pieces to the open person
 *   picture(fileId)        an object URL for one of the open person's photos (or "")
 */

const THEMES = ["deep-space", "paper", "high-contrast"];
try {
  const saved = localStorage.getItem("jarvis.theme");
  if (THEMES.includes(saved)) document.documentElement.setAttribute("data-theme", saved);
} catch {
  /* cleared site data: the default theme is right */
}

const TABS = ["profile", "board", "listen", "write", "finish"];
const listeners = new Map();
const state = { desk: null, person: null, personId: "", family: false, tab: "profile" };
const $ = (id) => document.getElementById(id);

function on(event, fn) {
  if (!listeners.has(event)) listeners.set(event, []);
  listeners.get(event).push(fn);
}

function emit(event, data) {
  for (const fn of listeners.get(event) || []) {
    try {
      fn(data);
    } catch (e) {
      console.error(e);
    }
  }
}

async function call(command, args) {
  const invoke = window.__TAURI__ && window.__TAURI__.core && window.__TAURI__.core.invoke;
  if (!invoke) return { ok: false, http: 0, said: "This window only works inside the Atlas program." };
  try {
    const got = await invoke(command, args);
    const body = got && typeof got.body === "object" && got.body ? got.body : {};
    const http = Number(got && got.status) || 0;
    const ok = http >= 200 && http < 300 && body.ok !== false;
    return { ...body, ok, http, said: String(body.said || (ok ? "" : "The PC did not say why. Try again.")) };
  } catch (e) {
    return { ok: false, http: 0, said: String((e && e.message) || e || "Atlas could not reach the PC.") };
  }
}

const get = (query) => call("stories_get", { query });
const send = (body) => call("stories_do", { body });

/** Elements from data, safely: strings become text nodes, never markup. */
function el(tag, attrs, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs || {})) {
    if (value === null || value === undefined || value === false) continue;
    if (key === "class") node.className = value;
    else if (key === "text") node.textContent = value;
    else if (key === "dataset") Object.assign(node.dataset, value);
    else if (key.startsWith("on") && typeof value === "function") node.addEventListener(key.slice(2), value);
    else if (key === "value") node.value = value;
    else if (key === "checked" || key === "disabled" || key === "hidden") node[key] = !!value;
    else node.setAttribute(key, value === true ? "" : String(value));
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(String(child)));
  }
  return node;
}

let toastTimer = 0;
function toast(text, bad) {
  const box = $("st-toast");
  if (!box || !text) return;
  box.textContent = text;
  box.classList.toggle("bad", !!bad);
  box.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (box.hidden = true), Math.min(12000, 3500 + String(text).length * 45));
}

function say(res) {
  if (res && res.said) toast(res.said, !res.ok);
  return !!(res && res.ok);
}

/* ---- the side drawer ------------------------------------------------- */

let drawerBack = null;
function drawer(title, ...nodes) {
  const box = $("st-drawer");
  if (box.hidden) drawerBack = document.activeElement;
  const close = el("button", { type: "button", class: "st-btn", "data-voice-close": "", onclick: closeDrawer }, "Close");
  box.replaceChildren(el("header", { class: "st-drawer-head" }, el("h2", { id: "st-drawer-title" }, title), close),
    el("div", { class: "st-drawer-body" }, ...nodes));
  box.hidden = false;
  close.focus();
  return box;
}

function closeDrawer() {
  const box = $("st-drawer");
  if (box.hidden) return;
  box.hidden = true;
  box.replaceChildren();
  if (drawerBack && drawerBack.isConnected) drawerBack.focus();
}

/* ---- shared controls -------------------------------------------------- */

function talkButton(input) {
  const audio = window.StoriesAudio;
  if (!audio || !audio.dictateInto) return document.createTextNode("");
  const button = el("button", { type: "button", class: "st-btn st-talk",
    "aria-label": "Say it instead of typing", title: "Say it instead of typing" }, "Speak instead");
  const show = (now) => {
    button.textContent = now === "listening" ? "Stop" : now === "working" || now === "starting" ? "Wait" : "Speak instead";
    button.setAttribute("aria-pressed", String(now === "listening"));
  };
  button.addEventListener("click", () => {
    input.focus();
    audio.dictateInto(input, { onState: show });
  });
  return button;
}

let boxCount = 0;
function box(label, input, ...extra) {
  if (!input.id) input.id = `st-box-${++boxCount}`;
  const talk = input.matches("textarea, input[type=text], input:not([type])") ? talkButton(input) : null;
  return el("div", { class: "st-field" }, el("label", { for: input.id }, label),
    el("div", { class: "st-field-row" }, input, talk), ...extra);
}

function confirmButton(label, sure, fn, cls) {
  let armed = 0;
  const button = el("button", { type: "button", class: cls || "st-btn st-quiet" }, label);
  button.addEventListener("click", () => {
    if (!armed) {
      button.textContent = sure;
      button.classList.add("st-armed");
      armed = setTimeout(() => {
        armed = 0;
        button.textContent = label;
        button.classList.remove("st-armed");
      }, 5000);
      return;
    }
    clearTimeout(armed);
    armed = 0;
    button.textContent = label;
    button.classList.remove("st-armed");
    fn();
  });
  return button;
}

/* ---- files ------------------------------------------------------------ */

function base64(bytes) {
  let out = "";
  for (let i = 0; i < bytes.length; i += 0x8000) out += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(out);
}

/** One file (or Blob with a name) to the open person, in pieces of 2 MiB. */
async function upload(file, opts = {}) {
  const person = opts.person || state.personId;
  const start = await send({ do: "upload_start", person, name: opts.name || file.name, bytes: file.size,
    title: opts.title || "", recorded: opts.recorded === true, into: opts.into });
  if (!start.ok) return start;
  const size = Math.min(Number(start.chunk) || 2097152, 2097152);
  let seq = 0;
  for (let at = 0; at < file.size; at += size) {
    const data = base64(new Uint8Array(await file.slice(at, at + size).arrayBuffer()));
    const got = await send({ do: "upload_chunk", upload: start.upload, seq: ++seq, data });
    if (!got.ok) {
      await send({ do: "upload_finish", upload: start.upload, cancel: true });
      return got;
    }
    if (opts.onProgress) opts.onProgress(Math.min(file.size, at + size), file.size);
  }
  return send({ do: "upload_finish", upload: start.upload, bytes: file.size });
}

const pictures = new Map();
/** A photo comes back in pieces; put them together once and keep the address. */
function picture(fileId, person = state.personId) {
  const key = `${person}/${fileId}`;
  if (!pictures.has(key)) {
    pictures.set(key, (async () => {
      const parts = [];
      let from = 0;
      let type = "";
      do {
        const got = await get({ what: "file", person, file: fileId, from });
        if (!got.ok) return "";
        parts.push(Uint8Array.from(atob(got.data), (c) => c.charCodeAt(0)));
        type = got.type;
        from = got.next;
      } while (from);
      return URL.createObjectURL(new Blob(parts, { type }));
    })().then((url) => {
      if (!url) pictures.delete(key);
      return url;
    }));
  }
  return pictures.get(key);
}

/* ---- people, tabs, family --------------------------------------------- */

async function readDesk() {
  const desk = await get({ what: "desk" });
  if (!desk.ok) {
    say(desk);
    const setup = $("st-setup");
    if (!state.desk) {
      setup.hidden = false;
      setup.replaceChildren(el("p", { class: "st-lead" }, desk.said),
        el("button", { type: "button", class: "st-btn st-primary", onclick: refresh }, "Try again"));
    }
    return null;
  }
  state.desk = desk;
  presetOffer(desk.preset_offer);
  emit("desk", desk);
  return desk;
}

let personAsk = 0;
async function reload() {
  if (!state.personId) return null;
  const ask = ++personAsk;
  const person = await get({ what: "person", person: state.personId });
  if (ask !== personAsk) return null;          // a later read, or another person, won
  if (!person.ok) {
    say(person);
    return null;
  }
  state.person = person;
  emit("person", person);
  return person;
}

/* The PC offers, once, a preset set up for writing. It stays until one of its buttons is pressed. */
function presetOffer(offer) {
  if (!offer || $("st-preset-offer")) return;
  const bar = el("div", { id: "st-preset-offer", class: "st-card", role: "status" },
    el("p", { title: offer.why }, offer.line), el("p", { class: "st-quiet-text" }, offer.why),
    el("div", { class: "st-row" }, offer.choices.map((c) => el("button", { type: "button", class: "st-btn",
      "data-k": `preset-${c.id}`, onclick: async () => {
        bar.remove();
        say(await send({ do: "preset_answer", act: c.id }));
      } }, c.label))));
  document.body.append(bar);
}

async function refresh() {
  if (!(await readDesk())) return;
  const people = state.desk.people || [];
  if (state.personId && !people.some((p) => p.id === state.personId)) await openPerson("");
  else if (state.personId) await reload();
  draw();
}

/* Coming back to the window re-reads who is listed (someone may have been added
   from chat or the phone). Nothing is redrawn unless the list changed, so a
   half-typed box is left alone. */
const listed = (desk) => JSON.stringify((desk.people || []).map((p) => [p.id, p.name]));
async function refreshPeople() {
  if (!state.desk || state.desk.state !== "ready") return;
  const desk = await get({ what: "desk" });
  if (!desk.ok) return;
  presetOffer(desk.preset_offer);              // the PC sends it once, so it is shown, never dropped
  if (listed(desk) === listed(state.desk)) return;
  await refresh();
}

/* Asked before another person is opened; false means "stay, something is not saved". */
const guards = [];
const guard = (fn) => guards.push(fn);
const settled = async () => {
  for (const ok of guards) if (!(await ok())) return false;
  return true;
};

async function openPerson(id, tab) {
  if (state.family && state.personId && id !== state.personId) return;
  if (state.personId && id !== state.personId) {
    if (!(await settled())) return;
  }
  const changed = id !== state.personId;
  if (changed) {
    closeDrawer();
    state.personId = id || "";
    state.person = null;
    personAsk++;
    emit("open", state.personId);
    for (const name of TABS) $(`st-${name}`).scrollTop = 0;
  }
  if (tab || changed) showTab(tab || "profile");
  draw();
  if (state.personId) await reload();
}

function showTab(name) {
  if (!TABS.includes(name)) return;
  state.tab = name;
  for (const t of TABS) {
    const button = $(`st-tab-${t}`);
    button.setAttribute("aria-selected", String(t === name));
    button.tabIndex = t === name ? 0 : -1;
    $(`st-${t}`).hidden = t !== name;
  }
  emit("tab", name);
}

/** Which of the big areas shows: first run, "pick someone", or one person. */
function draw() {
  const ready = state.desk && state.desk.state === "ready";
  $("st-app").dataset.ready = ready ? "yes" : "no";
  $("st-setup").hidden = ready && !!state.personId;
  $("st-person").hidden = !(ready && state.personId);
  $("st-family").disabled = !state.personId;
  const who = ready && (state.desk.people || []).find((p) => p.id === state.personId);
  $("st-who").textContent = who ? who.name : "";
  emit("draw");
}

async function setFamily(on_) {
  if (on_ && !state.personId) return;
  state.family = !!on_;
  closeDrawer();
  document.documentElement.classList.toggle("family", state.family);
  const button = $("st-family");
  button.setAttribute("aria-pressed", String(state.family));
  button.textContent = state.family ? "Family is here: on" : "Family is here";
  $("st-family-note").hidden = !state.family;
  // The tabs redraw themselves, which would throw the page back to the top.
  const places = TABS.map((t) => [$(`st-${t}`), $(`st-${t}`).scrollTop]);
  emit("family", state.family);
  const back = () => { for (const [panel, top] of places) panel.scrollTop = top; };
  back();
  requestAnimationFrame(back);
  const invoke = window.__TAURI__ && window.__TAURI__.core && window.__TAURI__.core.invoke;
  try {
    if (invoke) await invoke("stories_family", { on: state.family });
  } catch {
    if (state.family) toast("Private things are hidden, but Atlas could not go full screen.", true);
  }
}

const Stories = { get, do: send, say, state, on, emit, el, toast, drawer, closeDrawer, talkButton, box,
  confirmButton, upload, picture, guard, settled, openPerson, showTab, refresh, reload, setFamily, base64 };
window.Stories = Stories;

function boot() {
  window.addEventListener("focus", refreshPeople);
  for (const [n, name] of TABS.entries()) {
    const button = $(`st-tab-${name}`);
    button.addEventListener("click", () => showTab(name));
    button.addEventListener("keydown", (e) => {
      const step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      const to = e.key === "Home" ? 0 : e.key === "End" ? TABS.length - 1 :
        step ? (n + step + TABS.length) % TABS.length : -1;
      if (to < 0) return;
      e.preventDefault();
      showTab(TABS[to]);
      $(`st-tab-${TABS[to]}`).focus();
    });
  }
  $("st-family").addEventListener("click", () => setFamily(!state.family));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDrawer();
  });
  window.addEventListener("dragover", (e) => e.preventDefault());
  window.addEventListener("drop", (e) => e.preventDefault());
  refresh();
}

if (document.readyState === "complete") boot();
else document.addEventListener("DOMContentLoaded", boot);
