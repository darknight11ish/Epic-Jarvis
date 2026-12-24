/**
 * The Face studio: the Faces window's screen (the owner, 2026-12-22: "a
 * reworked easy to navigate UI screen on both"; "make sure I can change any
 * settings, remove any extra details, and more both through chat with atlas
 * and in settings for all of these additions").
 *
 * One live picture of the face stays beside nine tabs: Face, Build your own
 * (the owner, 2026-12-24: a character put together from parts), Orb and skin
 * (only while one of the characters is the face), Wear, Place, Let Atlas
 * choose, Holidays, Moving about, Little extras. Every option, word
 * and choice comes from the PC (backend/jarvis_face_extras.py, GET
 * /api/face-extras) - nothing is listed twice, so an option added there
 * appears here, on the phone and in what Atlas understands.
 *
 * Two Rust commands (animal.rs), the Faces window only: get_face_extras and
 * set_face_extra {change} - ONE change, no card (it is how the face looks).
 * The preview is this page's own display frame: it reads the same copy every
 * other face reads (animal-shared.js), so what it shows is what they show.
 *
 * Runs only in the Faces window itself, after faces.html's own script, whose
 * drawing (THEME, makeSurface, drawSurface) also makes the small pictures.
 *
 * @module face-studio
 */
/* global THEME, makeSurface, sizeSurface, drawSurface, currentDocument */

import { loadAnimal, storeAnimal, DEFAULTS } from "./animal-shared.js";

const TAURI = globalThis.__TAURI__;
const invoke = TAURI && TAURI.core && TAURI.core.invoke;
const $ = (id) => document.getElementById(id);
const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };

/** Tab -> the PC's sections (and single options) it shows. */
const TABS = [
  { id: "face", label: "Face" },
  { id: "make", label: "Build your own" },
  { id: "person", label: "Orb and skin", sections: ["person"], say: "\"Hold your orb\", \"put the orb away\", \"make your skin darker\", \"change the steward's skin tone to deep warm\"." },
  { id: "wear", label: "Wear", tiles: "item", say: "\"Put on a beanie\", \"take off the hat\", \"wear your own thing\"." },
  { id: "place", label: "Place", tiles: "place", also: ["place_moves"], say: "\"Change the background to the beach\", \"go to your home\", \"remove the background\"." },
  { id: "choose", label: "Let Atlas choose", sections: ["choose"], say: "\"You choose the outfit\", \"you choose the background\", \"why are you wearing that?\"." },
  { id: "holidays", label: "Holidays", sections: ["holidays"], say: "\"Turn off the Halloween look\", \"turn off holiday looks\"." },
  { id: "moving", label: "Moving about", sections: ["moves", "hang"], say: "\"Move more gently\", \"move more\", \"hang out on my screen\", \"stay in your corner\", \"go away for an hour\", \"come back\"." },
  { id: "extras", label: "Little extras", sections: ["helpers", "touches"], say: "\"Show two helpers\", \"do a trick\", \"turn off all the extras\"." },
];
const STATES = [["idle", "Resting"], ["listening", "Listening"], ["thinking", "Thinking"], ["speaking", "Talking"], ["approval", "Waiting for yes"], ["standby", "Asleep"]];
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const DAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];

/** The builder's part that is open (the PC's own list, view.maker.sections). */
let part = "made_start";
let view = null, tab = "face", face = "", state = "idle", busy = false, undo = null, tileRun = 0;

const option = (id) => view && view.options.find((o) => o.id === id);
/** Some options are for some faces only (the PC says which, `faces`): is it for the one on show? */
const suits = (o) => !o.faces || o.faces.includes(face);
/** A tab with nothing for this face is not offered. */
const offered = (t) => !(t.id === "make" && !(view && view.maker)) && !(t.id === "wear" && face === "made") && !(t.id === "person" && view && view.options && !view.options.some((o) => o.section === "person" && suits(o)));
const isAnimal = () => { const f = typeof THEME !== "undefined" && THEME[face]; return !!f && f.family === "critter"; };

