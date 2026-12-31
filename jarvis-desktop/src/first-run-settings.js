/**
 * Settings -> "Set up Atlas": the handful of choices that actually matter on
 * the first run, in one card, in the order a person would make them.
 *
 * The owner's approved option 8A (2026-10-06): "a first-run setup page: the
 * important settings in one place, in plain words, each raising its card
 * where the rule requires."
 *
 * WHAT THIS FILE DOES NOT DO
 *
 * It invents no setting and writes none by hand. Every control for a SETTING
 * calls a Rust command that already existed, and all five choices already live
 * elsewhere in this same window:
 *
 *   what this PC can run (read only)  -> get_hardware
 *     (the read the Hardware and models card makes; added 2026-12-08, it
 *     points at that card and sets nothing)
 *   which card runs your everyday chat -> get_second_card / set_chat_card
 *     (the same pair the "Everyday chat runs on" radios use; pinning raises
 *     the chat_card_pin card and is held while the event stream is stale)
 *   start Atlas for you              -> supervisor_status / set_supervision
 *     (the same pair the "Starting Atlas for you" switch uses)
 *   let your phone reach this PC      -> get_api_settings / set_api_settings
 *     (the same pair the Connection card's save button uses)
 *   read aloud                        -> get_voice_status / set_voice_setting
 *     ("memory" -> memory_aloud; `voice_training.rs` raises the voice card)
 *   where to find help                -> the existing cards, by navigation
 *     only (the jump list's own behaviour, from a button - no command)
 *
 * THE ONE THING IT DOES NOT OFFER, AND SAYS SO
 *
 * "Which model Atlas uses" has no setting on the desktop at all: the model
 * list lives in the Brain window's Model view (`brain_model`, brain.rs), and
 * the everyday model is `jarvis-primary` from the backend's own Modelfile.
 * Rather than build a second model picker here - which is the thing the
 * owner's brief forbids - the card's first row says where the model is chosen,
 * and offers the one model-shaped setting Settings really has: which graphics
 * card runs it.
 *
 * So a setting is never written directly: `set_chat_card` and
 * `set_voice_setting` call the backend, which raises the card, and
 * `set_supervision`/`set_api_settings` are the two privileged commands this
 * window already holds. Rule 4 - the app never auto-approves anything - holds
 * here exactly as it does on the cards' own pages.
 *
 * WHY A CARD AND NOT A WINDOW
 *
 * `onboarding.html` already exists: five static screens that TEACH what
 * Atlas is, with no controls. `docs/CUTTING-EDGE-2026-09-26-round2-experience.md`
 * section 5 designed a first-run CHECKLIST with "Fix" buttons and did not
 * build it. This card is that idea, cut down to the five things the owner
 * chose, and it lives in the settings window because that is where all five
 * settings already live and where the ACL already grants them - so no second
 * page, no second window and no new Tauri command.
 *
 * THE ONE COMMAND THAT DID COME LATER, AND WHY IT IS NOT A CONTRADICTION
 *
 * The owner asked on 2026-10-10 for the intro to be replayable if it was
 * skipped by accident. Re-opening a window is not one of the five settings,
 * and no command that already existed opens that window, so
 * `replay_onboarding` is genuinely new: one command, Settings only,
 * `onboarding-replay` in `surfaces.toml`. It carries no setting and writes
 * nothing at all - not even the marker - so the paragraph above still holds
 * where it was written: this card gathers the five settings and invents none.
 * The button lives in `settings.html`, OUTSIDE the checklist rows, because
 * those rows are hidden once the card is marked done, which is the exact
 * state the owner is in when he wants the intro back.
 *
 * HOW "SEEN" IS RECORDED
 *
 * `commands.rs`'s ONBOARDING_VERSION is the pattern this follows: a version
 * number, so a later, better card can be shown once more to someone who
 * already closed this one - never a plain yes/no (the old `onboarding_seen`
 * boolean could not tell an old walkthrough from a new one, which is exactly
 * why commands.rs replaced it). It is in localStorage because this page must
 * be able to read it in a plain browser too, and because the settings window
 * already keeps its other key there (`jarvis.settings.place`). A browser that
 * cannot store it shows the card, never hides it.
 *
 * @module first-run-settings
 */

import { revealAdvanced } from "./settings-more.js";
import { currentLink, linkWords } from "./jarvis-link.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const $ = (id) => document.getElementById(id);

