/**
 * The Reader window (reader.html): its own copy of a text, read aloud in the
 * PC's voice with the sentence highlighted and kept in view. Nothing here is
 * saved but the place (a hash of the text and a sentence number) and two
 * switches; the words are held in this window only. The logic without a DOM
 * is in reader-core.js.
 */
import {
  noteText, passageAround, placeFor, placeKey, rememberPlace, sentences, tooLong,
} from "./reader-core.js";
import { fileNote, loadTargets, noTargetsLine, targetName } from "./note-capture.js";

const THEMES = ["deep-space", "paper", "high-contrast"];
const $ = (id) => document.getElementById(id);
const store = {
  get(key, fallback) {
    try {
      const got = localStorage.getItem(key);
      return got === null ? fallback : JSON.parse(got);
    } catch {
      return fallback;
    }
  },
  set(key, value) {
    try {
      localStorage.setItem(key, JSON.stringify(value));
    } catch {
      /* cleared or full: the choice lasts until the window closes */
    }
  },
};
try {
  const theme = localStorage.getItem("jarvis.theme");
  if (THEMES.includes(theme)) document.documentElement.setAttribute("data-theme", theme);
} catch {
  /* the default theme is right */
}

async function invoke(command, args) {
  const bridge = window.__TAURI__ && window.__TAURI__.core && window.__TAURI__.core.invoke;
  if (!bridge) throw new Error("This window only works inside the Atlas program.");
  try {
    return await bridge(command, args);
  } catch (e) {
    throw new Error(String((e && e.message) || e));
  }
}

const state = {
  text: "", key: "", pieces: [], index: 0, playing: false, turn: 0,
  following: true, resumeAfter: false,
};
const sound = new Audio();
const clips = new Map(); // sentence number -> promise of a data URI
const spans = [];

function say(text, bad = false) {
  $("rd-said").textContent = text;
  $("rd-said").classList.toggle("bad", bad);
}

/* -- the text ------------------------------------------------------------- */

function load(text) {
  const long = tooLong(text);
  if (long) return say(long, true);
  const pieces = sentences(text);
  if (!pieces.length) return say("There is nothing to read yet.", true);
  halt();
  clips.clear();
  state.text = text;
  state.key = placeKey(text);
  state.pieces = pieces;
  state.index = placeFor(store.get("jarvis.reader.places", []), state.key, pieces.length);
  state.following = true;
  draw();
  $("rd-input").hidden = true;
  $("rd-reading").hidden = false;
  $("rd-edit").hidden = false;
  mark();
  say(state.index ? "Carrying on where you left off." : "");
  return undefined;
}

function draw() {
  const view = $("rd-view");
  const parts = [];
  spans.length = 0;
  let at = 0;
  state.pieces.forEach((piece, i) => {
    if (piece.from > at) parts.push(state.text.slice(at, piece.from));
    const span = document.createElement("span");
    span.className = "rd-s";
    span.textContent = piece.text;
    span.tabIndex = 0;
    span.addEventListener("click", () => jump(i, true));
    span.addEventListener("keydown", (e) => {
      if (e.key === "Enter") jump(i, true);
    });
    spans.push(span);
    parts.push(span);
    at = piece.to;
  });
  parts.push(state.text.slice(at));
  view.replaceChildren(...parts);
}

function mark() {
  for (const s of document.querySelectorAll(".rd-s.now")) s.classList.remove("now");
  const span = spans[state.index];
  if (!span) return;
  span.classList.add("now");
  if (state.following) {
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    span.scrollIntoView({ block: "center", behavior: still ? "auto" : "smooth" });
  }
  $("rd-follow").hidden = state.following;
  store.set("jarvis.reader.places",
    rememberPlace(store.get("jarvis.reader.places", []), state.key, state.index));
}

/** The owner scrolled away: stop dragging the page back. */
for (const kind of ["wheel", "touchmove", "pointerdown"]) {
  $("rd-view").addEventListener(kind, (e) => {
    if (kind === "pointerdown" && e.target !== $("rd-view")) return; // only the scroll bar
    if (!state.playing) return;
    state.following = false;
    $("rd-follow").hidden = false;
  }, { passive: true });
}