function words(error) {
  const said = String((error && error.message) || error || "").trim();
  return !said || said.length > 400 || /[{}<>]|::|not allowed|undefined|null/i.test(said) ? "Try again in a moment, or restart Atlas Desktop." : said;
}

function tell(text, tone, back) {
  const bar = $("studio-bar");
  undo = back || null;
  bar.hidden = !text;
  bar.dataset.tone = tone || "";
  $("studio-said").textContent = text || "";
  $("studio-undo").hidden = !undo;
}

/** The preview and every other face on this computer wear it now. */
function wear(extras) {
  storeAnimal({ ...(loadAnimal() || DEFAULTS), extras });
}

async function change(body, { back = null } = {}) {
  if (busy) return;
  busy = true; lock();
  try {
    const out = await invoke("set_face_extra", { change: body });
    if (out && out.view) { view = out.view; wear(view.extras); }
    tell((out && (out.said || out.error)) || "Done.", out && out.ok === false ? "bad" : "ok", out && out.changed ? back : null);
  } catch (error) {
    tell(words(error), "bad");
  } finally {
    busy = false;
  }
  paint();
}
// (One part can change others with it - a hood takes the hair off - so in the builder Undo is the PC's own step back.)
const set = (o, value) => change({ [o.id]: value }, { back: o.id.startsWith("made") ? { made: "back" } : { [o.id]: o.value } });

function lock() {
  for (const e of document.querySelectorAll("#studio-panels [data-change]")) e.disabled = busy;
}

/* ---- the small pictures ---- */

/** Draw one tile's picture: this animal, dressed or placed as the tile says. */
function picture(canvas, look, only) {
  if (only === "place") {   // a place on its own: the face would hide it
    const g = canvas.getContext("2d"), s = (canvas.width = canvas.height = 268);
    if (look.place) globalThis.JarvisScene.place(g, look.place, s, 4, true);
    return;
  }
  const id = isAnimal() ? face : "redpanda", s = makeSurface(THEME[id], canvas, null);
  s.lookAs = look; s.seed = 3; s.ss = 1;
  const draw = () => { if (canvas.isConnected) { sizeSurface(s); drawSurface(s, 0, "idle"); } };
  // The shader builds in the background: until it has, the flat drawing shows.
  draw(); for (const ms of [250, 900, 2500, 6000]) setTimeout(draw, ms);
}

/** One after another, so opening a tab never freezes the window. */
function pictures(list) {
  const run = ++tileRun;
  const next = () => { if (run !== tileRun || !list.length) return; const [c, l, only] = list.shift(); try { picture(c, l, only); } catch { /* a blank tile still has its name */ } setTimeout(next, 30); };
  setTimeout(next, 0);
}

function tile(label, pressed, onPress, role) {
  const canvas = make("canvas"), b = make("button", { type: "button", className: "studio-tile" }, canvas, make("span", { textContent: label }));
  b.dataset.change = "";
  if (role === "switch") { b.setAttribute("role", "switch"); b.setAttribute("aria-checked", String(pressed)); b.dataset.off = String(!pressed); }
  else b.setAttribute("aria-pressed", String(pressed));
  canvas.setAttribute("aria-hidden", "true");
  b.addEventListener("click", onPress);
  return [b, canvas];
}

/** What a choice of `item` or `place` is called on THIS animal. */
function choiceLabel(o, c) {
  const own = view.own && view.own[face];
  return o.id === "item" && c.id === "own" && own ? own.label + " (only this one has it)" : c.label;
}