async function invoke(command, args = {}) {
  if (!IS_TAURI) throw new Error("no desktop backend");
  return TAURI.core.invoke(command, args);
}

/**
 * The card's line at the top: what the link is doing, in the words every
 * window uses - or "" when this is not the app at all.
 *
 * The second case is a plain browser (the preview the tests and
 * `docs/ease-audit-2026-09-27/setup.md` render the pages in), where
 * `jarvis-link.js`'s state is its own untouched default and there is no Rust
 * to ask. Saying "Linked" there would be a claim about a connection that does
 * not exist, so the card goes quiet instead.
 */
function linkLine() {
  try {
    return IS_TAURI ? linkWords(currentLink()).text : "";
  } catch {
    return "";
  }
}

/**
 * Raise this by one when the card changes in a way the owner should see
 * again; everyone then meets it once more. The same idea, and the same
 * reason, as `commands.rs`'s ONBOARDING_VERSION.
 */
const SETUP_VERSION = 1;

/** Where "this card has been finished or skipped" is kept. */
const SETUP_SEEN_KEY = "jarvis.setup.seen";

/** The memory setting's two ids, from `voice-training.js`'s own MEMORY table. */
const READ_ALOUD = "memory_aloud";
const KEEP_ON_SCREEN = "memory_on_screen";

/** The words for "the card is waiting on you", shared with the other panels. */
const WAITING = "Waiting for your approval — approve it in the Atlas bar, on the widget, or on your phone's Home screen.";

/**
 * What the read-aloud row says once the move went through. Turning it on is
 * the looser choice, so the PC raises one approval card and NOTHING has
 * changed yet - a page that said "Read aloud" there would be claiming a
 * change that has not been approved (rule 4). Turning it off is immediate.
 */
const READ_ALOUD_WAITING =
  "Waiting for your approval — approve it in the Atlas bar, on the widget, or on your phone's Home screen. Nothing changes until you approve it.";

const READ_ALOUD_DONE = "Read aloud. If a card is waiting, nothing changes until you approve it.";
/** The row's own one-line reminder while nothing is waiting. */
const READ_ALOUD_HINT =
  "Turning this on is the looser choice, so it raises one approval card; turning it off is immediate.";

const dom = {
  section: $("first-run"),
  plain: $("fr-body-plain"),
  full: $("fr-body-full"),
  state: $("fr-state"),
  status: $("fr-status"),
  rows: $("fr-rows"),
  done: $("fr-done"),
  again: $("fr-again"),
  againLine: $("fr-again-line"),
  intro: $("fr-intro"),
  introStatus: $("fr-intro-status"),
};

/* ── A very small DOM helper, the shape every panel here uses ─────────────── */

function node(tag, className, text) {
  const n = document.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined && text !== null) n.textContent = String(text);
  return n;
}

function button(text, onClick, { ghost = false, id } = {}) {
  const b = node("button", ghost ? "btn ghost small" : "btn small", text);
  b.type = "button";
  if (id) b.id = id;
  b.addEventListener("click", onClick);
  return b;
}

/** One row: a heading, one plain sentence, the controls, and its own status. */
function row(title, what, controls) {
  const box = node("div", "fr-row");
  box.append(node("h3", "subhead", title));
  box.append(node("p", "note", what));
  const rowEl = node("div", "fr-controls");
  for (const c of controls) rowEl.append(c);
  box.append(rowEl);
  const status = node("p", "status", "");
  status.setAttribute("role", "status");
  box.append(status);
  box._status = status;
  return box;
}

function say(box, text, tone) {
  const status = box && box._status;
  if (!status) return;
  status.textContent = text || "";
  if (tone) status.dataset.tone = tone;
  else delete status.dataset.tone;
}

/** The backend's own words, or a plain refusal - never a stack trace. */
function problemWords(error) {
  const text = String((error && error.message) || error || "").trim();
  return text || "Atlas could not be asked about this just now.";
}

/**
 * A plain two-choice switch that says what it does in one line above it.
 * `onChange` gets the wanted boolean and must do the talking back through
 * `say(box, ...)`; nothing here decides anything by itself.
 */
