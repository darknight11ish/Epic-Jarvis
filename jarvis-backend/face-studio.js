/**
 * The Face studio: the Faces window's screen (the owner, 2026-12-22: "a
 * reworked easy to navigate UI screen on both"; "make sure I can change any
 * settings, remove any extra details, and more both through chat with atlas
 * and in settings for all of these additions").
 *
 * One live picture of the face stays beside four tabs: Face; Look (Wear,
 * Place, Holidays); Orb and skin (only where there is an orb or a skin tone);
 * More (Let Atlas choose, Music - characters only - Moving about, Little
 * extras). Every option, word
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
import { relayFaceMusic } from "./face-music.js";

const TAURI = globalThis.__TAURI__;
const invoke = TAURI && TAURI.core && TAURI.core.invoke;
const $ = (id) => document.getElementById(id);
const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };

/** The four tabs across the top (the owner, 2026-12-24). The phone's GROUPS. */
const GROUPS = [["face", "Face"], ["look", "Look"], ["person", "Orb and skin"], ["more", "More"]];
/** One screenful each -> the PC's sections (and single options) it shows. `group` is the
 *  tab it sits under; a tab with more than one shows a second row to pick between them. */
const TABS = [
  { id: "face", label: "Face", group: "face" },
  { id: "wear", label: "Wear", tiles: "item", say: "\"Put on a beanie\", \"take off the hat\", \"wear your own thing\".", group: "look" },
  { id: "place", label: "Place", tiles: "place", also: ["place_moves"], say: "\"Change the background to the beach\", \"go to your home\", \"remove the background\".", group: "look" },
  { id: "holidays", label: "Holidays", sections: ["holidays"], say: "\"Turn off the Halloween look\", \"turn off holiday looks\".", group: "look" },
  { id: "person", label: "Orb and skin", sections: ["person"], say: "\"Hold your orb\", \"put the orb away\", \"make your skin darker\", \"change the steward's skin tone to deep warm\".", group: "person" },
  { id: "choose", label: "Let Atlas choose", sections: ["day", "choose"], say: "\"Follow the weather\", \"stop following the weather\", \"you choose the outfit\", \"you choose the background\", \"why are you wearing that?\".", group: "more" },
  { id: "music", label: "Music", sections: ["music"], say: "\"Stop dancing to my music\", \"just tap your foot\", \"play along with the song\", \"you're dancing too early\".", group: "more" },
  { id: "moving", label: "Moving about", sections: ["moves", "hang"], say: "\"Move more gently\", \"move more\", \"hang out on my screen\", \"stay in your corner\", \"go away for an hour\", \"come back\".", group: "more" },
  { id: "extras", label: "Little extras", sections: ["helpers", "touches"], say: "\"Show two helpers\", \"do a trick\", \"turn off all the extras\".", group: "more" },
  { id: "emoji", label: "Emojis", sections: ["emoji"], say: "\"Turn off emojis\", \"use more emojis\", \"stop marking my messages\", \"ignore my reactions\".", group: "more" },
];
const STATES = [["idle", "Resting"], ["listening", "Listening"], ["thinking", "Thinking"], ["speaking", "Talking"], ["approval", "Waiting for yes"], ["standby", "Asleep"]];
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const DAYS = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];

let view = null, tab = "face", face = "", state = "idle", busy = false, undo = null, tileRun = 0;

const option = (id) => view && view.options.find((o) => o.id === id);
/** Some options are for some faces only (the PC says which, `faces`): is it for the one on show? */
const suits = (o) => !o.faces || o.faces.includes(face);
/** A tab with nothing for this face is not offered. */
const offered = (t) => !((t.id === "person" || t.id === "music") && view && view.options && !view.options.some((o) => o.section === t.id && suits(o)));
/** "Orb and skin" only where there is skin to pick: an animal, or a character that is not a person, has the orb alone. */
const noSkin = (t) => t.id === "person" && !!(view && view.options) && !view.options.some((o) => o.id.startsWith("skin_") && suits(o));
const ORB_SAY = "\"Put the orb away\", \"hold your orb\".";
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
const set = (o, value) => change({ [o.id]: value }, { back: { [o.id]: o.value } });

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
  // A first build can take far longer than a few seconds, and a picture drawn
  // only while it is under way would stay flat for good: keep looking.
  draw(); for (const ms of [250, 900, 2500, 6000, 12000, 25000, 45000, 90000]) setTimeout(draw, ms);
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