function tiles(o) {
  const box = make("div", { className: "studio-tiles" }), list = [], S = globalThis.JarvisScene, W = globalThis.JARVIS_WEAR;
  const id = isAnimal() ? face : "redpanda";
  for (const c of o.choices) {
    const [b, canvas] = tile(choiceLabel(o, c), o.value === c.id, () => set(o, c.id));
    b.dataset.choice = c.id;
    box.append(b);
    if (o.id === "place") list.push([canvas, { place: c.id === "home" ? S.HOME[id] : c.id === "atlas" ? view.extras.now.place === "home" ? S.HOME[id] : view.extras.now.place : c.id === "none" ? "" : c.id }, "place"]);
    else list.push([canvas, { place: "", hol: "", item: c.id === "own" ? W.own[id] : c.id === "none" || c.id === "atlas" ? "" : c.id }]);
  }
  pictures(list);
  return box;
}

/* ---- one option, one row ---- */

function row(o) {
  if (o.pics) return strip(o);
  const text = make("div", { className: "studio-words" }, make("b", { textContent: o.label, id: `fx-${o.id}-l` }));
  if (o.detail) text.append(make("small", { textContent: o.detail, id: `fx-${o.id}-d` }));
  const line = make("div", { className: "studio-row" }, text);
  line.dataset.option = o.id;
  if (o.kind === "switch") {
    const box = make("input", { type: "checkbox", className: "studio-switch", checked: o.value === true, id: `fx-${o.id}` });
    box.setAttribute("role", "switch"); box.setAttribute("aria-labelledby", `fx-${o.id}-l`);
    if (o.detail) box.setAttribute("aria-describedby", `fx-${o.id}-d`);
    box.dataset.change = "";
    box.addEventListener("change", () => set(o, box.checked));
    text.addEventListener("click", () => box.click());
    line.append(box);
  } else if (o.kind === "choice") {
    const chips = make("div", { className: "chips" });
    chips.setAttribute("role", "group"); chips.setAttribute("aria-labelledby", `fx-${o.id}-l`);
    let last = "";
    for (const c of o.choices) {
      const b = make("button", { type: "button", className: "chip", textContent: c.label });
      b.setAttribute("aria-pressed", String(o.value === c.id)); b.dataset.change = ""; b.dataset.choice = c.id;
      b.addEventListener("click", () => set(o, c.id));
      if (c.swatch) {   // a colour: shown as itself, its words for a screen reader and on hover
        b.textContent = ""; b.classList.add("studio-swatch"); b.style.background = c.swatch;
        b.setAttribute("aria-label", c.label); b.title = c.label;
        const kind = c.label.split(", ")[1] || "";
        if (kind !== last) { last = kind; chips.append(make("span", { className: "studio-break", textContent: kind[0].toUpperCase() + kind.slice(1) })); }
      }
      chips.append(b);
    }
    line.append(chips);
  } else if (o.kind === "color") line.append(color(o));
  else if (o.kind === "slider") line.append(slider(o));
  else line.append(day(o));
  return line;
}

/* ---- the builder's own kinds of row ---- */