function switchRow(label, detail, onChange) {
  const wrap = node("label", "toggle");
  const input = document.createElement("input");
  input.type = "checkbox";
  const text = node("span", "", label);
  if (detail) text.append(node("span", "toggle-detail", detail));
  wrap.append(input, text);
  input.addEventListener("change", () => onChange(input));
  wrap._input = input;
  return wrap;
}

/* ── Row 1: which graphics card runs your everyday chat ──────────────────── */

async function paintChatCard(box, note) {
  const status = await invoke("get_second_card");
  const chat = status && status.chat_card;
  const controls = box.querySelector(".fr-controls");
  controls.replaceChildren();
  if (!chat || typeof chat !== "object" || !Array.isArray(chat.cards)) {
    say(box, "This copy of Atlas cannot read which card runs your everyday chat, so there is nothing to choose here yet. Update the backend with apply-patches.ps1.");
    return;
  }
  const chosen = typeof chat.chosen === "string" ? chat.chosen : "";
  const cards = chat.cards.filter((c) => c && typeof c.uuid === "string" && c.uuid);
  const list = node("div", "fr-choices");
  const add = (value, label, detail, checked) => {
    const wrap = node("label", "toggle");
    const input = document.createElement("input");
    input.type = "radio";
    input.name = "fr-chat-card";
    input.value = value;
    input.checked = checked;
    const text = node("span", "", label);
    text.append(node("span", "toggle-detail", detail));
    wrap.append(input, text);
    input.addEventListener("change", () => chooseChatCard(box, input, value, label));
    list.append(wrap);
  };
  add("", "Let Ollama decide", "Atlas pins nothing; Ollama picks a card by itself. Going back to this happens at once, with no card.", !chosen);
  for (const card of cards) {
    const size = card.total_mb ? ` (${Math.round(card.total_mb / 1024)} GB)` : "";
    add(card.uuid, `Always use the ${card.name}${size}`,
      `One approval card, because it changes where every answer runs. ${card.display === true ? "Your monitor is plugged into it." : "No monitor is plugged into it."}`,
      chosen === card.uuid);
  }
  controls.append(list);
  // What the PC really reads, never a guess - the backend's own sentence.
  const where = chat.where && typeof chat.where.words === "string" ? chat.where.words : "";
  const problem = typeof chat.problem === "string" ? chat.problem.trim() : "";
  const command = typeof chat.pin_command === "string" ? chat.pin_command.trim() : "";
  const lines = [where, problem, command ? `After pinning a card you must also run one PowerShell line; Settings, "Second graphics card", shows it.` : ""];
  // What the move just answered wins over the standing reading, so "waiting
  // for your approval" or a refusal is never overwritten by the re-read.
  if (note) say(box, note.text, note.tone);
  else say(box, lines.filter(Boolean).join(" "));
}

async function chooseChatCard(box, input, value, label) {
  for (const one of box.querySelectorAll("input")) one.disabled = true;
  const leaving = value === "";
  say(box, leaving ? "Going back to letting Ollama decide…" : `Asking to pin everyday chat to the ${label}…`);
  let note = null;
  try {
    const out = leaving
      ? await invoke("set_chat_card", { action: "leave" })
      : await invoke("set_chat_card", { action: "pin", card: value });
    if (out && out.pending === true) note = { text: WAITING, tone: "ok" };
    else if (out && typeof out.message === "string" && out.message) note = { text: out.message, tone: "ok" };
    else if (out && typeof out.words === "string" && out.words) note = { text: out.words, tone: "ok" };
    else note = {
      text: leaving
        ? "Atlas leaves the card to Ollama again."
        : "Pinned. Quit Ollama and start it again for it to take effect.",
      tone: "ok",
    };
  } catch (error) {
    note = { text: problemWords(error), tone: "bad" };
  }
  await paintChatCard(box, note).catch((error) => say(box, problemWords(error), "bad"));
}

/* ── Row 2: whether Atlas starts Atlas for you ─────────────────────────── */