/* -- the voice ------------------------------------------------------------ */

function clip(i) {
  if (!clips.has(i)) {
    const made = invoke("speak_reply", { text: state.pieces[i].text });
    made.catch(() => clips.delete(i));
    clips.set(i, made);
  }
  return clips.get(i);
}

function playUri(uri, turn) {
  return new Promise((done) => {
    sound.onended = () => done(true);
    sound.onerror = () => done(false);
    sound.src = uri;
    sound.defaultPlaybackRate = Number($("rd-speed").value);
    sound.playbackRate = sound.defaultPlaybackRate;
    sound.play().catch(() => done(turn !== state.turn));
  });
}

async function run() {
  const turn = ++state.turn;
  state.playing = true;
  paint();
  while (state.index < state.pieces.length) {
    mark();
    let uri;
    try {
      const made = clip(state.index);
      if (state.index + 1 < state.pieces.length) clip(state.index + 1).catch(() => null);
      uri = await made;
    } catch (error) {
      if (turn !== state.turn) return;
      halt();
      say(error.message || "Atlas's voice could not read this aloud.", true);
      return;
    }
    if (turn !== state.turn) return;
    const ok = await playUri(uri, turn);
    if (turn !== state.turn) return;
    if (!ok) {
      halt();
      say("That sound could not be played.", true);
      return;
    }
    clips.delete(state.index - 1);
    state.index += 1;
  }
  state.index = 0;
  halt();
  mark();
  say("Read to the end.");
}

/** Pause, keeping the place. */
function halt() {
  state.turn += 1;
  state.playing = false;
  sound.onended = null;
  sound.onerror = null;
  sound.pause();
  paint();
}

function paint() {
  $("rd-play").textContent = state.playing ? "Pause" : "Play";
  $("rd-tools").hidden = !($("rd-interactive").checked && state.pieces.length);
}

function jump(i, play = state.playing) {
  halt();
  state.index = Math.max(0, Math.min(i, state.pieces.length - 1));
  state.following = true;
  mark();
  if (play) run();
}

// Stop everything, and the app lock, silence the Reader (lock.rs, commands.rs).
window.__readerStop = halt;
document.addEventListener("visibilitychange", () => {
  if (document.hidden && state.playing) halt();
});

/* -- note this, ask about this -------------------------------------------- */

let boxFor = "";

async function openBox(kind) {
  state.resumeAfter = state.playing;
  halt();
  boxFor = kind;
  $("rd-box").hidden = false;
  $("rd-carry-on").hidden = true;
  $("rd-box-send").hidden = false;
  $("rd-box-text").value = "";
  $("rd-box-label").textContent = kind === "note"
    ? "Your own words (optional). The sentence is quoted above them."
    : "What do you want to ask about this?";
  $("rd-box-send").textContent = kind === "note" ? "File the note" : "Ask";
  $("rd-target").hidden = true;
  $("rd-box-text").focus();
  if (kind !== "note") return;
  const found = await loadTargets(invoke);
  if (boxFor !== "note") return;
  if (!found.known || !found.targets.length) {
    say(noTargetsLine(found), true);
    $("rd-box-send").hidden = true;
    return;
  }
  $("rd-target").replaceChildren(...found.targets.map((t) => {
    const o = document.createElement("option");
    o.value = t;
    o.textContent = targetName(t);
    return o;
  }));
  $("rd-target").hidden = false;
}

function closeBox(resume) {
  $("rd-box").hidden = true;
  boxFor = "";
  if (resume && state.resumeAfter) run();
}

async function sendBox() {
  const words = $("rd-box-text").value.trim();
  const sentence = state.pieces[state.index].text;
  if (boxFor === "note") {
    const target = $("rd-target").value;
    closeBox(true);
    await fileNote(invoke, target, noteText(sentence, words), (got) => say(got.text, got.tone === "bad"));
    return;
  }
  if (!words) return say("Type your question first.", true);
  try {
    await invoke("reader_ask", { question: words, passage: passageAround(state.pieces, state.index) });
  } catch (error) {
    return say(error.message, true);
  }
  $("rd-box-send").hidden = true;
  $("rd-carry-on").hidden = false;
  say("Asked. The answer is in the Atlas bar.");
  return undefined;
}