/** One picture out of a strip of them (made/<name>.webp, one to a choice, in the PC's order). */
function pic(name, at, of) {
  const p = make("i", { className: "studio-pic" });
  p.style.backgroundImage = `url("made/${name}.webp")`;
  p.style.backgroundSize = `${of * 100}% 100%`;
  p.style.backgroundPosition = `${of > 1 ? at / (of - 1) * 100 : 0}% 0`;
  p.setAttribute("aria-hidden", "true");
  // (A page without the pictures, like the one a browser is served, shows the words alone.)
  if (!probed) { probed = new Image(); probed.onerror = () => document.documentElement.classList.add("no-pics"); probed.src = `made/${name}.webp`; }
  return p;
}
let probed = null;
function pick(label, picture, pressed, onPress, why) {
  const b = make("button", { type: "button", className: "studio-tile" }, picture, make("span", { textContent: label }));
  b.dataset.change = ""; b.setAttribute("aria-pressed", String(pressed));
  if (why) { b.dataset.off = "true"; b.title = why; b.setAttribute("aria-label", `${label}. ${why}`); }
  // One it can't have says why, in the bar where every change is told.
  b.addEventListener("click", () => (why ? tell(why, "") : onPress()));
  return b;
}
/** A choice of a part, by its picture. */
function strip(o) {
  const box = make("div", { className: "studio-tiles small" });
  box.setAttribute("role", "group"); box.setAttribute("aria-labelledby", `fx-${o.id}-l`);
  o.choices.forEach((c, i) => { const b = pick(c.label, pic(o.pics, i, o.choices.length), o.value === c.id, () => set(o, c.id), c.off); b.dataset.choice = c.id; box.append(b); });
  const out = make("div", { className: "studio-strip" }, make("b", { textContent: o.label, id: `fx-${o.id}-l` }));
  if (o.detail) out.append(make("small", { textContent: o.detail }));
  out.append(box); out.dataset.option = o.id;
  return out;
}
/** A color: the ready ones, and any other from the computer's own picker. */
function color(o) {
  const chips = make("div", { className: "chips" });
  chips.setAttribute("role", "group"); chips.setAttribute("aria-labelledby", `fx-${o.id}-l`);
  for (const c of o.choices) {
    const b = make("button", { type: "button", className: "chip studio-swatch", title: c.label });
    b.style.background = c.swatch; b.setAttribute("aria-label", c.label); b.setAttribute("aria-pressed", String(o.value === c.id));
    b.dataset.change = ""; b.dataset.choice = c.id; b.addEventListener("click", () => set(o, c.id)); chips.append(b);
  }
  const any = make("input", { type: "color", value: o.value, title: "Any color", id: `fx-${o.id}` });
  any.setAttribute("aria-label", `${o.label}: any color`); any.dataset.change = "";
  any.addEventListener("change", () => set(o, any.value.toLowerCase()));
  chips.append(any);
  return chips;
}
function slider(o) {
  const range = make("input", { type: "range", min: 0, max: 1, step: 0.02, value: o.value, id: `fx-${o.id}` });
  range.setAttribute("aria-labelledby", `fx-${o.id}-l`); range.dataset.change = "";
  range.addEventListener("change", () => set(o, Number(range.value)));
  return make("div", { className: "studio-slide" }, make("small", { textContent: o.low }), range, make("small", { textContent: o.high }));
}