async function paintSupervise(box, note) {
  const status = await invoke("supervisor_status");
  const controls = box.querySelector(".fr-controls");
  controls.replaceChildren();
  const backend = (status && status.backend) || {};
  const sw = switchRow("Let Atlas Desktop start and stop Atlas",
    "With it on, opening this app starts Atlas too. If you started Atlas yourself, it is never taken over or stopped.",
    (input) => setSupervise(box, input, status));
  sw._input.checked = Boolean(status && status.supervise);
  controls.append(sw);
  if (note) {
    say(box, note.text, note.tone);
  } else if (status && status.supervise && !status.configured) {
    say(box, "Turned on, but no program is set yet, so there is nothing to start. Set it under More options, \"Starting Atlas for you\".");
  } else if (status && status.owned) {
    say(box, `On. Atlas Desktop started Atlas and it has been running for ${uptime(status.uptime_seconds)}.`, "ok");
  } else if (status && !status.supervise) {
    say(box, "Off. Atlas Desktop will not start or stop Atlas, so you start it yourself in PowerShell.");
  } else {
    say(box, "On. Atlas is not running from here right now.", "ok");
  }
  // Kept for the write below: turning supervision on must not blank a program
  // the owner already set on the other card.
  box._backend = backend;
}

function uptime(seconds) {
  const s = Number(seconds || 0);
  if (s < 60) return `${s}s`;
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  return `${Math.floor(s / 3600)}h ${Math.floor((s % 3600) / 60)}m`;
}

async function setSupervise(box, input, status) {
  const wanted = input.checked;
  input.disabled = true;
  const backend = (status && status.backend) || box._backend || {};
  say(box, wanted ? "Turning it on…" : "Turning it off…");
  let note = null;
  try {
    await invoke("set_supervision", {
      supervise: wanted,
      backend: {
        program: backend.program || "",
        args: Array.isArray(backend.args) ? backend.args : [],
        cwd: backend.cwd || null,
      },
    });
    // Nothing is started or stopped here on purpose: a preference change is
    // not the moment to take down a running process (settings.js says the
    // same on its own Save button).
    note = {
      text: wanted
        ? "Saved. Atlas will be started for you next time this app opens."
        : "Saved. Atlas Desktop will not start or stop Atlas.",
      tone: "ok",
    };
  } catch (error) {
    note = { text: problemWords(error), tone: "bad" };
  }
  await paintSupervise(box, note).catch((error) => say(box, problemWords(error), "bad"));
}

/* ── Row 3: whether the phone can reach this PC ──────────────────────────── */

async function paintPhone(box, note) {
  const settings = await invoke("get_api_settings");
  const controls = box.querySelector(".fr-controls");
  controls.replaceChildren();
  const field = node("label", "field");
  field.append(node("span", "label", "This PC's address on Tailscale or NordVPN Meshnet"));
  const input = document.createElement("input");
  input.type = "text";
  input.spellcheck = false;
  input.autocomplete = "off";
  input.placeholder = "100.x.x.x";
  input.value = settings.bindAddress || "";
  input.setAttribute("aria-label", "This computer's address on your private network");
  field.append(input);
  const rowEl = node("div", "row");
  rowEl.append(button(settings.bindAddress ? "Save" : "Save and let my phone reach this", () => savePhone(box, input)));
  rowEl.append(button("Turn this off", () => clearPhone(box, input), { ghost: true }));
  controls.append(field, rowEl);
  if (note) {
    say(box, note.text, note.tone);
    return;
  }
  say(box, settings.bindAddress
    ? `On, at ${settings.bindAddress}. Only your own devices on that private network can reach Atlas.`
    : "Off. Atlas is reachable from this computer alone, which is the default and the safe choice.", settings.bindAddress ? "ok" : "");
}

async function savePhone(box, input) {
  const address = input.value.trim();
  if (!address) {
    say(box, "Type this computer's address on that private network first — it looks like 100.x.x.x, and the Tailscale or NordVPN app shows it.", "bad");
    return;
  }
  input.disabled = true;
  say(box, "Saving…");
  let note = null;
  try {
    // The same three fields the Connection card's save button sends. The token
    // is null, which means "keep the one already there" - this card never
    // touches it, and never shows it.
    await invoke("set_api_settings", { base: null, token: null, bindAddress: address });
    // The address only reaches Atlas because the app starts Atlas, and the
    // row above can be ON with no program set (`paintSupervise` says so two
    // rows up). So ask the PC rather than promising: an answer that assumed
    // supervision was configured would tell the owner his phone can reach the
    // PC while nothing will ever start it - which is the file:line hole this
    // read closes.
    let supervisor = null;
    try {
      supervisor = await invoke("supervisor_status");
    } catch (error) {
      supervisor = null;
    }
    const superviseOn = Boolean(supervisor && supervisor.supervise);
    const configured = Boolean(supervisor && supervisor.configured);
    if (superviseOn && !configured) {
      note = {
        text: "Saved, but nothing will answer yet: \"Let Atlas Desktop start and stop Atlas\" above is on with no program set. Set it under More options, \"Starting Atlas for you\" - Find it for me fills it in.",
        tone: "bad",
      };
    } else if (superviseOn) {
      note = { text: "Saved. Atlas Desktop starts Atlas with that address, so your phone can reach this PC.", tone: "ok" };
    } else {
      note = {
        text: "Saved. This works only while \"Let Atlas Desktop start and stop Atlas\" above is on — that is how the address reaches Atlas.",
        tone: "ok",
      };
    }
  } catch (error) {
    note = { text: problemWords(error), tone: "bad" };
  }
  await paintPhone(box, note).catch((error) => say(box, problemWords(error), "bad"));
}