/* ---- skin, in two steps ---- */

/** Ids are "5w": shade 5 of 10, then warm, neutral or cool. The ten shades are shown in the
 *  picked one's undertone (neutral for "Their own"); the second step only once one is picked. */
function skinSteps(choices, value) {
  const parts = (id) => /^(\d+)([wnc])$/.exec(id), now = parts(value);
  const shades = choices.filter((c) => (parts(c.id) || [])[2] === (now ? now[2] : "n")).sort((a, b) => parts(a.id)[1] - parts(b.id)[1])
    .map((c) => ({ ...c, label: c.label.split(", ")[0], key: `shade-${parts(c.id)[1]}`, on: !!now && parts(c.id)[1] === now[1] }));
  const tones = now ? choices.filter((c) => (parts(c.id) || [])[1] === now[1])
    .map((c) => { const t = c.label.split(", ")[1]; return { id: c.id, label: t[0].toUpperCase() + t.slice(1), key: `tone-${parts(c.id)[2]}`, on: c.id === value }; }) : [];
  return { shades, tones };
}

/* ---- one option, one row ---- */

function row(o) {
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
    const chip = (c) => {
      const b = make("button", { type: "button", className: "chip", textContent: c.label });
      b.setAttribute("aria-pressed", String(c.on ?? o.value === c.id)); b.dataset.change = ""; b.dataset.choice = c.key || c.id;
      b.addEventListener("click", () => set(o, c.id));
      if (c.swatch) {   // a colour: shown as itself, its words for a screen reader and on hover
        b.textContent = ""; b.classList.add("studio-swatch"); b.style.background = c.swatch;
        b.setAttribute("aria-label", c.label); b.title = c.label;
      }
      return b;
    };
    const step = (words) => make("span", { className: "studio-break", textContent: words });
    chips.append(...o.choices.filter((c) => !c.swatch).map(chip));
    if (o.choices.some((c) => c.swatch)) {   // skin: the shade, then warm, neutral or cool
      const { shades, tones } = skinSteps(o.choices, o.value);
      chips.append(step("Shade, light to deep"), ...shades.map(chip));
      if (tones.length) chips.append(step("Then warm, neutral or cool"), ...tones.map(({ swatch, ...c }) => chip(c)));
    }
    line.append(chips);
  } else line.append(day(o));
  return line;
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
  const out = [], section = (id) => view.sections.find((s) => s.id === id);
  if (t.tiles) {
    if (!isAnimal()) out.push(make("p", { textContent: "Only the animals, the robot and the characters can wear things and have places. This is how it looks on the red panda; pick one of them under Face to use it." }));
    out.push(tiles(option(t.tiles)), ...(t.also || []).map((id) => row(option(id))));
  } else if (t.id === "holidays") {
    if (!isAnimal()) out.push(make("p", { textContent: "Only the animals, the robot and the characters dress up. These pictures are the red panda." }));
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
  if (t.say) out.push(make("p", { className: "studio-say", textContent: `Or ask Atlas: ${noSkin(t) ? ORB_SAY : t.say}` }));
  return out;
}