/** "Build your own": everything on it comes from the PC (jarvis_face_made.py). */
function builder() {
  const m = view.maker, s = m.sections.find((x) => x.id === part) || m.sections[0], out = [];
  // (Going back a step is the PC's own, so the bar's Undo is not offered here too.)
  const act = (body) => () => change(body);
  const tools = make("div", { className: "chips studio-tools" }, button("Surprise me", act({ made: "surprise" })), button("New outfit", act({ made: "outfit" })), button("New colors", act({ made: "colors" })));
  for (const [text, what, on] of [["Back a step", "back", m.back], ["Forward", "again", m.again]]) { const b = button(text, act({ made: what })); b.disabled = !on; if (!on) delete b.dataset.change; tools.append(b); }
  if (face !== m.face) { const b = button("Use this one", act({ made: "use" })); b.classList.add("go"); tools.append(b); }
  out.push(make("h3", { textContent: m.name || "Your character" }), make("p", { textContent: m.about }), tools);
  const parts = make("div", { className: "studio-parts" });
  parts.setAttribute("role", "group"); parts.setAttribute("aria-label", "Part of the builder");
  for (const x of m.sections) { const b = make("button", { type: "button", className: "chip", textContent: x.title }); b.setAttribute("aria-pressed", String(x.id === s.id)); b.addEventListener("click", () => { part = x.id; tell(""); paint(); }); b.dataset.choice = x.id; b.dataset.change = ""; parts.append(b); }
  out.push(parts);
  if (s.detail) out.push(make("p", { textContent: s.detail }));
  if (s.id === "made_start") {
    const box = make("div", { className: "studio-tiles small" });
    m.ready.forEach((n, i) => { const b = pick(n, pic("ready", i, m.ready.length), m.name === n, act({ made_ready: n })); b.dataset.choice = n; box.append(b); });
    out.push(box, make("div", { className: "chips", style: "padding-top:12px" }, button("Start plain", act({ made: "new" }))));
  } else if (s.id === "made_saved") out.push(...saved(m));
  else {
    if (s.id === "made_color") {
      const sets = make("div", { className: "chips" });
      m.sets.forEach((q, i) => { const b = make("button", { type: "button", className: "studio-set", title: `Colors that go together, ${i + 1}` }, ...q.map((c) => { const e = make("i"); e.style.background = c; return e; }));
        b.setAttribute("aria-label", b.title); b.dataset.change = ""; b.dataset.choice = `set${i}`; b.addEventListener("click", act({ made_set: i })); sets.append(b); });
      out.push(make("b", { textContent: "Colors that go together" }), sets);
    }
    out.push(...view.options.filter((o) => o.section === s.id).map(row));
  }
  out.push(make("p", { className: "studio-say", textContent: `Or ask Atlas: ${s.say}` }));
  return out;
}
function saved(m) {
  const name = make("input", { type: "text", maxLength: 24, value: m.name, placeholder: "A name for it", id: "made-name" });
  name.setAttribute("aria-label", "Name"); name.dataset.change = "";
  const keep = button("Save", () => change({ made_save: name.value.trim() }));
  name.addEventListener("keydown", (e) => { if (e.key === "Enter") keep.click(); });
  const out = [make("div", { className: "studio-row" }, make("div", { className: "studio-words" }, make("b", { textContent: "Save this one" })), make("div", { className: "chips" }, name, keep))];
  if (!m.saved.length) out.push(make("p", { textContent: "None saved yet." }));
  for (const r of m.saved) {
    const dots = make("span", { className: "studio-set" }, ...r.colors.map((c) => { const e = make("i"); e.style.background = c; return e; }));
    const gone = button("Delete", () => { if (gone.dataset.sure) change({ made_delete: r.id }); else { gone.dataset.sure = "1"; gone.textContent = "Delete it for good?"; } });
    const line = make("div", { className: "studio-row" }, make("div", { className: "studio-words" }, make("b", { textContent: r.name }), make("small", { textContent: r.about })), dots,
      make("div", { className: "chips" }, r.open ? make("small", { textContent: "Open now" }) : button("Open", () => change({ made_open: r.id })), gone));
    line.dataset.option = r.id; out.push(line);
  }
  return out;
}

/** A month and a day, never a year. */
function day(o) {
  const box = make("div", { className: "chips" }), [m, d] = o.value ? o.value.split("-").map(Number) : [0, 0];
  const month = make("select"), date = make("select");
  month.setAttribute("aria-label", `${o.label}: month`); date.setAttribute("aria-label", `${o.label}: day`);
  month.append(make("option", { value: "0", textContent: "Month" }), ...MONTHS.map((n, i) => make("option", { value: String(i + 1), textContent: n })));
  const fill = (keep) => date.replaceChildren(make("option", { value: "0", textContent: "Day" }), ...Array.from({ length: DAYS[(+month.value || 1) - 1] }, (_, i) => make("option", { value: String(i + 1), textContent: String(i + 1), selected: i + 1 === keep })));
  month.value = String(m); fill(d);
  const send = () => { if (+month.value && +date.value) set(o, `${month.value.padStart(2, "0")}-${date.value.padStart(2, "0")}`); };
  month.addEventListener("change", () => { fill(+date.value); send(); });
  date.addEventListener("change", send);
  month.dataset.change = date.dataset.change = "";
  const clear = make("button", { type: "button", className: "chip", textContent: "Clear", hidden: !o.value });
  clear.dataset.change = ""; clear.addEventListener("click", () => set(o, ""));
  box.append(month, date, clear);
  return box;
}