async function clearPhone(box, input) {
  input.disabled = true;
  say(box, "Turning it off…");
  let note = null;
  try {
    await invoke("set_api_settings", { base: null, token: null, bindAddress: "" });
    note = { text: "Off. Atlas is reachable from this computer alone again.", tone: "ok" };
  } catch (error) {
    note = { text: problemWords(error), tone: "bad" };
  }
  await paintPhone(box, note).catch((error) => say(box, problemWords(error), "bad"));
}

/* ── Row 4: read aloud ───────────────────────────────────────────────────── */

async function paintReadAloud(box, note) {
  const status = await invoke("get_voice_status");
  const controls = box.querySelector(".fr-controls");
  controls.replaceChildren();
  const view = readAloudView(status);
  if (!view) {
    say(box, "This PC's Atlas does not report this setting yet, so it cannot be changed from here. Update the backend with apply-patches.ps1, or use Settings, Voice.");
    return;
  }
  controls.append(switchRow("Read remembered answers aloud",
    view.aloud
      ? "On. Answers that use what Atlas remembers are spoken when you ask by voice. Health, money, passwords and other people's private details still stay on screen."
      : "Off. Those answers are shown, not read aloud.",
    (input) => setReadAloud(box, input, view.aloud)));
  controls.querySelector("input").checked = view.aloud;
  // What to say, in order of who knows best:
  //   the PC says a card is waiting AND the switch now reads on  -> the card
  //     is that move, still waiting: say so, never "Read aloud";
  //   otherwise the `note` from the move just made;
  //   otherwise the row's standing reminder.
  // The PC's word wins over the click, which is the whole point of asking it
  // again rather than rendering what was clicked.
  if (view.waiting && view.aloud) say(box, READ_ALOUD_WAITING);
  else if (note) say(box, note.text, note.tone);
  else say(box, READ_ALOUD_HINT);
}

/**
 * `gate.settings.memory` as `voice-training.js` reads it, read here rather
 * than imported so this module stays readable on its own. An older PC sends
 * neither the key nor the gate entry, and then there is nothing to offer.
 */
function readAloudView(status) {
  const gate = (status && status.gate) || {};
  const settings = gate.settings || {};
  const raw = settings.memory !== undefined ? settings.memory : gate.memory;
  if (raw !== READ_ALOUD && raw !== KEEP_ON_SCREEN) return null;
  const training = gate.training || {};
  const pending = training.pending === true && training.kind === "setting"
    ? training.setting || {} : null;
  return {
    aloud: raw === READ_ALOUD,
    waiting: Boolean(pending && pending.name === "memory"),
  };
}

async function setReadAloud(box, input, wasAloud) {
  const wanted = input.checked;
  input.disabled = true;
  say(box, wanted ? "Asking…" : "Changing it…");
  let note = null;
  try {
    await invoke("set_voice_setting", {
      setting: "memory",
      value: wanted ? READ_ALOUD : KEEP_ON_SCREEN,
    });
    note = { text: wanted ? READ_ALOUD_DONE : "Kept on screen. That happened at once, with no card.", tone: "ok" };
  } catch (error) {
    input.checked = wasAloud;
    note = { text: problemWords(error), tone: "bad" };
  }
  // The re-read repaints the switch and then puts this answer back, so what
  // the owner reads is what the PC said rather than the row's own reminder.
  await paintReadAloud(box, note).catch((error) => say(box, problemWords(error), "bad"));
}

/* ── Row 5: where to find help ───────────────────────────────────────────── */