/* -- screen --------------------------------------------------------------- */

const SCREEN_ON = "jarvis.reader.screen";
function paintScreen() {
  const on = store.get(SCREEN_ON, false) === true;
  $("rd-screen-on").checked = on;
  $("rd-screen").hidden = !on;
}

// On takes a second press under the words saying what it can read; off is at once.
$("rd-screen-on").addEventListener("change", () => {
  $("rd-screen-warn").hidden = !$("rd-screen-on").checked;
  if (!$("rd-screen-on").checked) store.set(SCREEN_ON, false);
  $("rd-screen").hidden = store.get(SCREEN_ON, false) !== true;
});
for (const [id, yes] of [["rd-screen-yes", true], ["rd-screen-no", false]]) {
  $(id).addEventListener("click", () => {
    store.set(SCREEN_ON, yes);
    $("rd-screen-warn").hidden = true;
    paintScreen();
  });
}

$("rd-screen").addEventListener("click", async () => {
  $("rd-screen").disabled = true;
  say("Looking at the window you were using...");
  try {
    const got = await invoke("reader_screen_text");
    $("rd-text").value = got.text;
    load(got.text);
    say(got.note || "");
  } catch (error) {
    say(error.message, true);
  }
  $("rd-screen").disabled = false;
});

/* -- buttons -------------------------------------------------------------- */

$("rd-load").addEventListener("click", () => load($("rd-text").value));
$("rd-paste").addEventListener("click", async () => {
  try {
    $("rd-text").value = await navigator.clipboard.readText();
  } catch {
    say("The clipboard could not be read. Press Ctrl+V in the box instead.", true);
  }
});
$("rd-file").addEventListener("change", async () => {
  const file = $("rd-file").files[0];
  $("rd-file").value = "";
  if (!file) return;
  if (file.size > 1000000) return say("That file is too big for the Reader. Split it and open a part.", true);
  $("rd-text").value = await file.text();
  return load($("rd-text").value);
});
$("rd-edit").addEventListener("click", () => {
  halt();
  closeBox(false);
  $("rd-input").hidden = false;
  $("rd-reading").hidden = true;
  $("rd-edit").hidden = true;
  say("");
});
$("rd-play").addEventListener("click", () => (state.playing ? halt() : run()));
$("rd-prev").addEventListener("click", () => jump(state.index - 1));
$("rd-next").addEventListener("click", () => jump(state.index + 1));
$("rd-stop").addEventListener("click", () => jump(0, false));
$("rd-speed").addEventListener("change", () => {
  sound.playbackRate = Number($("rd-speed").value);
  store.set("jarvis.reader.speed", $("rd-speed").value);
});
$("rd-back-voice").addEventListener("click", () => {
  state.following = true;
  mark();
});
$("rd-from-here").addEventListener("click", () => {
  const view = $("rd-view").getBoundingClientRect();
  const i = spans.findIndex((s) => s.getBoundingClientRect().bottom > view.top + 4);
  if (i >= 0) jump(i, true);
});
$("rd-interactive").addEventListener("change", () => {
  store.set("jarvis.reader.interactive", $("rd-interactive").checked);
  if (!$("rd-interactive").checked) closeBox(false);
  paint();
});
$("rd-note").addEventListener("click", () => openBox("note"));
$("rd-ask").addEventListener("click", () => openBox("ask"));
$("rd-box-send").addEventListener("click", sendBox);
$("rd-box-cancel").addEventListener("click", () => closeBox(true));
$("rd-carry-on").addEventListener("click", () => closeBox(true));

$("rd-interactive").checked = store.get("jarvis.reader.interactive", false) === true;
$("rd-speed").value = String(store.get("jarvis.reader.speed", "1"));
paintScreen();
paint();