function button(text, onPress) {
  const b = make("button", { type: "button", className: "chip", textContent: text });
  b.dataset.change = ""; b.addEventListener("click", onPress);
  return b;
}

/* ---- the screen ---- */

function holidays() {
  const all = option("holidays"), box = make("div", { className: "studio-tiles" }), list = [];
  for (const o of view.options.filter((q) => q.section === "holidays" && q.id !== "holidays")) {
    const id = o.id.slice(4), when = Object.keys(view.extras.coming).find((k) => view.extras.coming[k] === id);
    const date = when && all.value ? new Date(`${when}T12:00`).toLocaleDateString(undefined, { day: "numeric", month: "short" }) : "";
    const [b, canvas] = tile(o.label + (date ? ` · ${date}` : ""), o.value === true, () => set(o, !o.value), "switch");
    b.dataset.option = o.id;
    box.append(b);
    list.push([canvas, { place: "", hol: id, item: globalThis.JarvisScene.H[id].wear }]);
  }
  pictures(list);
  return [row(all), make("p", { textContent: "Press one to turn it off or on." }), box];
}

function panel(t) {
  if (!view || view.available === false) return [make("p", { textContent: (view && view.why) || "Asking your PC…" })];
  if (t.id === "make") return builder();
  const out = [], section = (id) => view.sections.find((s) => s.id === id);
  if (t.tiles) {
    if (!isAnimal()) out.push(make("p", { textContent: "Only the animals, the robot and the characters can wear things and have places. This is how it looks on the red panda; pick one of them under Face to use it." }));
    out.push(tiles(option(t.tiles)), ...(t.also || []).map((id) => row(option(id))));
  } else if (t.id === "holidays") {
    out.push(make("p", { textContent: section("holidays").detail }), ...holidays());
  } else for (const id of t.sections) {
    const s = section(id);
    out.push(make("h3", { textContent: s.title }), make("p", { textContent: s.detail }), ...view.options.filter((o) => o.section === id && suits(o)).map(row));
    if (id === "hang") {
      const away = view.extras.away_until * 1000 > Date.now();
      out.push(make("div", { className: "chips", style: "padding-top:12px" }, away ? button("Come back", () => change({ away_minutes: 0 })) : button("Go away for an hour", () => change({ away_minutes: 60 }))));
    }
  }
  if (t.id === "extras") {
    out.push(make("h3", { textContent: "All of it" }), make("p", { textContent: "Your birthday is kept either way." }),
      make("div", { className: "chips" }, button("Just the face, no extras", () => change({ reset: "plain" })), button("Back to how it came", () => change({ reset: "default" }))));
  }
  if (t.say) out.push(make("p", { className: "studio-say", textContent: `Or ask Atlas: ${t.say}` }));
  return out;
}

function paint() {
  const now = view && view.extras && view.extras.now, held = document.activeElement && document.activeElement.closest("#studio-panels [data-change]");
  const where = held && [held.closest("[data-option]")?.dataset.option, held.dataset.choice, held.id];
  const theme = typeof THEME !== "undefined" && THEME[tab === "make" ? "made" : face];
  $("studio-name").textContent = theme ? (theme.id === "made" && view && view.maker && view.maker.name) || theme.name : "";
  const why = $("studio-why");
  if (now && now.holiday && isAnimal()) why.textContent = `Dressed up for ${option("hol_" + now.holiday).label}.`;
  else why.textContent = now && now.why && isAnimal() ? now.why[0].toUpperCase() + now.why.slice(1) + "." : "";
  const ask = now && now.ask;
  $("studio-ask").hidden = !ask;
  if (ask) $("studio-question").textContent = ask.question;
  if (!offered(TABS.find((t) => t.id === tab))) tab = "face";
  for (const t of TABS) {
    const on = t.id === tab, b = $(`studio-tab-${t.id}`);
    b.hidden = !offered(t);
    b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1;
    $(`studio-${t.id}`).hidden = !on;
  }
  const t = TABS.find((q) => q.id === tab);
  if (t.id !== "face") $(`studio-${tab}`).replaceChildren(...panel(t)); else tileRun++;
  // The control just used was drawn again: the keyboard stays on it.
  if (where) {
    const box = $(`studio-${tab}`), scope = (where[0] && box.querySelector(`[data-option="${where[0]}"]`)) || box;
    const again = (where[2] && $(where[2])) || (where[1] && scope.querySelector(`[data-choice="${where[1]}"]`)) || (scope !== box && scope.matches("[data-change]") && scope);
    if (again) again.focus({ preventScroll: true });
  }
  for (const b of $("studio-states").children) b.setAttribute("aria-pressed", String(b.dataset.state === state));
  if (posted !== seen()) post();
}