/**
 * The one Help place, and the key that asks for it.
 *
 * Until 2026-10-08 this window had its own "Help and FAQ" card and the first
 * button below scrolled to it (`goToCard("faq")`). That card moved to the
 * Brain's "Tutorials and the FAQ" tab and was deleted from `settings.html`
 * (`settings.js:950-955`; `tests/faq.mjs` asserts it is gone) - so the button
 * was left pointing at an id this document has not had for two days, and the
 * only first-run control that says "here is help" did nothing at all when
 * pressed. Nothing failed: `goToCard` looks the id up and quietly returns when
 * it is not there.
 *
 * The fix is the route the rest of the app already uses for this destination:
 * the same one the palette's own Help row takes. The place travels in
 * `localStorage` under the key the Brain reads on load and on focus
 * (`forget-range.js` `BRAIN_PLACE_KEY`, `forget-range-panel.js`
 * `takeAnyPlace`), and `open_fix_place` is the navigation-only command that
 * brings the Brain window forward - it changes no setting and approves
 * nothing, which is why the settings window may hold it.
 */
const TUTORIALS_PLACE = "tutorials";
const BRAIN_PLACE_KEY = "jarvis.brain.place";

/** Ask for the Brain's "Tutorials and the FAQ" tab, and say what happened. */
async function openTutorials(box) {
  // The place first: the Brain takes it on load or on focus, and a window that
  // is already open is only focused by the command below.
  try {
    localStorage.setItem(BRAIN_PLACE_KEY, JSON.stringify({ place: TUTORIALS_PLACE, at: Date.now() }));
  } catch {
    // A store that refuses the write is not a reason to refuse to open the
    // Brain: it opens on its own landing tab instead, which is where the help
    // lives anyway. The button still does something.
  }
  try {
    await invoke("open_fix_place", { place: TUTORIALS_PLACE });
    say(box, "Opened Help in the Brain window, on \"Tutorials and the FAQ\".");
  } catch (error) {
    say(box, `${problemWords(error)} It is in the Brain window, under Help, on \"Tutorials and the FAQ\".`, "bad");
  }
}

/**
 * The first row: what this PC can run, in plain words, from the PC's own
 * hardware reading (`get_hardware`, the same read Settings -> "Hardware and
 * models" makes - already granted to this window, so no new command). It only
 * READS and points: choosing a setup stays on that card, one approval card per
 * step, so nothing here loosens anything (rule 4).
 *
 * The sentences about the cards and the suggested setup are the PC's own
 * (`found`, each card's `words`, the preset's `name`, `summary` and
 * `measured_words`). The one sentence this file adds is for a PC with no
 * usable graphics card, and it is deliberately modest: nobody has measured
 * Atlas on the processor alone.
 */
async function paintHardware(box) {
  const controls = box.querySelector(".fr-controls");
  controls.replaceChildren();
  const answer = await invoke("get_hardware");
  if (answer && answer.available === false) {
    say(box, typeof answer.why === "string" && answer.why ? answer.why
      : "This copy of Atlas cannot read your graphics cards yet. Update the backend with apply-patches.ps1.");
    return;
  }
  if (!answer || typeof answer !== "object" || !Array.isArray(answer.cards) || !Array.isArray(answer.presets)) {
    say(box, "Atlas's answer about your graphics cards could not be read.");
    return;
  }
  const lines = [];
  const cards = answer.cards.filter((c) => c && typeof c.words === "string" && c.words);
  if (cards.length === 0) {
    lines.push(typeof answer.found === "string" && answer.found ? answer.found : "Atlas found no graphics card.");
    lines.push("Without a supported graphics card, answers will be much slower, and Atlas has not been measured that way. The smaller, quicker setup is the one to start with.");
  } else {
    for (const c of cards) lines.push(c.words);
    const pick = answer.presets.find((p) => p && p.id === answer.recommended);
    if (pick && typeof pick.name === "string") {
      const why = [pick.summary, pick.measured_words].filter((t) => typeof t === "string" && t).join(" — ");
      lines.push(`Atlas suggests “${pick.name}”${why ? `: ${why}` : ""}.`);
    }
  }
  const rowEl = node("div", "row");
  rowEl.append(button("See the setups", () => goToCard("hardware"), { ghost: true }));
  controls.append(rowEl);
  say(box, lines.join(" "));
}