function paint() {
  const now = view && view.extras && view.extras.now, held = document.activeElement && document.activeElement.closest("#studio-panels [data-change]");
  const where = held && [held.closest("[data-option]")?.dataset.option, held.dataset.choice, held.id];
  const theme = typeof THEME !== "undefined" && THEME[face];
  $("studio-name").textContent = theme ? theme.name : "";
  const why = $("studio-why");
  if (now && now.holiday && isAnimal()) why.textContent = `Dressed up for ${option("hol_" + now.holiday).label}.`;
  else why.textContent = now && now.why && isAnimal() ? now.why[0].toUpperCase() + now.why.slice(1) + "." : "";
  const ask = now && now.ask;
  $("studio-ask").hidden = !ask;
  if (ask) $("studio-question").textContent = ask.question;
  if (!offered(TABS.find((t) => t.id === tab))) tab = "face";
  const here = TABS.find((q) => q.id === tab).group, pick = (b, on) => { b.setAttribute("aria-selected", String(on)); b.tabIndex = on ? 0 : -1; };
  for (const [id, label] of GROUPS) {
    const b = $(`studio-tab-${id}`), parts = under(id);
    b.hidden = !parts.length;
    b.textContent = parts.length && noSkin(parts[0]) ? "Orb" : label;
    pick(b, id === here);
  }
  $("studio-parts").hidden = under(here).length < 2;
  $("studio-parts").setAttribute("aria-label", GROUPS.find(([id]) => id === here)[1]);
  for (const t of TABS) {
    const part = $(`studio-part-${t.id}`);
    if (part) { part.hidden = t.group !== here || !offered(t); pick(part, t.id === tab); }
    $(`studio-${t.id}`).hidden = t.id !== tab;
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
}

/** The screenfuls under one of the four tabs that have something for this face. */
const under = (group) => TABS.filter((t) => t.group === group && offered(t));

function open(id) { tab = id; paint(); }

/** What the preview frame is told: the face on show and the state picked. */
function post() {
  const f = $("studio-preview");
  // atOnce: the picture is the face named beside it, with no goodbye from the old one first.
  if (f.contentWindow) f.contentWindow.postMessage({ type: "jarvis-hud-face", state, atOnce: true, appearance: face ? { face, bindings: currentDocument().bindings } : undefined }, "/");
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
  const tabs = $("studio-tabs"), parts = make("div", { id: "studio-parts", className: "studio-tabs studio-parts" });
  tabs.after(parts);
  parts.setAttribute("role", "tablist");
  const tabButton = (row, id, label, show) => {
    const b = make("button", { type: "button", id, textContent: label });
    b.setAttribute("role", "tab"); b.addEventListener("click", show); row.append(b);
    return b;
  };
  for (const [id, label] of GROUPS) {
    const mine = TABS.filter((t) => t.group === id);
    const b = tabButton(tabs, `studio-tab-${id}`, label, () => { if (TABS.find((t) => t.id === tab).group !== id) open(under(id)[0].id); });
    b.setAttribute("aria-controls", mine.length > 1 ? "studio-panels" : `studio-${mine[0].id}`);
    for (const t of mine) {
      const own = mine.length > 1 ? tabButton(parts, `studio-part-${t.id}`, t.label, () => open(t.id)) : b;
      own.setAttribute("aria-controls", `studio-${t.id}`);
      const box = $(`studio-${t.id}`) || $("studio-panels").appendChild(make("div", { id: `studio-${t.id}`, className: "studio-panel" }));
      box.setAttribute("role", "tabpanel"); box.setAttribute("aria-labelledby", own.id);
    }
  }
  // The arrow keys, Home and End, along either row.
  const keys = (row, ids, current, go) => row.addEventListener("keydown", (e) => {
    const shown = ids(), step = { ArrowRight: 1, ArrowLeft: -1 }[e.key], n = shown.length;
    const i = e.key === "Home" ? 0 : e.key === "End" ? n - 1 : step ? (shown.indexOf(current()) + step + n) % n : -1;
    if (i < 0) return;
    e.preventDefault(); go(shown[i]);
  });
  const group = () => TABS.find((t) => t.id === tab).group;
  keys(tabs, () => GROUPS.map(([id]) => id).filter((id) => under(id).length), group, (id) => { open(under(id)[0].id); $(`studio-tab-${id}`).focus(); });
  keys(parts, () => under(group()).map((t) => t.id), () => tab, (id) => { open(id); $(`studio-part-${id}`).focus(); });
  for (const [id, label] of STATES) {
    const b = make("button", { type: "button", className: "chip", textContent: label });
    b.dataset.state = id; b.addEventListener("click", () => { state = id; post(); paint(); });
    $("studio-states").append(b);
  }
  // Set here, not in the HTML: a display frame is this same page, and an
  // iframe in the markup would load a preview inside every preview.
  $("studio-preview").addEventListener("load", post);
  relayFaceMusic($("studio-preview"), invoke);   // the preview dances too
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