function open(id) { tab = id; paint(); }

/** The face in the preview: the one worn, or the one being built while the builder is open. */
const seen = () => (tab === "make" ? "made" : face);
let posted = "";
/** What the preview frame is told: the face on show and the state picked. */
function post() {
  posted = seen();
  const f = $("studio-preview");
  if (f.contentWindow) f.contentWindow.postMessage({ type: "jarvis-hud-face", state, appearance: seen() ? { face: seen(), bindings: currentDocument().bindings } : undefined }, "/");
}

async function load() {
  if (!invoke) return;
  try { view = await invoke("get_face_extras"); if (view.extras) wear(view.extras); }
  catch (error) { view = { available: false, why: words(error) }; }
  paint();
}

/** faces.html says which face is worn (its own "Use this face" and Undo). */
export function wornFace(id) {
  if (!id || id === face) return;
  face = id; post(); paint();
}

export function start() {
  const tabs = $("studio-tabs");
  for (const t of TABS) {
    const b = make("button", { type: "button", id: `studio-tab-${t.id}`, textContent: t.label });
    b.setAttribute("role", "tab"); b.setAttribute("aria-controls", `studio-${t.id}`);
    b.addEventListener("click", () => open(t.id));
    tabs.append(b);
    const box = $(`studio-${t.id}`) || $("studio-panels").appendChild(make("div", { id: `studio-${t.id}`, className: "studio-panel" }));
    box.setAttribute("role", "tabpanel"); box.setAttribute("aria-labelledby", b.id);
  }
  tabs.addEventListener("keydown", (e) => {
    const shown = TABS.filter(offered), step = { ArrowRight: 1, ArrowLeft: -1 }[e.key], n = shown.length;
    const i = e.key === "Home" ? 0 : e.key === "End" ? n - 1 : step ? (shown.findIndex((t) => t.id === tab) + step + n) % n : -1;
    if (i < 0) return;
    e.preventDefault(); open(shown[i].id); $(`studio-tab-${tab}`).focus();
  });
  for (const [id, label] of STATES) {
    const b = make("button", { type: "button", className: "chip", textContent: label });
    b.dataset.state = id; b.addEventListener("click", () => { state = id; post(); paint(); });
    $("studio-states").append(b);
  }
  // Set here, not in the HTML: a display frame is this same page, and an
  // iframe in the markup would load a preview inside every preview.
  $("studio-preview").addEventListener("load", post);
  $("studio-preview").src = "faces.html?mode=display&feed=parent";
  $("studio-trick").addEventListener("click", () => { state = "idle"; post(); change({ trick: true }); });
  $("studio-yes").addEventListener("click", () => change({ answer: true }));
  $("studio-no").addEventListener("click", () => change({ answer: false }));
  $("studio-undo").addEventListener("click", () => { const b = undo; if (b) change(b); });
  // A change made on the phone or by asking reaches this window as the shared
  // copy every open window keeps; and whenever it is looked at again.
  window.addEventListener("storage", (e) => { if (!busy && e.key === "jarvis.animal.v1") load(); });
  document.addEventListener("visibilitychange", () => { if (!document.hidden && !busy) load(); });
  paint(); load();
}