function paintHelp(box) {
  const controls = box.querySelector(".fr-controls");
  const rowEl = node("div", "row");
  rowEl.append(button("Read the FAQ", () => openTutorials(box)));
  rowEl.append(button("What asks first", () => goToCard("asks-first"), { ghost: true }));
  rowEl.append(button("Is Atlas reachable?", () => goToCard("connection"), { ghost: true }));
  controls.append(rowEl);
  say(box, "The FAQ answers the commonest questions in plain words. \"What asks first\" lists every action and whether it waits for your yes.");
}

function goToCard(id) {
  revealAdvanced(id);
  const target = $(id);
  if (target) target.scrollIntoView({ block: "start" });
}

/* ── The card itself: the rows, and the skip ─────────────────────────────── */

let painting = false;

async function paint() {
  if (!dom.section || painting) return;
  painting = true;
  try {
    prepareRows();
    await Promise.all([
      safely(dom.rows.querySelector("#fr-hardware")),
      safely(dom.rows.querySelector("#fr-chat")),
      safely(dom.rows.querySelector("#fr-supervise")),
      safely(dom.rows.querySelector("#fr-phone")),
      safely(dom.rows.querySelector("#fr-read-aloud")),
    ]);
    // Which of the two states is on screen, and only then the line at the top:
    // on someone who has already finished the card, the questions are hidden
    // and that line would be the only thing left of them.
    const seen = paintSeen();
    if (dom.state && !seen) {
      // The Connection card's own sentence: whether Atlas can be asked at all
      // decides what every row below can say.
      dom.state.hidden = false;
      delete dom.state.dataset.tone;
      dom.state.textContent = linkLine() || "Reading this PC…";
    }
  } catch (error) {
    // Only `prepareRows` can throw here - every row paints through `safely`,
    // so one unreadable setting cannot take the card down.
    if (dom.state) {
      dom.state.hidden = false;
      dom.state.dataset.tone = "bad";
      dom.state.textContent = problemWords(error);
    }
  } finally {
    painting = false;
  }
}

async function safely(box) {
  if (!box || !box._paint) return;
  try {
    await box._paint(box);
  } catch (error) {
    say(box, `${problemWords(error)} This card will read it once Atlas is running.`, "bad");
  }
}

function prepareRows() {
  if (!dom.rows || dom.rows.dataset.built === "1") return;
  const hardware = row("What this PC can run",
    "Atlas looks at your graphics cards and suggests how to set up its model. It only looks: choosing a setup is done in Settings, under Hardware and models, one approval card at a time, and nothing is downloaded or changed until you approve it.",
    []);
  hardware.id = "fr-hardware";
  hardware._paint = paintHardware;
  const chat = row("Which graphics card runs your everyday chat",
    "Atlas runs a model called jarvis-primary, and that is the model it uses. Which model is loaded is chosen in the Brain window, under Model — there is no model list on this page, on purpose. What you choose here is which graphics card that model runs on, and memory is the reason to care: the card with more memory holds more of the conversation before Atlas has to forget the oldest part of it. The bigger the model, the more conversation it keeps and the slower each answer is.",
    []);
  chat.id = "fr-chat";
  chat._paint = paintChatCard;
  const supervise = row("Start Atlas for you",
    "Off unless you turn it on. With it on, opening this app starts Atlas too — unless Atlas is already running, in which case this app uses that one instead of starting a second.",
    []);
  supervise.id = "fr-supervise";
  supervise._paint = paintSupervise;
  const phone = row("Let your phone reach this PC",
    "Only if you use Tailscale or NordVPN Meshnet and want your phone to talk to Atlas too. It never opens Atlas to the whole internet, or even to your home Wi-Fi — only to your own devices on that private network.",
    []);
  phone.id = "fr-phone";
  phone._paint = paintPhone;
  const aloud = row("Read aloud",
    "Whether answers that use what Atlas remembers are spoken out loud when you ask by voice, or kept on screen. Health, money, passwords and other people's private details always stay on screen, whichever you pick here.",
    []);
  aloud.id = "fr-read-aloud";
  aloud._paint = paintReadAloud;
  const help = row("Where to find help",
    "The first button opens Help in the Brain window, on \"Tutorials and the FAQ\", which is where the questions and the step-by-step lessons live. The other two scroll to cards on this page.",
    []);
  help.id = "fr-help";
  paintHelp(help);
  dom.rows.replaceChildren(hardware, chat, supervise, phone, aloud, help);
  dom.rows.dataset.built = "1";
}

/**
 * The card's two states: asking, or finished (and how to get it back).
 * Returns whether it is the finished state, which is what decides the line at
 * the top of the card.
 */
function paintSeen() {
  const seen = setupSeen();
  if (dom.plain) dom.plain.hidden = seen;
  if (dom.full) dom.full.hidden = seen;
  if (dom.rows) dom.rows.hidden = seen;
  if (dom.done) dom.done.hidden = seen;
  if (dom.state) dom.state.hidden = seen;
  if (dom.again) dom.again.hidden = !seen;
  if (dom.againLine) dom.againLine.hidden = !seen;
  // Left alone when it already says something: `finish()` sets its own line
  // just before calling this, and a repaint must not wipe the answer the owner
  // is reading.
  if (dom.status && !dom.status.textContent) delete dom.status.dataset.tone;
  return seen;
}

function setupSeen() {
  try {
    const raw = localStorage.getItem(SETUP_SEEN_KEY);
    return raw !== null && Number(raw) >= SETUP_VERSION;
  } catch {
    // No localStorage (private mode, cleared site data): the card stays up,
    // which is the safe way round - it can never claim the owner has seen it.
    return false;
  }
}

function markSeen() {
  try {
    localStorage.setItem(SETUP_SEEN_KEY, String(SETUP_VERSION));
  } catch (error) {
    // A marker that cannot be written is said out loud rather than swallowed:
    // otherwise the card comes back next time and looks like it ignored the
    // press.
    if (dom.status) {
      dom.status.dataset.tone = "bad";
      dom.status.textContent = "This card could not remember that you are done, so it will open again next time. That is a browser storage problem, not a Atlas one.";
    }
    return false;
  }
  return true;
}

function finish() {
  markSeen();
  paintSeen();
  if (dom.status && !dom.status.textContent) {
    dom.status.dataset.tone = "ok";
    dom.status.textContent = "Done. This card stays here, folded to this line, so you can open it again any time.";
  }
}

function reopen() {
  try {
    localStorage.removeItem(SETUP_SEEN_KEY);
  } catch {}
  paintSeen();
  void paint();
}

/* ── "Show the intro again": the walkthrough, on demand ──────────────────── */

/**
 * Opens `onboarding.html` again from Settings.
 *
 * The owner's request of 2026-10-10: the intro is interactive and skippable,
 * but it was not redoable, so an accidental Escape left no way back. The
 * command behind this button (`commands.rs`'s `replay_onboarding`) opens the
 * same window the first run does and reads and writes NO marker - so the
 * intro still appears by itself exactly once, which is the whole point of
 * putting "on demand" and "by itself" in the same product. That is why
 * nothing here touches `SETUP_SEEN_KEY` or any Rust store key either.
 *
 * The button is disabled while the call is in flight so a second press cannot
 * race the first; the command is a no-op when the window is already open, so
 * even a successful double press opens one window, never two.
 */
async function showIntro() {
  if (!dom.intro) return;
  dom.intro.disabled = true;
  const status = dom.introStatus;
  if (status) {
    delete status.dataset.tone;
    status.textContent = "Opening the intro…";
  }
  try {
    await invoke("replay_onboarding");
    if (status) {
      status.dataset.tone = "ok";
      status.textContent =
        "The intro is open in its own window. Closing it, or pressing Esc, leaves it alone — it still will not open again by itself.";
    }
  } catch (error) {
    // Rule 4's shape, applied to a button that changes nothing: say the real
    // reason, never a stack trace, and never claim the window opened.
    if (status) {
      status.dataset.tone = "bad";
      status.textContent = `${problemWords(error)} The intro was not opened.`;
    }
  } finally {
    dom.intro.disabled = false;
  }
}

/* ── Boot ────────────────────────────────────────────────────────────────── */

export function initFirstRunSettings() {
  if (!dom.section) return;
  if (dom.done) dom.done.addEventListener("click", finish);
  if (dom.again) dom.again.addEventListener("click", reopen);
  if (dom.intro) dom.intro.addEventListener("click", showIntro);
  void paint();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initFirstRunSettings, { once: true });
} else {
  initFirstRunSettings();
}
