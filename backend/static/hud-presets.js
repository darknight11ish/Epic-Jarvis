/**
 * hud-presets.js - the "Presets" menu: the PC's local-AI focus presets and
 * personalities (2026-10-27, the owner's ask), plus the pure helpers for the
 * owner's saved HUD layouts that Edit HUD uses.
 *
 * THE MENU HOLDS AI CHOICES ONLY (2026-11-30, the owner's choice 1A: "AI
 * choices only"). Screen layouts - the built-in ones and the saved ones, with
 * Use / Rename / Delete / Save a copy - are chosen under Edit HUD, in its
 * Layouts drawer (hud-edit.js). The copy-and-paste layout code (Export /
 * Import JSON) was removed the same day (choice 2A).
 *
 * ONE DOCUMENT, ONE WRITE. The layout library lives inside the SAME saved
 * layout document the editor writes, and it is saved through the SAME
 * `set_hud_layout` command (the one owner-approved write grant). Rust
 * (`hud_layout.rs::sanitise`) bounds and validates what is saved; the page's
 * `normalizeLayout` is the second line.
 *
 * WHY IT IS CALLED "PRESETS" (the owner, 2026-10-26: "you didnt put presets,
 * you put hud layouts" and "i also want the presets to include all the ideal
 * local ai presets that are made (like coder, or general, etc) along with the
 * different personalities of jarvis that i can select"). The menu holds:
 *
 *   * the nine local-AI focus presets (`GET /api/presets`, JARVIS-API section
 *     145), with the PC's own `chosen_preset` marking the chosen one;
 *   * Jarvis's ten personalities plus the owner's own "My personalities"
 *     (`GET /api/manner`), with the PC's own `personality` marking the current
 *     one.
 *
 * THE SCREEN LAYOUTS SAY WHAT THEY ARE FOR (2026-11-09, Gemini's UI review
 * §1.2). The built-in layouts keep their internal ids - `simple`,
 * `onebox`, `cockpit`, `studio`, `ambient` are the layout contract
 * (`contract/hud-presets.json`, `hud_layout.rs`, every saved document) - and
 * only the WORDS a person reads differ: "Cockpit" is "Just Talk" and so on,
 * each with one short line saying what the layout is for. (Four near-copies -
 * `second_brain`, `quiet`, `telemetry`, `minimal` - were retired on
 * 2026-11-30; hud-layout.js's PRESET_ALIASES opens a saved one as its
 * replacement.)
 * The table is `LAYOUT_CHOICES` below and `layoutDisplayName()` is the one
 * function Edit HUD asks, so an internal id can never be drawn next to its
 * own display name as if they were two different layouts.
 *
 * SIMPLE IS FIRST (the owner, 2026-11-10: "also add a simple layout and have
 * it at the top of layout presets for jarvis hud on the desktop. have this be
 * simple with just the essential tools and not too much customization or
 * options"). It is a new id at the TOP of the built-in list - every existing
 * preset keeps its id, its words and its relative order - and its composition
 * is essential tools only (see `hud-layout.js` `cardsFor`). It is NOT the
 * fallback for an old or unreadable document: `DEFAULT_PRESET_ID` stays
 * Cockpit, so nobody who already picked a layout is moved to it silently.
 *
 * TWO KINDS, TWO RULES, and the second one is why this file now fetches:
 *
 *   * A LOCAL MODEL PRESET IS THE OWNER'S OWN CLICK (2026-11-09). Applying one
 *     starts its lane and switches the model AT ONCE: the PC keeps its ONE
 *     `switch_model` card for the model/chat path and for the rows that are
 *     not a quick, reversible switch - the heavy presets (each pauses both
 *     other models as one pooled lane) and
 *     Cloud (it changes where the owner's words go, and its card is
 *     `change_own_config`). The chosen mark still comes from a REFETCH
 *     of the PC's own `chosen_preset`, never from this click, so the menu can
 *     never mark a preset the PC did not record.
 *   * A PERSONALITY IS WORDING ONLY. The PC says it plainly ("Nothing here
 *     raises a card", `jarvis_manner.py`), so the click is immediate: the menu
 *     shows the PC's own `said` (its switch_ack), then refetches and marks the
 *     personality the PC now names.
 *
 * TWO ROADS, ONE ANSWER. In the desktop shell this page holds NO token (apps
 * security audit M2) and the bootstrap's fetch shim refuses every write except
 * `/api/chat`, so each call has a Rust bridge: `apply_focus_preset` (the same
 * command the page's own focus-preset rail calls), and the HUD's two
 * personality commands (`hud_personalities`, `hud_switch_personality`, granted
 * by the `hud-personalities` set). A plain browser (no shell) uses the same
 * two routes directly with `X-Jarvis-Client: hud`, exactly as the page's own
 * rail does. Both roads answer the same JSON, so the rendering below is one
 * code path.
 *
 * WHAT THIS FILE OWNS: the pure saved-layout helpers (duplicate / rename /
 * delete / apply), so node tests can prove them without a browser; and the
 * browser-only menu wiring. Every change to a layout goes through the editor's
 * `applyAction`, which calls these helpers.
 *
 * THE STUDIO DOCK'S "CURRENT MODELS" PANEL IS THE SECOND MENU HERE (the owner's
 * ask, 2026-10-26: "under the button on the jarvis hud that says auto, theres
 * several options including bulk, critic, escalate, can you just get rid of this
 * button and replace it with a button that says \"Current Models\" and clicking
 * it will show what models are being used and or loaded on jarvis?"). Since
 * 2026-10-27 it is opened by the TOP-RIGHT MODEL NAME itself (the owner: "the
 * model name ... must become a BUTTON that opens the current-models menu ...
 * DELETE the separate Current Models button"), and Ambient's top-left pill
 * carries a second door to the same panel, because the stage bar's chip is
 * hidden in that shell. The panel is a READ-ONLY view: `GET /api/models`'s
 * `current`/`previous` and its `offload.models` (what is really in memory),
 * `/api/status`'s `default_model` when it differs, and `/api/presets`'s chosen
 * preset. Its route buttons are built from the page's own `#lanes .lane`
 * buttons - the one source of truth - so no lane name is copied here.
 *
 * THE CLOUD SECTION (2026-10-27, the owner's ask: a "Cloud" preset beside
 * coder/general/fast, listing "the API providers the PC has connected"). It is
 * drawn ONLY from the PC's own `GET /api/presets` answer's `cloud` object
 * (`provider`, `providers[]`, `escalate{on,why}`); a PC that does not send one
 * gets no row and no invented provider. Picking a provider is an APPLY, the
 * same road and the same ONE approval card it keeps (2026-11-09: the Cloud row
 * is NOT one of the local presets that switch at once) - it changes where the
 * owner's words go, so it is a loosening - and nothing is marked chosen until
 * a REFETCH of the PC's answer names it. A service with no key
 * saved is NOT a button: it shows the PC's own `key_line` and says to add the
 * key on the PC, because a key is never typed, pasted or sent from an app
 * (rule 3).
 *
 * CLOUD HELP (2026-12-27) is the owner's one main choice - "Off", "Ask every
 * time" or "Ask once per chat" - with the three rows and where code goes. All of
 * it is drawn from the `help` block of the PC's own `GET /api/cloud/kinds`, and
 * a click posts ONCE (`POST /api/cloud/kinds`, the HUD's `hud_cloud_kind`
 * command) and then draws from a refetched answer, never from the click. More
 * cloud raises the PC's ONE card; less is instant. It replaced the old
 * "Escalate to the cloud" checkbox and the per-kind list.
 *
 * @module hud-presets
 */

import {
  CARD_REGISTRY,
  DEFAULT_PRESET_ID,
  MAX_USER_PRESETS,
  PRESETS,
  USER_ID_RE,
  USER_NAME_MAX,
  isUserLayout,
  normalizeLayout,
  presetInfo,
  presetLayout,
  userLayouts,
} from "./hud-layout.js";
import { call } from "./invoke-budget.js";

/* ── 1. Pure library helpers (node-tested) ───────────────────────────────── */

/**
 * THE FIVE LAYOUTS IN PLAIN WORDS (2026-11-09, Gemini's UI review §1.2;
 * Simple added first 2026-11-10; four near-copies retired and One box added
 * 2026-11-30).
 *
 * The internal ids do NOT move: they are the layout contract, every saved
 * document and what `hud-layout.js` builds, so only the words change. `name`
 * is what the picker's row says, and `subtitle` is the one line under it that
 * says what the layout is FOR before it is clicked.
 *
 * WHY THE NAMES LIVE HERE. `hud-layout.js` still owns what a layout IS (its
 * cards, its shell, its density) and keeps its own internal `label`; the
 * plain-words name a PERSON reads lives here. `layoutDisplayName()` is the one
 * function that answers it - Edit HUD and the Layout badge ask it, so "Cockpit" is never drawn next to "Just Talk"
 * as if they were two layouts.
 */
export const LAYOUT_CHOICES = Object.freeze([
  { id: "simple", name: "Simple",
    subtitle: "Chat, voice and approvals with no side panels." },
  { id: "onebox", name: "One box",
    subtitle: "One question box. Everything else in one menu." },
  { id: "cockpit", name: "Just Talk",
    subtitle: "Chat and voice front and center." },
  { id: "studio", name: "Custom Grid",
    subtitle: "Every card, in columns you can arrange." },
  { id: "ambient", name: "Face Only",
    subtitle: "Just Atlas's face while you work." },
]);

const LAYOUT_CHOICE_BY_ID = new Map(LAYOUT_CHOICES.map((row) => [row.id, row]));

/** One built-in layout's plain-words row, or null for an id that is not one of
 *  the five built-ins (the owner's saved copy of a layout is not one). */
export function layoutChoice(id) {
  return LAYOUT_CHOICE_BY_ID.get(String(id || "")) || null;
}

/**
 * THE ONE NAME FOR A LAYOUT ON SCREEN. A built-in gets its plain-words name
 * ("Just Talk", never "Cockpit"); the owner's own saved
 * copy keeps the name they gave it, which is the only name it has; an unknown
 * id falls back to `hud-layout.js`'s own label and then to the id itself, so a
 * future layout is never drawn blank or as "undefined".
 */
export function layoutDisplayName(layout) {
  if (typeof layout === "string") {
    const choice = layoutChoice(layout);
    if (choice) return choice.name;
    const info = presetInfo(layout);
    // A retired id (hud-layout.js PRESET_ALIASES) reads as its replacement.
    if (!info) return layout;
    const replaced = layoutChoice(info.id);
    return replaced ? replaced.name : info.label;
  }
  if (!layout || typeof layout !== "object") {
    return LAYOUT_CHOICE_BY_ID.get(DEFAULT_PRESET_ID).name;
  }
  if (isUserLayout(layout)) return layout.name || "Saved layout";
  const base = layout.base_preset || layout.id || DEFAULT_PRESET_ID;
  const choice = layoutChoice(base);
  if (choice) return choice.name;
  // A saved copy whose library entry is not in this document still has its own
  // name; only an id with no name at all falls through to hud-layout.js's label.
  if (typeof layout.name === "string" && layout.name.trim()) return layout.name.trim();
  return layoutDisplayName(base);
}

/** One built-in layout's one-line purpose, or "" for an id that is not one. */
export function layoutSubtitle(id) {
  const choice = layoutChoice(id);
  return choice ? choice.subtitle : "";
}

const BUILT_IN_IDS = new Set(PRESETS.map((preset) => preset.id));

/** A fresh custom id that no existing layout in `doc` uses. */
export function newLayoutId(doc, basePreset) {
  const base = BUILT_IN_IDS.has(basePreset) ? basePreset : DEFAULT_PRESET_ID;
  const taken = new Set(userLayouts(doc).map((entry) => entry.id));
  for (let n = 1; n <= MAX_USER_PRESETS + 1; n += 1) {
    const id = `custom-${base}-${n}`;
    if (!taken.has(id)) return id;
  }
  return `custom-${base}-1`;
}

/** One library entry made from a live document's current arrangement. */
export function entryFromDocument(doc, name, id) {
  const clean = normalizeLayout(doc);
  return {
    id: id || newLayoutId(clean, clean.base_preset),
    name: String(name || "").trim().slice(0, USER_NAME_MAX),
    base_preset: clean.base_preset,
    shell_template: clean.shell_template,
    density: clean.density,
    default_stage_tab: clean.default_stage_tab,
    cards: clean.cards,
  };
}

function withLibrary(doc, library, id, name) {
  return normalizeLayout({ ...doc, id, name, user_presets: library });
}

/**
 * The first edit of a built-in layout becomes a copy, as Ruling 27 asks: the
 * owner's own layout is never silently the shipped one. Editing a user layout
 * returns it unchanged.
 */
export function ensureCustomCopy(doc) {
  const clean = normalizeLayout(doc);
  if (isUserLayout(clean)) return clean;
  const id = newLayoutId(clean, clean.base_preset);
  // Named after the words on screen ("Just Talk (Custom)"), never the
  // internal name the owner has not seen.
  const name = `${layoutDisplayName(clean.base_preset)} (Custom)`.slice(0, USER_NAME_MAX);
  const entry = entryFromDocument(clean, name, id);
  return withLibrary({ ...clean, id, name }, [...userLayouts(clean), entry], id, name);
}

/** Duplicate the active arrangement as a new user layout ("Copy of …"). */
export function duplicateLayout(doc) {
  const clean = normalizeLayout(doc);
  if (userLayouts(clean).length >= MAX_USER_PRESETS) {
    return { doc: clean, refused: `You can keep up to ${MAX_USER_PRESETS} layouts. Delete one first.` };
  }
  const baseName = isUserLayout(clean) ? clean.name : layoutDisplayName(clean.base_preset);
  const name = `${baseName} copy`.slice(0, USER_NAME_MAX);
  const id = newLayoutId(clean, clean.base_preset);
  const entry = entryFromDocument(clean, name, id);
  return { doc: withLibrary({ ...clean, id, name }, [...userLayouts(clean), entry], id, name), refused: "" };
}

/**
 * Rename one saved layout WITHOUT making it active (H3-5). Renaming an entry
 * that is not current must not switch the window to it.
 */
export function renameUserLayout(doc, id, name) {
  const clean = normalizeLayout(doc);
  if (!userLayouts(clean).some((entry) => entry.id === id)) {
    return { doc: clean, refused: "That layout is not saved here." };
  }
  if (clean.id === id) return renameActiveLayout(clean, name);
  const wanted = String(name || "").trim().replace(/\s+/g, " ").slice(0, USER_NAME_MAX);
  if (!wanted) return { doc: clean, refused: "A name is needed." };
  const library = userLayouts(clean).map((entry) => (entry.id === id
    ? { ...entry, name: wanted } : entry));
  return { doc: withLibrary(clean, library, clean.id, clean.name), refused: "" };
}

/** Rename the ACTIVE user layout. Built-in layouts cannot be renamed. */
export function renameActiveLayout(doc, name) {
  const clean = normalizeLayout(doc);
  if (!isUserLayout(clean)) {
    return { doc: clean, refused: "Built-in layouts keep their names. Use Duplicate first." };
  }
  const wanted = String(name || "").trim().replace(/\s+/g, " ").slice(0, USER_NAME_MAX);
  if (!wanted) return { doc: clean, refused: "A name is needed." };
  const library = userLayouts(clean).map((entry) => (entry.id === clean.id
    ? { ...entry, name: wanted } : entry));
  return { doc: withLibrary(clean, library, clean.id, wanted), refused: "" };
}

/** Apply one user layout by id (returns the same document if unknown). */
export function applyUserLayout(doc, id) {
  const clean = normalizeLayout(doc);
  const entry = userLayouts(clean).find((item) => item.id === id);
  if (!entry) return clean;
  const library = userLayouts(clean);
  return normalizeLayout({
    ...clean,
    id: entry.id,
    name: entry.name,
    base_preset: entry.base_preset,
    shell_template: entry.shell_template,
    density: entry.density,
    default_stage_tab: entry.default_stage_tab,
    cards: entry.cards,
    user_presets: library,
  });
}

/** Delete a user layout. Deleting the active one falls back to its base. */
export function deleteUserLayout(doc, id) {
  const clean = normalizeLayout(doc);
  const library = userLayouts(clean).filter((entry) => entry.id !== id);
  if (library.length === userLayouts(clean).length) return clean;
  const removed = userLayouts(clean).find((entry) => entry.id === id);
  if (clean.id !== id) return withLibrary(clean, library, clean.id, clean.name);
  const fallback = presetLayout(removed ? removed.base_preset : clean.base_preset);
  return normalizeLayout({ ...fallback, user_presets: library });
}

export { USER_ID_RE, MAX_USER_PRESETS };

/* ── 2. The PC's own presets (node-tested) ───────────────────────────────── */

/**
 * The nine local-AI focus presets, in the order the PC lists them
 * (`GET /api/presets`). Pure, so node tests can prove the reading without a
 * browser. The PC's own `chosen_preset` is the ONLY thing that marks a row
 * chosen - never the click that asked for it.
 *
 * TWO FACTS DECIDE WHETHER A ROW CAN BE APPLIED, and both are the PC's:
 * `heavy_mode` (its model needs all three cards as one pooled lane, which this PC
 * refuses until that lane support lands - the same refusal the phone and the
 * older focus-preset module honour) and `pending` (the PC is still preparing
 * it). Carrying them here is the fix for the 2026-10-27 contract audit's F1:
 * the menu offered Coding, the PC always answered 409, and nothing said why.
 */
/** The dated live speed the PC measured on this preset's own lane (the
 *  2026-11-17 run in `.dsh-scratch/wave21/preset-truth/`), or null when the PC
 *  carries no trustworthy number for the row. A null row says "not measured";
 *  it is NEVER given a guess or a figure borrowed from another model. */
export function measuredTokS(row) {
  const measured = row && typeof row === "object" && row.measured
    && typeof row.measured === "object" ? row.measured : null;
  const value = measured ? measured.tok_s : null;
  return typeof value === "number" && Number.isFinite(value) && value > 0 ? value : null;
}

/** The row's visible speed, exactly what the owner reads: "38.1 tok/s", or
 *  "not measured" when there is no dated number. */
export function measuredTokSWords(row) {
  const value = measuredTokS(row);
  return value === null ? "not measured" : `${value} tok/s`;
}

/** The PC's own plain-words note for that number, as the row's tooltip:
 *  "Measured 2026-11-17: 9.18 GiB, 0 spill, one card (RTX 2060), 196,608
 *  context". Empty when the PC sent neither a date nor a note. */
export function measuredTokSDetail(row) {
  const measured = row && typeof row === "object" && row.measured
    && typeof row.measured === "object" ? row.measured : null;
  const note = measured && typeof measured.tok_s_note === "string"
    ? measured.tok_s_note.trim() : "";
  const on = measured && typeof measured.tok_s_on === "string"
    ? measured.tok_s_on.trim() : "";
  if (!note && !on) return "";
  return on ? `Measured ${on}: ${note || "no note"}` : `Measured: ${note}`;
}

/** The window slider's stops for one preset row (2026-12-02): the PC's own
 *  `windows` block, or null when the preset has no slider. Only measured stops
 *  ever arrive - the PC refuses any other size - and a stop with no number is
 *  dropped rather than drawn as a blank button. `chosen` is the PC's answer. */
export function windowStops(row) {
  const block = row && typeof row === "object" && row.windows
    && typeof row.windows === "object" ? row.windows : null;
  if (!block || !Array.isArray(block.rungs)) return null;
  const chosen = Number.isFinite(block.chosen) ? Number(block.chosen) : 0;
  const stops = block.rungs
    .filter((r) => r && typeof r === "object" && Number.isFinite(r.ctx) && r.ctx > 0)
    .map((r) => ({
      ctx: Number(r.ctx),
      label: typeof r.label === "string" && r.label ? r.label : `${Math.round(r.ctx / 1024)}K`,
      words: typeof r.words === "string" ? r.words : "",
      chosen: Number(r.ctx) === chosen,
    }));
  return stops.length ? { chosen, stops } : null;
}

/** The memory size (context window) a preset row runs at, in the PC's own
 *  numbers: the saved slider choice (`windows.chosen`) when the row has a
 *  slider, else the row's own `context`. 0 when the PC sends neither - nothing
 *  is guessed. (Owner's report 2026-12-11: the menu named the selected preset
 *  but not its window.) Same rule as the phone's `FocusPresets.contextTokens`. */
export function presetContextTokens(row) {
  const block = row && typeof row === "object" && row.windows
    && typeof row.windows === "object" ? row.windows : null;
  const chosen = block && Number.isFinite(block.chosen) && block.chosen > 0 ? Number(block.chosen) : 0;
  const own = row && Number.isFinite(row.context) && row.context > 0 ? Number(row.context) : 0;
  return chosen || own;
}

/** "64K memory" - the stop's own label when the row has one, else tokens / 1024.
 *  "" when the PC names no size. The phone says the same words. */
export function presetMemoryWords(row) {
  const tokens = presetContextTokens(row);
  if (!tokens) return "";
  const stop = row.windows && Array.isArray(row.windows.rungs)
    ? row.windows.rungs.find((r) => r && Number(r.ctx) === tokens && typeof r.label === "string" && r.label)
    : null;
  return `${stop ? stop.label : `${Math.round(tokens / 1024)}K`} memory`;
}

/** The line above the focus presets: which preset is chosen and its memory
 *  size ("In use now: General \u00b7 64K memory"), or "" when none is chosen. */
export function chosenPresetWords(payload) {
  const body = payload && typeof payload === "object" ? payload : {};
  const rows = Array.isArray(body.presets) ? body.presets : [];
  const id = typeof body.chosen_preset === "string" ? body.chosen_preset : "";
  const row = rows.find((r) => r && typeof r === "object" && r.id === id);
  if (!row) return "";
  const title = typeof row.title === "string" && row.title ? row.title : row.id;
  const memory = presetMemoryWords(row);
  return `In use now: ${memory ? `${title} \u00b7 ${memory}` : title}`;
}

export function modelPresetRows(payload) {
  const body = payload && typeof payload === "object" ? payload : {};
  if (body.available === false) return [];
  const rows = Array.isArray(body.presets) ? body.presets : [];
  const chosen = typeof body.chosen_preset === "string" ? body.chosen_preset : "";
  return rows
    .filter((row) => row && typeof row === "object"
      && typeof row.id === "string" && row.id)
    .map((row) => ({
      id: row.id,
      title: typeof row.title === "string" && row.title ? row.title : row.id,
      focus: typeof row.focus === "string" ? row.focus : "",
      chosen: row.id === chosen,
      // Heavy mode is a COST, not a refusal (2026-11-02): the PC has a pooled
      // both-card lane, so the row is a real button and this sentence says what
      // pressing it does. The PC sends its own `heavy_words`.
      heavy: row.heavy_mode === true,
      heavyWords: row.heavy_mode === true
        ? ((typeof row.heavy_words === "string" && row.heavy_words) || HEAVY_PRESET_WORDS)
        : "",
      pending: row.pending === true,
      // The window slider's stops, when this preset has them.
      windows: windowStops(row),
      // The dated live speed, right in the row (owner's request, 2026-11-17):
      // visible without a press, an expand or a hover. The note is the tooltip.
      speedWords: measuredTokSWords(row),
      speedDetail: measuredTokSDetail(row),
    }));
}

/**
 * The personalities the PC offers (`GET /api/manner`): its ten built-ins in
 * its own order, then the owner's saved "My personalities" when there are
 * any. The PC's `personalities` list already carries the saved ones too -
 * each marked `builtin: false` (`jarvis_manner.py` `all_personalities`) - so
 * the split is that flag, and a saved personality is never drawn twice.
 * `current` is the PC's own answer, never the last click. Pure for the same
 * reason as above; a row that carries no id or no name is dropped rather than
 * drawn as an unclickable blank.
 */
export function personalityRows(payload) {
  const body = payload && typeof payload === "object" ? payload : {};
  const current = typeof body.personality === "string" ? body.personality : "";
  const listed = Array.isArray(body.personalities) ? body.personalities : [];
  const builtIn = listed.filter((row) => !(row && typeof row === "object" && row.builtin === false));
  const own = Array.isArray(body.user_personalities) ? body.user_personalities
    : (Array.isArray(body.custom_personalities) ? body.custom_personalities : []);
  const rows = [];
  for (const raw of builtIn) {
    const row = raw && typeof raw === "object" ? raw : {};
    const id = typeof row.id === "string" ? row.id : "";
    if (!id) continue;
    rows.push({
      id,
      title: typeof row.title === "string" && row.title ? row.title : id,
      hint: typeof row.description === "string" ? row.description : "",
      custom: false,
      current: id === current,
    });
  }
  for (const raw of own) {
    const row = raw && typeof raw === "object" ? raw : {};
    const id = typeof row.id === "string" ? row.id : "";
    const name = typeof row.name === "string" && row.name ? row.name : "";
    if (!id || !name) continue;
    rows.push({
      id,
      title: name,
      hint: typeof row.line === "string" ? row.line : "",
      custom: true,
      current: id === current,
    });
  }
  return { rows, current };
}

/** The body one personality click sends: ONE field, never a dial or a mode. */
export function personalitySwitchBody(id) {
  return { personality: String(id || "") };
}

/** The body one model-preset click sends: the preset's own id, plus the ONE
 *  provider id when the Cloud preset asks for one (2026-10-27). With no
 *  provider the body is byte-for-byte what every preset click sent before, so
 *  an older PC and the five local presets are untouched. */
export function modelApplyBody(id, provider, context) {
  const body = { preset: String(id || "") };
  const pid = typeof provider === "string" ? provider.trim() : "";
  if (pid) body.provider = pid;
  // The window slider (2026-12-02): ONE whole number, only ever one of the
  // stops the PC listed. No slider, no field - the body is unchanged.
  if (Number.isInteger(context) && context > 0) body.context = context;
  return body;
}

/** The one plain-words COST of a heavy preset - all three cards at once, and the
 *  everyday/Fast models paused while it runs. It is not a refusal any more
 *  (2026-11-02): the PC's pooled three-card lane exists, so the row is a real
 *  button and this is what it tells the owner before they press it. The PC's
 *  own `heavy_words` wins when it sends one; this is the fallback for an older
 *  PC. The phone carries the same sentence (`FocusPresets.kt` HEAVY_COST). */
export const HEAVY_PRESET_WORDS = "Uses all three cards. The everyday model is paused until you pick another " +
  "preset.";

const cloudText = (value) => (typeof value === "string" ? value.trim() : "");

/**
 * The API services the PC says it is connected to, from `GET /api/presets`'s
 * `cloud` object. PURE, and it invents nothing: a PC that sends no `cloud`
 * object gets an empty list and the menu draws no providers at all.
 *
 * The chosen one is `cloud.provider` - the PC's own word for which service the
 * cloud lane uses. A per-row `chosen` flag is accepted too (the shape the
 * plan wrote first), but the container key wins when both are present, and a
 * click here never marks anything.
 */
export function providerRows(payload) {
  const body = payload && typeof payload === "object" ? payload : {};
  const cloud = body.cloud && typeof body.cloud === "object" ? body.cloud : null;
  if (!cloud) return [];
  const listed = Array.isArray(cloud.providers) ? cloud.providers : [];
  const named = cloudText(cloud.provider);
  const rows = listed
    .filter((row) => row && typeof row === "object" && typeof row.id === "string" && row.id)
    .map((row) => {
      const money = row.money && typeof row.money === "object" ? row.money : null;
      return {
        id: row.id,
        name: cloudText(row.name) || cloudText(row.company) || row.id,
        company: cloudText(row.company),
        host: cloudText(row.host),
        model: cloudText(row.model),
        keySaved: row.key_saved === true,
        ready: row.ready === true,
        why: cloudText(row.why),
        chosen: false,
        money: money ? {
          limit: cloudText(money.limit),
          left: cloudText(money.left),
          reached: money.reached === true,
        } : null,
        keyLine: cloudText(row.key_line),
        keyWhere: cloudText(row.key_where),
      };
    });
  const winner = named || cloudText((listed.find((row) => row && row.chosen === true) || {}).id);
  for (const row of rows) row.chosen = Boolean(winner) && row.id === winner;
  return rows;
}

/** The PC's own escalate switch: `{on, why}` from the same answer. ON only
 *  when the PC sent a literal `true`; anything unreadable is OFF. */
export function cloudEscalate(payload) {
  const body = payload && typeof payload === "object" ? payload : {};
  const cloud = body.cloud && typeof body.cloud === "object" ? body.cloud : null;
  const escalate = cloud && cloud.escalate && typeof cloud.escalate === "object"
    ? cloud.escalate : null;
  return {
    on: Boolean(escalate && escalate.on === true),
    why: cloudText(escalate && escalate.why),
  };
}

/**
 * The "Cloud" row itself, or null when the PC does not offer one. It sits
 * beside the five local presets, with the chosen service's own name when the
 * PC names one; `chosen` comes from `cloud.provider` alone.
 */
export function cloudPresetRow(payload) {
  const body = payload && typeof payload === "object" ? payload : {};
  if (!body.cloud || typeof body.cloud !== "object") return null;
  const providers = providerRows(payload);
  const chosenRow = providers.find((row) => row.chosen) || null;
  return {
    id: "cloud",
    title: "Cloud",
    chosen: Boolean(chosenRow),
    provider: chosenRow ? chosenRow.name : "",
    providers,
    escalate: cloudEscalate(payload),
  };
}

/** The body one escalate click sends: ONE boolean, nothing else. */
export function cloudEscalateBody(on) {
  return { on: on === true };
}

/* ── 3. The roads to the PC (node-tested with a fake window) ─────────────── */

/** The shell's IPC bridge, or null in a plain browser. The HUD page holds no
 *  token (apps security audit M2): with a shell every request goes through
 *  Rust, which adds it. */
export function shellCoreOf(win) {
  try {
    const core = win && win.__TAURI__ && win.__TAURI__.core;
    return core && typeof core.invoke === "function" ? core : null;
  } catch { /* a page with no shell */ }
  return null;
}

/** The header the standing rule asks for on EVERY request: the page's own
 *  `JARVIS.headers()` adds the token when the page has one (a browser), and
 *  `X-Jarvis-Client: hud` is sent either way. Rust's `jarvis_headers()` sends
 *  the same client name on the shell road. */
export function apiHeadersFor(win, extra) {
  const base = extra ? { ...extra } : {};
  const jarvis = win && win.JARVIS;
  if (jarvis && typeof jarvis.headers === "function") return jarvis.headers(base);
  return { "X-Jarvis-Client": "hud", ...base };
}

export function apiUrlFor(win, path) {
  const jarvis = win && win.JARVIS;
  return jarvis && typeof jarvis.url === "function" ? jarvis.url(path) : path;
}

/** A thrown string (Rust) or an Error, said in one plain line. */
export function errorTextOf(error) {
  if (typeof error === "string" && error) return error;
  return (error && error.message) || String(error || "no answer");
}

/** The one reading of a write's answer, on the browser road. */
async function readWriteAnswer(response) {
  let answer = null;
  try { answer = await response.json(); } catch { /* a refusal may be empty */ }
  if (!response.ok) {
    throw new Error((answer && (answer.error || answer.reason))
      || `the PC answered ${response.status}`);
  }
  if (!answer || typeof answer !== "object") {
    throw new Error("the PC answered, but not in a way this menu can read");
  }
  return answer;
}

/** `GET /api/presets`, on whichever road this page has. The shell command is
 *  the page's own `get_focus_presets` (the same answer the page's focus-preset
 *  rail reads); a plain browser reads the route itself. */
export async function readFocusPresetsOnPc(win) {
  const core = shellCoreOf(win);
  if (core) return call("get_focus_presets", {}, "read", win);
  const response = await win.fetch(apiUrlFor(win, "/api/presets"), {
    cache: "no-store", headers: apiHeadersFor(win),
  });
  if (!response.ok) throw new Error(`the PC answered ${response.status}`);
  return response.json();
}

/** `GET /api/manner`: the personalities half. It has its own HUD command
 *  (`hud_personalities`) because this page holds no token (M2) and a read
 *  outside `hud_get`'s fixed list would be refused by the bootstrap. */
export async function readPersonalitiesOnPc(win) {
  const core = shellCoreOf(win);
  if (core) return call("hud_personalities", {}, "read", win);
  const response = await win.fetch(apiUrlFor(win, "/api/manner"), {
    cache: "no-store", headers: apiHeadersFor(win),
  });
  if (!response.ok) throw new Error(`the PC answered ${response.status}`);
  return response.json();
}

/** `POST /api/work/apply {"preset": id}` - ONE card on the PC. In the shell
 *  this is the page's own `apply_focus_preset` command, which is exactly the
 *  route the bootstrap's fetch shim refuses to let a page POST itself. A
 *  provider id rides along for the Cloud preset only, and the command sends
 *  the `provider` key only when one was given.
 *
 *  The shell road goes through the shared budget, like every other road in
 *  this module: `apply_focus_preset` is the command `invoke-budget.js` was
 *  given a 1,250 s budget FOR, and this menu could not reach it while it
 *  called `core.invoke` itself (silent-failure audit 2026-10-27, row 4). */
export async function applyFocusPresetOnPc(win, id, provider, context) {
  const body = modelApplyBody(id, provider, context);
  const core = shellCoreOf(win);
  if (core) return call("apply_focus_preset", body, "action", win);
  const response = await win.fetch(apiUrlFor(win, "/api/work/apply"), {
    method: "POST",
    headers: apiHeadersFor(win, { "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  return readWriteAnswer(response);
}

/** `POST /api/work/cloud-escalate {"on": true|false}` - the owner's escalate
 *  switch (2026-10-27). ON is a loosening and the PC raises its ONE card; OFF
 *  is instant. In the shell this is the HUD's own narrow `hud_cloud_escalate`
 *  command; a plain browser posts the same one-field body itself. */
export async function setCloudEscalateOnPc(win, on) {
  const body = cloudEscalateBody(on);
  const core = shellCoreOf(win);
  if (core) return call("hud_cloud_escalate", { on: body.on }, "action", win);
  const response = await win.fetch(apiUrlFor(win, "/api/work/cloud-escalate"), {
    method: "POST",
    headers: apiHeadersFor(win, { "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  return readWriteAnswer(response);
}

/** `GET /api/cloud/kinds` (2026-12-19, the owner's pick "one setting per
 *  kind"): every kind of cloud help, its level, and a code kind's route and
 *  amount. In the shell the HUD's own narrow `hud_cloud_kinds` command. */
export async function readCloudKindsOnPc(win) {
  const core = shellCoreOf(win);
  if (core) return call("hud_cloud_kinds", {}, "read", win);
  const response = await win.fetch(apiUrlFor(win, "/api/cloud/kinds"), {
    cache: "no-store", headers: apiHeadersFor(win),
  });
  if (!response.ok) throw new Error(`the PC answered ${response.status}`);
  return response.json();
}

/** `GET /api/cloud/never-send` - the owner's never-send list (2026-12-27). */
export async function readNeverOnPc(win) {
  const core = shellCoreOf(win);
  if (core) return call("cloud_never", {}, "read", win);
  const response = await win.fetch(apiUrlFor(win, "/api/cloud/never-send"), {
    cache: "no-store", headers: apiHeadersFor(win),
  });
  if (!response.ok) throw new Error(`the PC answered ${response.status}`);
  return response.json();
}

/** `POST /api/cloud/never-send` - ONE word added (at once) or removed (the
 *  PC raises its card). */
export async function changeNeverOnPc(win, change) {
  const add = typeof change?.add === "string" ? change.add : null;
  const remove = typeof change?.remove === "string" ? change.remove : null;
  const core = shellCoreOf(win);
  if (core) return call("cloud_never_change", { add, remove }, "action", win);
  const response = await win.fetch(apiUrlFor(win, "/api/cloud/never-send"), {
    method: "POST",
    headers: apiHeadersFor(win, { "Content-Type": "application/json" }),
    body: JSON.stringify(add !== null ? { add: [add] } : { remove }),
  });
  return readWriteAnswer(response);
}

/** The body of ONE kind change: `kind` and only the fields given. */
export function cloudKindBody(kind, change) {
  const body = { kind: String(kind || "") };
  for (const key of ["level", "route", "amount"]) {
    if (change && typeof change[key] === "string" && change[key]) body[key] = change[key];
  }
  return body;
}

/** `POST /api/cloud/kinds` - ONE kind. Toward more cloud the PC raises its
 *  ONE card; toward less is instant. The answer is the PC's own. */
export async function setCloudKindOnPc(win, kind, change) {
  const body = cloudKindBody(kind, change);
  const core = shellCoreOf(win);
  if (core) {
    return call("hud_cloud_kind", {
      kind: body.kind, level: body.level || null,
      route: body.route || null, amount: body.amount || null,
    }, "action", win);
  }
  const response = await win.fetch(apiUrlFor(win, "/api/cloud/kinds"), {
    method: "POST",
    headers: apiHeadersFor(win, { "Content-Type": "application/json" }),
    body: JSON.stringify(body),
  });
  return readWriteAnswer(response);
}

/** The kinds list out of one `/api/cloud/kinds` answer, or null. */
export function cloudKindsOf(payload) {
  if (!payload || !Array.isArray(payload.kinds)) return null;
  const words = (list) => (Array.isArray(list) ? list : [])
    .filter((x) => x && typeof x.id === "string")
    .map((x) => ({ id: x.id, words: String(x.words || x.id) }));
  return {
    kinds: payload.kinds.filter((k) => k && typeof k.id === "string"),
    levels: words(payload.levels),
    routes: words(payload.routes),
    amounts: words(payload.amounts),
    why: typeof payload.why === "string" ? payload.why : "",
  };
}

/** The `help` block of `/api/cloud/kinds` - the one main choice, the three
 *  rows and where code goes - or null. Anything unreadable in it is left out,
 *  and no mode reads as chosen unless the PC named one of the offered ones. */
export function cloudHelpOf(payload) {
  const help = payload && typeof payload === "object" ? payload.help : null;
  if (!help || typeof help !== "object" || !Array.isArray(help.modes)) return null;
  const list = (items) => (Array.isArray(items) ? items : [])
    .filter((x) => x && typeof x.id === "string")
    .map((x) => ({ id: x.id, words: cloudText(x.words) || x.id, detail: cloudText(x.detail) }));
  const modes = list(help.modes);
  if (!modes.length) return null;
  const rows = (Array.isArray(help.rows) ? help.rows : [])
    .filter((r) => r && typeof r.id === "string")
    .map((r) => ({ id: r.id, label: cloudText(r.label) || r.id, level: cloudText(r.level),
                   choices: list(r.choices) }));
  return {
    mode: modes.some((m) => m.id === help.mode) ? help.mode : "",
    modes,
    rows,
    codeRoute: cloudText(help.code_route),
    routes: list(help.routes),
    why: cloudText(help.why),
    moved: cloudText(help.moved),
    money: cloudText(help.money),
    lockdown: help.lockdown === true,
    offers: cloudOffersOf(help.offers),
    extra: cloudGroupsOf(help.extra),
    log: (help.log && Array.isArray(help.log.lines) ? help.log.lines : [])
      .map(cloudText).filter(Boolean),
  };
}

/** `help.extra.groups` (2026-12-27): which tool groups may be asked about. */
export function cloudGroupsOf(extra) {
  const groups = extra && Array.isArray(extra.groups) ? extra.groups : [];
  return groups.filter((g) => g && typeof g.id === "string")
    .map((g) => ({ id: g.id, label: cloudText(g.label) || g.id, on: g.on === true,
                   warning: cloudText(g.warning) }));
}

/** `help.offers` (2026-12-27): how often cloud help is offered, what it
 *  can't do and what changed. null from an older PC. */
export function cloudOffersOf(offers) {
  if (!offers || typeof offers !== "object" || !Number.isInteger(offers.a_day)) return null;
  const lines = (items) => (Array.isArray(items) ? items : []).map(cloudText).filter(Boolean);
  const choices = (Array.isArray(offers.choices) ? offers.choices : [])
    .filter((n) => Number.isInteger(n) && n >= 0);
  if (!choices.includes(offers.a_day)) choices.push(offers.a_day);
  choices.sort((a, b) => a - b);
  return {
    aDay: offers.a_day,
    choices,
    paused: (Array.isArray(offers.paused) ? offers.paused : [])
      .filter((p) => p && typeof p.kind === "string")
      .map((p) => ({ kind: p.kind, words: cloudText(p.words) || p.kind })),
    limits: lines(offers.limits),
    news: lines(offers.news),
    month: cloudText(offers.month),
  };
}

/** `POST /api/manner {"personality": id}` - ONE field, no card. */
export async function switchPersonalityOnPc(win, id) {
  const core = shellCoreOf(win);
  if (core) return call("hud_switch_personality", { personality: id }, "action", win);
  const response = await win.fetch(apiUrlFor(win, "/api/manner"), {
    method: "POST",
    headers: apiHeadersFor(win, { "Content-Type": "application/json" }),
    body: JSON.stringify(personalitySwitchBody(id)),
  });
  return readWriteAnswer(response);
}

/* ── 4. The Presets menu (browser only; imported by the page) ─────────────── */

const MENU_ID = "hud-presets-menu";
const STATUS_ID = "hud-presets-status";

function el(doc, tag, className, text) {
  const node = doc.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

/**
 * ONE BOX's [Everything] menu (the owner's pick of 2026-11-30). The One box
 * layout hides every control but Stop and this one, so this menu is the way to
 * all of them. It invents nothing: each row PRESSES a control the page already
 * has (so a row obeys every guard that control has), and a row whose control
 * is missing or hidden is not drawn. Ctrl+K opens and closes it, in One box
 * only and never while Edit HUD is on.
 */
export const ONEBOX_MENU_ID = "hud-onebox-menu";

/** The menu's rows, in order. `null` is a divider. `drawer` opens the right
 *  drawer first, where those cards live in this layout. */
const ONEBOX_ROWS = Object.freeze([
  { label: "Talk", press: '[data-hud-nav="talk"]' },
  { label: "Past conversations", press: "#hud-history-open" },
  { label: "Memory Map", press: '[data-hud-nav="galaxy"]' },
  { label: "Memory Map options", press: "#stage-bar-galaxy-options", view: "brain" },
  { label: "Waiting for you", press: '[data-hud-nav="today"]', drawer: true },
  { label: "Today and reminders", press: '[data-hud-nav="reminders"]', drawer: true },
  { label: "Speed", press: '[data-hud-nav="telemetry"]', drawer: true },
  null,
  { label: "Attach a file", press: "#attach-pick" },
  { label: "AI Mode and personality", presets: true },
  { label: "Open Brain", press: "#hud-open-brain-door", shell: true },
  { label: "Settings", press: "#hud-settings-door" },
  { label: "All controls", press: "#left-toggle" },
  { label: "Edit this layout", press: "#hud-edit-toggle" },
]);

export function mountOneBoxMenu(options = {}) {
  const doc = options.document || globalThis.document;
  const win = options.window || globalThis.window || globalThis;
  const shellPresent = typeof options.shellPresent === "boolean"
    ? options.shellPresent
    : Boolean(globalThis.__TAURI__ && globalThis.__TAURI__.core);
  if (!doc || !doc.body || typeof doc.getElementById !== "function") return null;
  const door = doc.getElementById("hud-onebox-door");
  if (!door || door.dataset.hudOnebox === "1") return null;
  door.dataset.hudOnebox = "1";

  const menu = el(doc, "div", "hud-onebox-menu");
  menu.id = ONEBOX_MENU_ID;
  menu.setAttribute("role", "menu");
  menu.setAttribute("aria-label", "Everything");
  menu.hidden = true;
  doc.body.appendChild(menu);

  const active = () => doc.documentElement.getAttribute("data-hud-preset") === "onebox"
    && doc.body.getAttribute("data-hud-edit") !== "on";

  function close(giveFocusBack) {
    if (menu.hidden) return false;
    menu.hidden = true;
    door.setAttribute("aria-expanded", "false");
    if (giveFocusBack) door.focus();
    return true;
  }

  function run(row) {
    close(false);
    if (row.presets) {
      win.dispatchEvent(new CustomEvent("jarvis:hud-presets-open", { detail: { anchor: door } }));
      return;
    }
    const target = doc.querySelector(row.press);
    if (!target) return;
    target.click();
    if (row.drawer) {
      const rail = doc.getElementById("rail-right");
      const toggle = doc.getElementById("rail-toggle");
      if (rail && toggle && !rail.classList.contains("open")) toggle.click();
      // Again, now the drawer is open, so the card is scrolled into view.
      target.click();
    }
  }

  function render() {
    menu.textContent = "";
    for (const row of ONEBOX_ROWS) {
      if (!row) {
        const rule = el(doc, "div", "");
        rule.setAttribute("role", "separator");
        menu.appendChild(rule);
        continue;
      }
      if (row.shell && !shellPresent) continue;
      if (row.view === "brain" && !doc.getElementById("brain")?.classList.contains("on")) continue;
      if (row.press) {
        const target = doc.querySelector(row.press);
        if (!target || target.hidden) continue;
      }
      const item = el(doc, "button", "", row.label);
      item.type = "button";
      item.setAttribute("role", "menuitem");
      item.addEventListener("click", () => run(row));
      menu.appendChild(item);
    }
  }

  function open() {
    closeHudPopovers(ONEBOX_MENU_ID);
    render();
    menu.hidden = false;
    door.setAttribute("aria-expanded", "true");
    menu.querySelector('[role="menuitem"]')?.focus();
  }

  door.addEventListener("click", () => { if (!close(true)) open(); });
  win.addEventListener("keydown", (event) => {
    if ((event.ctrlKey || event.metaKey) && !event.altKey && !event.shiftKey
        && String(event.key).toLowerCase() === "k" && active()) {
      event.preventDefault();
      if (!close(true)) open();
      return;
    }
    if (menu.hidden) return;
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      close(true);
      return;
    }
    if (event.key === "Tab") { close(false); return; }
    const items = [...menu.querySelectorAll('[role="menuitem"], [role="menuitemradio"]')];
    if (!items.length) return;
    const at = items.indexOf(doc.activeElement);
    let next = null;
    if (event.key === "ArrowDown") next = items[(at + 1) % items.length];
    else if (event.key === "ArrowUp") next = items[(at <= 0 ? items.length : at) - 1];
    else if (event.key === "Home") next = items[0];
    else if (event.key === "End") next = items[items.length - 1];
    if (next) { event.preventDefault(); next.focus(); }
  }, true);
  doc.addEventListener("pointerdown", (event) => {
    if (!menu.hidden && !menu.contains(event.target) && !door.contains(event.target)) close(false);
  }, true);
  // A layout change takes this layout's menu with it.
  win.addEventListener("jarvis:hud-shell", () => close(false));
  registerPopover(ONEBOX_MENU_ID, () => close(false));
  return { open, close: () => close(false), menu };
}

/**
 * Mount the "Presets" menu. The page calls this once; the module wires the
 * rail button and the stage's "Presets" word to the ONE menu, and answers the
 * `jarvis:hud-presets-open` event the other doors send.
 */
export function mountHudPresets(options = {}) {
  const doc = options.document || globalThis.document;
  const win = options.window || globalThis.window || globalThis;
  if (!doc || !doc.body) return null;

  let menu = null;
  // The owner's left-rail Presets button (2026-10-26): the menu's second door,
  // wired in start(). `focusDoor` is whichever door opened the one menu, so
  // Escape and a second click put focus back where it came from.
  let railDoor = null;
  // The stage words row's own Presets word (2026-10-27): the owner's "also add
  // presets as a word in the right order next to the galaxy, approvals,
  // reminders and other menu options". A THIRD door to the same one menu.
  let stageDoor = null;
  let focusDoor = null;
  let statusLine = null;
  // The last line said in the menu, kept so a re-render (which rebuilds the
  // menu's own line element) does not wipe the answer the owner is reading.
  let statusNote = "";

  // The PC's own two lists (2026-10-27). `null` = not read yet, and the menu
  // says that in words rather than drawing an empty section; `pcBusy` holds the
  // ONE in-flight pick per kind, so a double click cannot send two applies.
  let pcPresets = null;   // GET /api/presets answer (or {available:false, why})
  let pcManner = null;    // GET /api/manner answer (or {available:false, why})
  let pcReading = false;
  let pcError = "";
  let pcBusy = { preset: "", personality: "", provider: "", context: 0, kind: "" };
  let pcKinds = null;     // GET /api/cloud/kinds answer, read when the Cloud menu opens
  let pcKindsFailed = false;
  let pcNever = null;     // GET /api/cloud/never-send answer
  // Is the Cloud section's provider submenu open? ONE at a time, and Escape
  // closes it before the menu (2026-10-27).
  let cloudOpen = false;

  /** Tell the page what the PC says about its escalate switch. The chat body's
   *  `cloud_yes` is decided from this, so the page writes it only when the PC's
   *  own answer said on - never from a click in this menu. */
  function sayCloudState() {
    const state = cloudEscalate(pcPresets);
    try {
      win.dispatchEvent(new CustomEvent("jarvis:cloud-escalate", { detail: state }));
    } catch { /* a window without CustomEvent (a fake one in a node test) */ }
    return state;
  }

  // A page-level live line for the menu/dialog results. It is separate from
  // H2's editing bar (which only exists while editing) so a saved layout is
  // reported in normal mode too.
  function ensureStatus() {
    if (statusLine && statusLine.isConnected) return statusLine;
    statusLine = doc.createElement("div");
    statusLine.id = STATUS_ID;
    statusLine.className = "hud-presets-status sr-only";
    statusLine.setAttribute("role", "status");
    statusLine.setAttribute("aria-live", "polite");
    doc.body.appendChild(statusLine);
    return statusLine;
  }

  function announce(text) {
    statusNote = String(text || "");
    const line = ensureStatus();
    line.textContent = statusNote;
    if (menu) {
      const inside = menu.querySelector(".hud-presets-line");
      if (inside) inside.textContent = statusNote;
    }
  }

  /* ── the PC's own presets: two roads, one answer ──────────────────────── */

  // The roads themselves live at the top of this file (`readFocusPresetsOnPc`
  // and friends), so a plain node test can prove what each one sends with a
  // fake window and a fake fetch - no browser needed. Here the mount only
  // keeps the two lists, the one in-flight pick per kind, and the rendering.

  /** Read both lists. The menu keeps whatever it already shows and says it is
   *  reading, so reopening never blanks a list the owner is looking at. */
  function readPcLists() {
    if (pcReading) return;
    pcReading = true;
    pcError = "";
    renderMenu();
    const done = () => {
      pcReading = false;
      renderMenu();
    };
    readFocusPresetsOnPc(win)
      .then((answer) => { pcPresets = answer; sayCloudState(); })
      .catch((error) => {
        pcPresets = null;
        pcError = errorTextOf(error);
        sayCloudState();          // a failed read is not a "yes"
      })
      .then(() => readPersonalitiesOnPc(win))
      .then((answer) => { pcManner = answer; })
      .catch((error) => { pcManner = null; if (!pcError) pcError = errorTextOf(error); })
      .then(done);
  }

  /** ONE model-preset click. A LOCAL preset is the owner's own reversible
   *  click (2026-11-09), so it switches at once and the refetched contract
   *  decides the mark. The PC still raises its ONE `switch_model` card for the
   *  rows that are not a quick switch - the heavy presets (each pauses both
   *  other models as one pooled lane) and the
   *  Cloud row (`change_own_config`) - so this says what to expect from the row
   *  that was pressed, and never marks anything from the click itself.
   *
   *  `provider` is only ever given by the Cloud section: picking a service is
   *  the SAME apply with one more field (2026-10-27). */
  async function pickModelPreset(id, title, provider, context, sizeLabel) {
    if (!id || pcBusy.preset) return;
    pcBusy.preset = id;
    pcBusy.provider = provider || "";
    pcBusy.context = context || 0;
    renderMenu();
    const pressed = modelPresetRows(pcPresets).find((item) => item.id === id);
    const wantsCard = Boolean(provider) || Boolean(pressed && pressed.heavy);
    announce(wantsCard
      ? (provider
        ? `Asked the PC to use ${title || id} for the cloud. Nothing changes until you answer its approval card.`
        : `Asked the PC to apply ${title || id}. It pauses both other models first, so nothing changes until you answer its approval card.`)
      : (context
        ? `Applying ${title || id} at ${sizeLabel || context} on the PC. It switches at once - press another size or preset to switch straight back.`
        : `Applying ${title || id} on the PC. It switches at once - press another preset to switch straight back.`));
    try {
      await applyFocusPresetOnPc(win, id, provider, context);
      pcPresets = await readFocusPresetsOnPc(win).catch(() => pcPresets);
      sayCloudState();
      const row = modelPresetRows(pcPresets).find((item) => item.id === id);
      const chosen = provider
        ? providerRows(pcPresets).some((item) => item.chosen && item.id === provider)
        : Boolean(row && row.chosen);
      announce(chosen
        ? (provider
          ? `Now using ${title || id} for the cloud when it answers there.`
          : `Now using ${row.title}. The PC switched its model and lane.`)
        : `The PC answered, but its own list does not name ${title || id} as chosen - nothing is marked here.`);
    } catch (error) {
      announce(`That did not work: ${errorTextOf(error)}`);
      pcPresets = await readFocusPresetsOnPc(win).catch(() => pcPresets);
      sayCloudState();
    } finally {
      // Cleared on EVERY end: a refused card, an expired one and a failed read
      // all leave the menu usable (2026-10-27 HUD audit P2-3). Only the row
      // that is actually waiting is disabled, and only while it waits.
      pcBusy.preset = "";
      pcBusy.provider = "";
      pcBusy.context = 0;
      renderMenu();
    }
  }

  /** ONE provider click: apply the Cloud preset with this service. It is the
   *  same ONE card every preset raises, and it changes where the owner's words
   *  go, so it is never instant and never marked from here. */
  async function pickCloudProvider(row) {
    if (!row || !row.id || !row.keySaved || !row.ready) return;
    await pickModelPreset("cloud", row.name, row.id);
  }

  /** ONE Cloud help change: the main choice, a row or where code goes. Post
   *  ONCE, then draw from the PC's refetched answer, never from the click. More
   *  cloud raises the PC's ONE card; less is instant. */
  async function setCloudKind(kind, change, label) {
    if (pcBusy.kind) return;
    pcBusy.kind = kind;
    renderMenu();
    announce(`Asked the PC to change ${label}. If that means more cloud, nothing changes until you answer its approval card.`);
    try {
      const answer = await setCloudKindOnPc(win, kind, change);
      const said = answer && typeof answer.message === "string" ? answer.message : "";
      announce(answer && answer.changed
        ? (said || "Saved.")
        : (said || "Nothing was changed."));
    } catch (error) {
      announce(`That did not work: ${errorTextOf(error)}`);
    } finally {
      pcKinds = await readCloudKindsOnPc(win).catch(() => pcKinds);
      pcBusy.kind = "";
      renderMenu();
    }
  }

  /** ONE never-send change, then draw from the PC's refetched list. */
  async function changeNever(change) {
    if (pcBusy.kind) return;
    pcBusy.kind = "never";
    renderMenu();
    if (change.remove) {
      announce("Asked the PC to take it off. Nothing changes until you answer its approval card.");
    }
    try {
      const answer = await changeNeverOnPc(win, change);
      announce(answer && answer.changed ? "Saved." : "Nothing was changed.");
    } catch (error) {
      announce(`That did not work: ${errorTextOf(error)}`);
    } finally {
      pcNever = await readNeverOnPc(win).catch(() => pcNever);
      pcBusy.kind = "";
      renderMenu();
    }
  }

  /** The words and names that never go to a cloud AI. */
  function renderNeverList() {
    const part = el(doc, "div", "hud-cloud-never");
    part.appendChild(el(doc, "p", "hud-presets-head", "Never send to the cloud"));
    const words = pcNever && Array.isArray(pcNever.words) ? pcNever.words : null;
    if (!words) {
      part.appendChild(el(doc, "p", "hud-presets-empty", "Your never-send list could not be read."));
      return part;
    }
    part.appendChild(el(doc, "p", "hud-presets-empty", pcNever.readable === false
      ? "The list cannot be read, so nothing is sent to the cloud until it can."
      : "Names and words the PC never sends, even if you tap Send. Names and contact details are asked about anyway. Atlas Live's cloud voice hears your voice itself, so it cannot be filtered."));
    for (const word of words) {
      const line = el(doc, "div", "hud-presets-check");
      line.appendChild(el(doc, "span", "", word));
      const off = el(doc, "button", "hud-presets-item", "Remove");
      off.type = "button";
      off.setAttribute("aria-label", `Take ${word} off the never-send list`);
      off.addEventListener("click", () => { changeNever({ remove: word }); });
      line.appendChild(off);
      part.appendChild(line);
    }
    const form = el(doc, "div", "hud-presets-check");
    const input = doc.createElement("input");
    input.type = "text";
    input.id = "hud-cloud-never-add";
    input.maxLength = 80;
    input.setAttribute("aria-label", "A name or word to never send");
    input.placeholder = "A name or word";
    const add = el(doc, "button", "hud-presets-item", "Add");
    add.type = "button";
    const go = () => { const w = input.value.trim(); if (w) changeNever({ add: w }); };
    add.addEventListener("click", go);
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); go(); } });
    form.appendChild(input);
    form.appendChild(add);
    part.appendChild(form);
    return part;
  }

  /** ONE personality click: immediate, NO card (wording only - the PC's own
   *  words). The PC's `said` is its switch_ack; the mark comes from the
   *  refetched `personality`, never from this click. */
  async function pickPersonality(id, title) {
    if (!id || pcBusy.personality) return;
    pcBusy.personality = id;
    renderMenu();
    announce(`Switching to ${title || id}...`);
    try {
      const answer = await switchPersonalityOnPc(win, id);
      pcManner = await readPersonalitiesOnPc(win).catch(() => pcManner);
      const said = answer && typeof answer.said === "string" && answer.said
        ? answer.said : `Now speaking as ${title || id}.`;
      announce(said);
    } catch (error) {
      announce(`That did not work: ${errorTextOf(error)}`);
    } finally {
      pcBusy.personality = "";
      renderMenu();
    }
  }

  /* ── the menu itself ─────────────────────────────────────────────────── */

  /** Every door says whether the ONE menu is open: the left-rail Presets
   *  button (2026-10-26) and the stage's own "Presets" word (2026-10-27). One
   *  menu, several controls that must never disagree about it. */
  function sayDoors(open) {
    for (const node of [railDoor, stageDoor]) {
      if (node) node.setAttribute("aria-expanded", open ? "true" : "false");
    }
  }

  function closeMenu(returnToDoor) {
    if (!menu) return;
    menu.hidden = true;
    menu.setAttribute("aria-hidden", "true");
    cloudOpen = false;
    sayDoors(false);
    // Focus goes back to the control that opened the menu - the rail button
    // when the rail button opened it, never a jump across the window.
    if (returnToDoor && focusDoor) focusDoor.focus();
    focusDoor = null;
  }

  function menuItem(text, hint, onPick, extraClass) {
    const button = el(doc, "button", `hud-presets-item${extraClass ? ` ${extraClass}` : ""}`, text);
    button.type = "button";
    button.setAttribute("role", "menuitem");
    if (hint) {
      button.title = hint;
      button.setAttribute("aria-label", `${text}. ${hint}`);
    }
    button.addEventListener("click", async () => {
      try {
        await onPick();
      } catch (error) {
        announce(`That did not work: ${error && error.message ? error.message : error}`);
      }
    });
    return button;
  }

  /** Mark ONE row as the chosen one: a rectangle on screen, and the word in the
   *  accessible name only (the owner's request, 2026-10-31 - "(chosen)" after
   *  every chosen name made the list noisy; a rectangle is what a chosen row
   *  should look like).
   *
   *  The visible label never carries "(chosen)": the state is the
   *  `.hud-presets-item.is-chosen` border drawn by the page's own stylesheet,
   *  and `aria-current="true"` tells a screen reader which row it is. The word
   *  stays in `aria-label`, so a reader still hears it without it being drawn.
   *  One helper for every list here (the model presets, the Cloud row and its
   *  providers, and both personality lists), so they cannot drift apart. */
  function markChosen(button, hintText) {
    button.classList.add("is-chosen");
    button.setAttribute("aria-current", "true");
    const visible = (button.textContent || "").trim();
    const hint = String(hintText || button.title || "").trim();
    button.setAttribute("aria-label",
      hint ? `${visible} (chosen). ${hint}` : `${visible} (chosen)`);
  }

  function section(heading) {
    const box = el(doc, "div", "hud-presets-group");
    const title = el(doc, "p", "hud-presets-head", heading);
    title.setAttribute("role", "presentation");
    box.appendChild(title);
    return box;
  }

  /** One grey plain-words line inside a section (never a control). */
  function note(text, className) {
    return el(doc, "p", className || "hud-presets-empty", text);
  }

  /** A one-line placeholder for a section whose read has not landed yet. */
  function loadingNote(what) {
    return note(pcError
      ? `The PC did not list ${what} (${pcError}).`
      : (pcReading ? `Reading ${what} from the PC...` : `Open the menu again to read ${what}.`));
  }

  /** The nine local-AI focus presets (GET /api/presets), plus the Cloud preset
   *  beside them when the PC offers one. A row is marked chosen ONLY from the
   *  PC's own `chosen_preset` / `cloud.provider`, and the section says the card
   *  rule in words before any click.
   *
   *  A HEAVY PRESET IS A BUTTON WITH ITS COST SAID (2026-11-02). Until the
   *  pooled three-card lane existed the PC answered 409 for it and this menu
   *  drew a dead paragraph instead (contract audit F1, 2026-10-27). The lane is
   *  here, so the row is offered like every other one and the sentence beneath
   *  it says what choosing it does: all three cards, and the other two models
   *  paused while it runs. The same rule the phone follows. */
  function renderModelPresets() {
    // "Focus presets" is the ONE name this feature has everywhere else - the
    // phone's title, Settings, the bar and JARVIS-API (2026-10-27 audit F5).
    const group = section("Focus presets");
    if (pcPresets === null) {
      group.appendChild(loadingNote("its focus presets"));
      return group;
    }
    // The PC's own reason key is `error` (a 503 body); `why` is read too, for
    // the older shape (2026-10-27 audit F8).
    if (pcPresets.available === false) {
      group.appendChild(note(pcPresets.error || pcPresets.why
        || "This PC's Jarvis cannot list presets yet."));
      return group;
    }
    const rows = modelPresetRows(pcPresets);
    const cloud = cloudPresetRow(pcPresets);
    if (!rows.length && !cloud) {
      group.appendChild(note("The PC listed no presets."));
      return group;
    }
    // The selected preset AND its memory size, above the list (owner's report
    // 2026-12-11: the phone's menu named the preset but not its window).
    const inUse = chosenPresetWords(pcPresets);
    if (inUse) {
      const line = note(inUse, "hud-presets-empty hud-presets-inuse");
      line.dataset.presetInUse = "true";
      group.appendChild(line);
    }
    group.appendChild(note("Local presets switch at once when you pick one - pick another to switch straight back. Coding and Medical (they pause both other models first) and Cloud (it changes where your words go) still ask for the PC's ONE approval card."));
    for (const row of rows) {
      const asking = pcBusy.preset === row.id;
      // The PC's dated speed is IN the row (owner's request, 2026-11-17): no
      // press, no expand, no hover. The note rides in the row's tooltip.
      const hint = [row.focus, row.speedDetail].filter(Boolean).join(". ");
      const button = menuItem(
        `${row.title} - ${row.speedWords}${asking ? " - asking..." : ""}`,
        hint,
        () => { pickModelPreset(row.id, row.title); },
      );
      if (row.chosen) markChosen(button, row.focus);
      // The id in the DOM, so a person tabbing through and the tests both see
      // which row a button is - never read back as the chosen state, which is
      // the PC's answer alone.
      button.dataset.preset = row.id;
      // A waiting row is NOT disabled: the click handler's own guard already
      // refuses a second send, and a `disabled` button cannot keep the
      // keyboard focus across the re-render that follows - which is exactly
      // how the owner's Space press ended up on <body> (P2-2). Only the
      // label says it is waiting.
      group.appendChild(button);
      if (row.windows) group.appendChild(renderWindowStops(row));
      if (row.heavy) {
        // What choosing it does, in the PC's own words, UNDER the button - the
        // row stays a real choice (2026-11-02).
        const cost = el(doc, "p", "hud-presets-empty", row.heavyWords);
        cost.dataset.presetCost = row.id;
        group.appendChild(cost);
      }
    }
    if (cloud) group.appendChild(renderCloudRow(cloud));
    return group;
  }

  /** The window slider under a preset that has one (General, 2026-12-02): a
   *  short row of sizes, each a real button. Picking one applies the preset at
   *  that size - the owner's own click, the same route as the row above - and
   *  the mark comes from the PC's own `windows.chosen`, never from the click.
   *  Every stop was measured on this PC; the PC's `words` say what it costs. */
  function renderWindowStops(row) {
    const box = el(doc, "div", "hud-presets-windows");
    box.setAttribute("role", "group");
    box.setAttribute("aria-label", `${row.title} memory size`);
    box.dataset.presetWindows = row.id;
    box.appendChild(note("How much a conversation can hold before it forgets the start. A bigger size is slower. Picking one applies this preset at that size."));
    for (const stop of row.windows.stops) {
      const asking = pcBusy.preset === row.id && pcBusy.context === stop.ctx;
      const button = menuItem(
        `${stop.label}${asking ? " - asking..." : ""}`,
        stop.words,
        () => { pickModelPreset(row.id, row.title, "", stop.ctx, stop.label); },
      );
      // One size of a set, so it is a radio item (the preset rows above are plain
      // items); arrow keys still reach it.
      button.setAttribute("role", "menuitemradio");
      button.setAttribute("aria-checked", stop.chosen ? "true" : "false");
      if (stop.chosen) markChosen(button, stop.words);
      button.dataset.presetWindow = String(stop.ctx);
      box.appendChild(button);
      if (stop.words) {
        const words = el(doc, "p", "hud-presets-empty", stop.words);
        words.dataset.presetWindowWords = String(stop.ctx);
        box.appendChild(words);
      }
    }
    return box;
  }

  /** The one "Cloud" row, after the five. It does NOT apply anything: it opens
   *  the provider submenu. The mark is the PC's `cloud.provider`. */
  function renderCloudRow(cloud) {
    const asking = pcBusy.preset === "cloud";
    const hint = cloud.providers.length
      ? "Choose the API service the cloud turns use"
      : "No API service is connected on this PC yet";
    const button = menuItem(
      `Cloud${cloud.provider ? ` - ${cloud.provider}` : ""}`
        + `${asking ? " - asking..." : ""}${cloudOpen ? " - open" : ""}`,
      hint,
      () => { toggleCloud(!cloudOpen); },
    );
    button.setAttribute("aria-haspopup", "true");
    button.setAttribute("aria-expanded", cloudOpen ? "true" : "false");
    button.setAttribute("aria-controls", "hud-presets-cloud-menu");
    button.dataset.cloudAction = "open";
    if (cloud.chosen) markChosen(button, hint);
    return button;
  }

  function providerState(row) {
    if (row.chosen) return "chosen";
    // The PC's own sentence whenever it sent one, never this page's guess.
    if (!row.keySaved) return row.why || "no key saved on this PC";
    if (row.ready) {
      return row.money && row.money.limit ? `ready - ${row.money.limit} a month` : "ready";
    }
    return row.why || "this PC cannot use it yet";
  }

  /** The Cloud section's provider submenu. Rendered beside the menu (not inside
   *  another group) so `menu.json`-style readers see one flat list, and hidden
   *  until the Cloud row is pressed. Nothing here sends anything: a row that is
   *  not usable is not a button at all. */
  function renderCloudSubmenu(cloud) {
    let box = menu.querySelector("#hud-presets-cloud-menu");
    if (!box) {
      box = el(doc, "div", "hud-presets-submenu");
      box.id = "hud-presets-cloud-menu";
      box.setAttribute("role", "group");
      box.setAttribute("aria-label", "Cloud providers");
    }
    box.textContent = "";
    box.hidden = !cloudOpen;
    if (!cloudOpen) return box;

    box.appendChild(note("One service at a time. Applying one asks the PC for ONE approval card - nothing changes until you answer it."));
    if (!cloud.providers.length) {
      box.appendChild(note("The PC has not listed any API service it is connected to yet. Add the key on your PC, then open this menu again."));
    }
    for (const row of cloud.providers) {
      const state = providerState(row);
      const line = el(doc, "div", "hud-presets-cloud-row");
      if (!row.keySaved) {
        // A key is added on the PC only (rule 3). The PC's own command is
        // offered as selectable text, and this row is NOT an apply.
        const dead = el(doc, "p", "hud-presets-empty", `${row.name} - ${state}.`);
        dead.dataset.provider = row.id;
        line.appendChild(dead);
        if (row.keyLine) {
          const cmd = el(doc, "p", "hud-presets-key", row.keyLine);
          line.appendChild(cmd);
        }
        line.appendChild(note("Add the key on your PC, then open this menu again."));
        box.appendChild(line);
        continue;
      }
      const asking = pcBusy.preset === "cloud" && pcBusy.provider === row.id;
      const hint = [row.host, row.model, state].filter((bit) => bit).join(" - ");
      const button = menuItem(
        `${row.name}${asking ? " - asking..." : ""}`,
        hint,
        () => { pickCloudProvider(row); },
      );
      button.dataset.provider = row.id;
      if (row.chosen) markChosen(button, hint);
      // A service the PC says is not ready is not clickable - the same rule as
      // a heavy preset, and the reason is on the line below it. Waiting is NOT
      // a disabled state: the row keeps the keyboard focus and its own guard.
      if (!row.ready) button.disabled = true;
      line.appendChild(button);
      const words = el(doc, "p", "hud-presets-empty",
        [row.host, state].filter((bit) => bit).join(" - "));
      line.appendChild(words);
      box.appendChild(line);
    }

    box.appendChild(renderCloudHelp());
    box.appendChild(renderNeverList());

    const back = menuItem("Back", "Close the cloud providers",
      () => { toggleCloud(false); });
    back.dataset.cloudAction = "back";
    back.id = "hud-presets-cloud-back";
    box.appendChild(back);
    return box;
  }

  /** CLOUD HELP (2026-12-27): the one main choice, its three rows and where
   *  code goes, drawn from the PC's own `/api/cloud/kinds` answer. */
  function renderCloudHelp() {
    const part = el(doc, "div", "hud-cloud-help");
    part.appendChild(el(doc, "p", "hud-presets-head", "Cloud help"));
    const help = cloudHelpOf(pcKinds);
    if (!help) {
      part.appendChild(el(doc, "p", "hud-presets-empty", pcKindsFailed
        ? "Cloud help could not be read from the PC."
        : "Reading Cloud help from the PC..."));
      return part;
    }
    for (const mode of help.modes) {
      const id = `hud-cloud-help-${mode.id}`;
      const label = el(doc, "label", "hud-presets-check");
      const radio = doc.createElement("input");
      radio.type = "radio";
      radio.name = "hud-cloud-help";
      radio.id = id;
      radio.value = mode.id;
      radio.checked = help.mode === mode.id;
      radio.setAttribute("aria-describedby", `${id}-detail`);
      // The tick is never taken from the click: `setCloudKind` redraws from
      // the PC's refetched answer, so a refused card leaves the old choice.
      radio.addEventListener("change", () => {
        setCloudKind("cloud_help", { level: mode.id }, "Cloud help");
      });
      label.htmlFor = id;
      label.appendChild(radio);
      label.appendChild(el(doc, "span", "", mode.words));
      part.appendChild(label);
      const detail = el(doc, "p", "hud-presets-empty", mode.detail);
      detail.id = `${id}-detail`;
      part.appendChild(detail);
    }
    for (const words of [help.moved, help.why, help.money,
      help.lockdown ? "Lockdown is on, so nothing is sent." : ""]) {
      if (words) part.appendChild(el(doc, "p", "hud-presets-empty", words));
    }
    if (help.offers) part.appendChild(renderCloudOffers(help.offers));
    if (help.extra.length) part.appendChild(renderCloudGroups(help.extra));
    part.appendChild(renderCloudLog(help.log));
    if (!help.rows.length) return part;
    part.appendChild(el(doc, "p", "hud-presets-head", "Advanced"));
    part.appendChild(el(doc, "p", "hud-presets-empty",
      "Turning one up asks you with one approval card; turning it down is at once."));
    const pick = (id, labelText, list, value, onPick) => {
      const wrap = el(doc, "label", "hud-presets-check");
      const select = doc.createElement("select");
      select.id = id;
      for (const opt of list) {
        const o = doc.createElement("option");
        o.value = opt.id;
        o.textContent = opt.words;
        if (opt.id === value) o.selected = true;
        select.appendChild(o);
      }
      select.addEventListener("change", () => { onPick(select.value); });
      wrap.htmlFor = id;
      wrap.appendChild(el(doc, "span", "", labelText));
      wrap.appendChild(select);
      return wrap;
    };
    for (const row of help.rows) {
      part.appendChild(pick(`hud-cloud-row-${row.id}`, row.label, row.choices, row.level,
        (level) => { setCloudKind(row.id, { level }, row.label.toLowerCase()); }));
    }
    if (help.routes.length) {
      part.appendChild(pick("hud-cloud-route", "Code goes to", help.routes, help.codeRoute,
        (route) => { setCloudKind("code", { route }, "where code goes"); }));
    }
    return part;
  }

  /** What went to a cloud AI and what was stopped: no words are kept. */
  function renderCloudLog(lines) {
    const box = doc.createElement("details");
    box.className = "hud-cloud-log";
    box.appendChild(el(doc, "summary", "", "Cloud log"));
    box.appendChild(el(doc, "p", "hud-presets-empty",
      "Each send or stop: time, company, why and cost. Never your words."));
    if (!lines.length) box.appendChild(el(doc, "p", "hud-presets-empty", "Nothing yet."));
    for (const line of lines) box.appendChild(el(doc, "p", "hud-presets-empty", line));
    return box;
  }

  /** Which tool groups Atlas may ask to send (one card per send). */
  function renderCloudGroups(groups) {
    const part = el(doc, "div", "hud-cloud-groups");
    part.appendChild(el(doc, "p", "hud-presets-head", "What tools found"));
    part.appendChild(el(doc, "p", "hud-presets-empty",
      "Say \"ask the cloud about that\". Each send shows the exact words on its own approval "
      + "card. Screenshots, pictures, memory and passwords never go."));
    for (const group of groups) {
      const label = el(doc, "label", "hud-presets-check");
      const box = doc.createElement("input");
      box.type = "checkbox";
      box.id = `hud-cloud-group-${group.id}`;
      box.checked = group.on;
      box.addEventListener("change", () => {
        setCloudKind(`extra_${group.id}`, { level: box.checked ? "on" : "off" }, group.label);
      });
      label.htmlFor = box.id;
      label.appendChild(box);
      label.appendChild(el(doc, "span", "", group.label));
      part.appendChild(label);
      if (group.warning) {
        part.appendChild(el(doc, "p", "hud-presets-empty", `Private: ${group.warning}.`));
      }
    }
    return part;
  }

  /** How often cloud help is offered, what changed and what it can't do. */
  function renderCloudOffers(offers) {
    const part = el(doc, "div", "hud-cloud-offers");
    if (offers.news.length) {
      part.appendChild(el(doc, "p", "hud-presets-head", "New in cloud help"));
      for (const line of offers.news) part.appendChild(el(doc, "p", "hud-presets-empty", line));
      const got = el(doc, "button", "hud-presets-item", "Got it");
      got.type = "button";
      got.id = "hud-cloud-news-seen";
      got.addEventListener("click", () => { setCloudKind("offers_news", { level: "seen" }, "that"); });
      part.appendChild(got);
    }
    const wrap = el(doc, "label", "hud-presets-check");
    const select = doc.createElement("select");
    select.id = "hud-cloud-offers";
    for (const n of offers.choices) {
      const o = doc.createElement("option");
      o.value = String(n);
      o.textContent = n === 0 ? "Never" : `Up to ${n} a day`;
      if (n === offers.aDay) o.selected = true;
      select.appendChild(o);
    }
    select.addEventListener("change", () => {
      setCloudKind("offers_a_day", { level: select.value }, "how often it is offered");
    });
    wrap.htmlFor = select.id;
    wrap.appendChild(el(doc, "span", "", "Offer cloud help"));
    wrap.appendChild(select);
    part.appendChild(wrap);
    for (const paused of offers.paused) {
      const line = el(doc, "div", "hud-presets-check");
      line.appendChild(el(doc, "span", "", `Stopped offering for ${paused.words}: you passed it over.`));
      const again = el(doc, "button", "hud-presets-item", "Offer again");
      again.type = "button";
      again.addEventListener("click", () => {
        setCloudKind("offers_resume", { level: paused.kind }, paused.words);
      });
      line.appendChild(again);
      part.appendChild(line);
    }
    if (offers.month) part.appendChild(el(doc, "p", "hud-presets-empty", offers.month));
    const limits = doc.createElement("details");
    limits.appendChild(el(doc, "summary", "", "What cloud help can't do"));
    for (const line of offers.limits) limits.appendChild(el(doc, "p", "hud-presets-empty", line));
    part.appendChild(limits);
    return part;
  }

  /** Open or close the ONE provider submenu, and put focus where the state
   *  says it goes: into the submenu when it opens, back on the Cloud row when
   *  it closes (so a keyboard user is never dropped on <body>). */
  function toggleCloud(open) {
    cloudOpen = Boolean(open);
    if (cloudOpen) {
      pcKindsFailed = false;
      readCloudKindsOnPc(win)
        .then((answer) => { pcKinds = answer; renderMenu(); })
        .catch(() => { pcKinds = null; pcKindsFailed = true; renderMenu(); });
      readNeverOnPc(win)
        .then((answer) => { pcNever = answer; renderMenu(); })
        .catch(() => { pcNever = null; renderMenu(); });
    }
    renderMenu();
    if (!menu) return;
    const target = cloudOpen
      ? menu.querySelector("#hud-presets-cloud-menu .hud-presets-item:not([disabled]), #hud-presets-cloud-back")
      : menu.querySelector('[data-cloud-action="open"]');
    if (target && typeof target.focus === "function") target.focus();
  }

  /** Jarvis's ten personalities (GET /api/manner), then the owner's own
   *  "My personalities" as their own section when there are any. A click is
   *  immediate - no card - and the mark comes from the PC's own `personality`. */
  function renderPersonalities() {
    const group = section("Personality");
    if (pcManner === null) {
      group.appendChild(loadingNote("its personalities"));
      return group;
    }
    if (pcManner.available === false) {
      group.appendChild(note(pcManner.why || "This PC's Jarvis cannot list its personalities yet."));
      return group;
    }
    const { rows } = personalityRows(pcManner);
    const builtIns = rows.filter((row) => !row.custom);
    if (!builtIns.length) {
      group.appendChild(note("The PC listed no personalities."));
      return group;
    }
    group.appendChild(note("Switching is immediate: it changes how Atlas talks and asks for no card."));
    for (const row of builtIns) {
      const asking = pcBusy.personality === row.id;
      const button = menuItem(
        `${row.title}${asking ? " - switching..." : ""}`,
        row.hint,
        () => { pickPersonality(row.id, row.title); },
      );
      // The chosen personality wears the SAME rectangle a chosen preset does
      // (owner's ask, 2026-11-09: "instead of being highlighted like the
      // preset, the current personality choice shows current in writing").
      if (row.current) markChosen(button, row.hint);
      button.dataset.personality = row.id;
      group.appendChild(button);
    }
    return group;
  }

  /** The owner's saved personalities, only when the PC says there are any. */
  function renderMyPersonalities() {
    if (pcManner === null || pcManner.available === false) return null;
    const { rows } = personalityRows(pcManner);
    const own = rows.filter((row) => row.custom);
    if (!own.length) return null;
    const group = section("My personalities");
    for (const row of own) {
      const asking = pcBusy.personality === row.id;
      const button = menuItem(
        `${row.title}${asking ? " - switching..." : ""}`,
        row.hint,
        () => { pickPersonality(row.id, row.title); },
      );
      // The chosen personality wears the SAME rectangle a chosen preset does
      // (owner's ask, 2026-11-09: "instead of being highlighted like the
      // preset, the current personality choice shows current in writing").
      if (row.current) markChosen(button, row.hint);
      button.dataset.personality = row.id;
      group.appendChild(button);
    }
    return group;
  }

  /** A stable identity for one menu control, so a rebuild can put the keyboard
   *  focus back on the SAME row instead of dropping it on <body> (2026-10-27
   *  HUD audit P2-2). Built from the row's own DATA, never from its position
   *  and never from its visible text: a row that becomes the chosen one
   *  after the PC answers is still the same row, and using its text as the key
   *  lost the focus on exactly the action the owner had just taken. */
  function focusKey(node) {
    if (!node || !node.dataset) return "";
    const data = node.dataset;
    const stable = [
      data.preset ? `preset:${data.preset}` : "",
      data.personality ? `personality:${data.personality}` : "",
      data.provider ? `provider:${data.provider}` : "",
      data.cloudAction ? `cloud:${data.cloudAction}` : "",
      node.id ? `id:${node.id}` : "",
    ].filter(Boolean);
    if (stable.length) return stable.join("\u0001");
    return `text:${(node.textContent || "").trim()}`;
  }

  function renderMenu() {
    if (!menu) return;
    const scroll = menu.querySelector(".hud-presets-scroll");
    if (!scroll) return;
    const active = doc.activeElement;
    const hadFocus = Boolean(active && scroll.contains(active));
    const key = hadFocus ? focusKey(active) : "";
    scroll.textContent = "";
    // AI choices only (2026-11-30, the owner's choice 1A): the nine local-AI
    // focus presets, the Cloud preset and its provider submenu when the PC
    // offers one, and the personalities. Screen layouts live in Edit HUD.
    scroll.appendChild(renderModelPresets());
    const cloud = cloudPresetRow(pcPresets);
    if (cloud) scroll.appendChild(renderCloudSubmenu(cloud));
    scroll.appendChild(renderPersonalities());
    const ownPersonalities = renderMyPersonalities();
    if (ownPersonalities) scroll.appendChild(ownPersonalities);
    // Where the layouts went, said once and quietly, for the owner who last
    // saw them here.
    scroll.appendChild(el(doc, "p", "hud-presets-where",
      "Looking for screen layouts? Press Edit HUD."));

    const line = el(doc, "p", "hud-presets-line", statusNote);
    line.setAttribute("role", "status");
    line.setAttribute("aria-live", "polite");
    scroll.appendChild(line);

    // Put the keyboard back where it was when the rebuild replaced the row it
    // was on. `preventScroll` because the list has not been measured yet and
    // the menu is already placed. Never while the menu is closed: focus must
    // not be moved into a hidden control.
    if (key && !menu.hidden) {
      const again = [...scroll.querySelectorAll('[role="menuitem"], input, button')]
        .find((node) => focusKey(node) === key);
      if (again && !again.disabled && typeof again.focus === "function") {
        try { again.focus({ preventScroll: true }); } catch { again.focus(); }
      }
    }
    // The PC's lists land after the menu is placed and make it taller, so an
    // open menu is placed again or its lower rows can sit below the window.
    placeMenu();
  }

  function ensureMenu() {
    if (menu && menu.isConnected) return menu;
    menu = doc.createElement("div");
    menu.id = MENU_ID;
    menu.className = "hud-presets-menu";
    menu.hidden = true;
    menu.setAttribute("role", "menu");
    menu.setAttribute("aria-label", "Presets");
    const head = el(doc, "p", "hud-presets-title", "Presets");
    const scroll = el(doc, "div", "hud-presets-scroll");
    const close = el(doc, "button", "hud-presets-close", "Close");
    close.type = "button";
    close.setAttribute("aria-label", "Close the presets menu");
    close.addEventListener("click", () => closeMenu(true));
    menu.append(head, scroll, close);
    doc.body.appendChild(menu);
    menu.addEventListener("keydown", onMenuKeyDown);
    // Escape closes the menu wherever the focus is (2026-10-27; hud.mjs at
    // 150% DPI caught it): the menu's own keydown only fires while a menu item
    // holds focus, and opening reads the PC's lists and re-renders the list,
    // which can leave focus on the page - so Escape closed nothing, the next
    // press on either door closed it instead, and the reveal check failed. A
    // capture listener sees Escape first.
    doc.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || !menu || menu.hidden) return;
      event.preventDefault();
      // ONE Escape, ONE owner (P3-1 of the same audit): without this the same
      // key also closed the open left/right drawer and left HUD edit mode, and
      // the focus return then targeted a control sliding off-screen.
      event.stopPropagation();
      // The provider submenu is the inner thing: it closes first, the menu
      // second (2026-10-27).
      if (cloudOpen) { toggleCloud(false); return; }
      closeMenu(true);
    }, true);
    doc.addEventListener("pointerdown", (event) => {
      if (!menu || menu.hidden) return;
      const target = event.target;
      // The DOORS are outside the menu but must not dismiss it: the click is
      // the toggle, and dismissing on pointerdown first would turn a second
      // click on a door into close-then-reopen.
      if (!railDoor) railDoor = doc.getElementById("rail-presets");
      if (!stageDoor) stageDoor = doc.getElementById("stage-presets");
      const aiDoor = doc.getElementById("hud-ai-mode-door");
      if (menu.contains(target)
        || (aiDoor && aiDoor.contains(target))
        || (railDoor && railDoor.contains(target))
        || (stageDoor && stageDoor.contains(target))) return;
      closeMenu(false);
    }, true);
    return menu;
  }

  function onMenuKeyDown(event) {
    if (!menu || menu.hidden) return;
    const items = [...menu.querySelectorAll('[role="menuitem"], [role="menuitemradio"]')].filter((node) => !node.disabled);
    if (event.key === "Escape") {
      event.preventDefault();
      event.stopPropagation();
      if (cloudOpen) { toggleCloud(false); return; }
      closeMenu(true);
      return;
    }
    if (event.key === "ArrowDown" || event.key === "ArrowUp") {
      event.preventDefault();
      const at = items.indexOf(doc.activeElement);
      const step = event.key === "ArrowDown" ? 1 : -1;
      const next = items[(at + step + items.length) % items.length] || items[0];
      if (next) next.focus();
    }
  }

  /** The menu's own width, and the smallest gap kept from the window's edges.
   *  ONE number for the CSS (`min(352px, calc(100vw - 16px))`) and for this
   *  placement - they used to disagree by 8px (P3-6 of the HUD audit). */
  const MENU_WIDTH = 352;
  const MENU_GAP = 8;

  /** Place the open menu beside/under its door, INSIDE the window.
   *
   *  The vertical clamp is the fix for P2-1: the menu used to open at
   *  `rect.bottom + 6` with a `72vh` max-height, so from the rail in the Studio
   *  shell its bottom (and its Close button) landed ~96px BELOW an 820px
   *  window. There is no bottom clamp in CSS for a fixed box, so it is done
   *  here, from the real measured height, and again on resize and on a shell
   *  change (P3-4). */
  function placeMenu() {
    if (!menu || menu.hidden) return;
    const rect = focusDoor && typeof focusDoor.getBoundingClientRect === "function"
      ? focusDoor.getBoundingClientRect()
      : { left: 16, right: 16, bottom: 40 };
    const viewportWidth = Number(win.innerWidth) || MENU_WIDTH + (MENU_GAP * 2);
    const viewportHeight = Number(win.innerHeight) || 0;
    const width = Math.min(MENU_WIDTH, Math.max(240, viewportWidth - 16));
    // Under the door it belongs to: the rail button answers in the left
    // column, every other door under its own left edge.
    const left = focusDoor === railDoor
      ? Math.max(MENU_GAP, Math.min(viewportWidth - width - MENU_GAP, rect.right + MENU_GAP))
      : Math.max(MENU_GAP, Math.min(viewportWidth - width - MENU_GAP, rect.left));
    const height = menu.offsetHeight || 0;
    const below = Math.round(rect.bottom + 6);
    const top = viewportHeight
      ? Math.max(MENU_GAP, Math.min(below, viewportHeight - height - MENU_GAP))
      : Math.max(MENU_GAP, below);
    menu.style.left = `${Math.round(left)}px`;
    menu.style.top = `${Math.round(top)}px`;
  }

  function openMenu(anchor) {
    if (!railDoor) railDoor = doc.getElementById("rail-presets");
    if (!stageDoor) stageDoor = doc.getElementById("stage-presets");
    // §2.1 (2026-11-09): one popover at a time. Opening the Presets menu shuts
    // the Current Models and Faces panels (and the page's Galaxy Options), so
    // no second panel is ever left painted beside this one.
    closeHudPopovers(MENU_ID);
    ensureMenu();
    // A reopen is a new intent: whatever was in flight last time does not get
    // to leave the rows disabled (P2-3).
    pcBusy = { preset: "", personality: "", provider: "", context: 0, kind: "" };
    cloudOpen = false;
    renderMenu();
    // Read the PC's two lists each time the menu opens: the chosen preset and
    // the current personality can be changed from the Settings window or the
    // bar, and this menu must never show yesterday's answer as today's. The
    // cached copy stays on screen while the read is in flight.
    readPcLists();
    // Which control opened it decides where the ONE menu appears: beside the
    // rail button when the rail button asked (2026-10-26), so a click in the
    // left column is answered in the left column, not at the far corner. With
    // no anchor it opens under the stage's "Presets" word.
    focusDoor = (anchor && anchor.getBoundingClientRect) ? anchor : stageDoor;
    // Visible FIRST, then measured and placed: an offsetHeight of 0 would put
    // the Close button back off-screen.
    menu.hidden = false;
    menu.setAttribute("aria-hidden", "false");
    placeMenu();
    sayDoors(true);
    const first = menu.querySelector('[role="menuitem"]');
    if (first) first.focus();
  }

  /* ── mount ───────────────────────────────────────────────────────────── */

  function start() {
    // Every door dispatches the SAME event, carrying itself as the anchor, so
    // all of them go through this one listener and there is still exactly one
    // Presets menu.
    win.addEventListener("jarvis:hud-presets-open", (event) => {
      if (menu && !menu.hidden) closeMenu(true);
      else openMenu(event && event.detail ? event.detail.anchor : null);
    });
    // Keep the open menu inside the window when the window or the shell
    // changes (P3-4): it is position:fixed with coordinates computed at open
    // time, so a resize or a shell switch used to leave it hanging at the old
    // spot - and the rail door sliding off-canvas with aria-expanded still
    // true. Re-place while it is open; nothing is closed for the owner.
    win.addEventListener("resize", () => { if (menu && !menu.hidden) placeMenu(); });
    win.addEventListener("jarvis:hud-shell", () => { if (menu && !menu.hidden) placeMenu(); });
    // The door itself: a click on the rail button opens (or closes) the one
    // menu, beside the button that was clicked. The dataset
    // mark stops a second mount wiring a second handler - two handlers would
    // toggle twice, which reads as "the button does nothing".
    railDoor = doc.getElementById("rail-presets");
    if (railDoor && railDoor.dataset.hudPresets !== "1") {
      railDoor.dataset.hudPresets = "1";
      railDoor.addEventListener("click", () => {
        win.dispatchEvent(new CustomEvent("jarvis:hud-presets-open", {
          detail: { anchor: railDoor },
        }));
      });
    }
    // The stage's own "Presets" word (2026-10-27): the owner's "also add
    // presets as a word in the right order next to the galaxy, approvals,
    // reminders and other menu options". The same door, the same ONE menu and
    // the same event - only a third control can ask for it, so a click there
    // opens/closes the one menu and never a second copy of it.
    stageDoor = doc.getElementById("stage-presets");
    if (stageDoor && stageDoor.dataset.hudPresets !== "1") {
      stageDoor.dataset.hudPresets = "1";
      stageDoor.addEventListener("click", () => {
        win.dispatchEvent(new CustomEvent("jarvis:hud-presets-open", {
          detail: { anchor: stageDoor },
        }));
      });
    }
    // §2.1 (2026-11-09): this menu is one of the popovers that must shut when
    // any other opens. Registered here so `closeHudPopovers` can reach it from
    // anywhere (the Current Models panel, the Faces panel, the page, a test).
    registerPopover(MENU_ID, () => {
      if (!menu || menu.hidden) return false;
      closeMenu(false);
      return true;
    });
    const controller = {
      open: openMenu,
      close: () => closeMenu(false),
      menu: () => menu,
    };
    try { globalThis.__jarvisHudPresets = controller; } catch { /* ignore */ }
    return controller;
  }

  return start();
}

/* ── 4b. ONE popover at a time (2026-11-09, Gemini UI review §2.1) ───────── */

/** The page's own Galaxy Options panel's doors. The review's Fig 14 caught
 *  that panel painted over the layout buttons; shutting it needs its four
 *  doors to drop `aria-expanded` too, or a door says "open" over a hidden
 *  panel. This module only closes it - the page still owns opening it. */
const GALAXY_DOOR_IDS = Object.freeze([
  "rail-galaxy-options", "dock-galaxy-options",
  "stage-galaxy-options", "stage-bar-galaxy-options",
]);

/** Every popover this module owns, by id, so ONE call can shut them all. */
const POPOVER_CLOSERS = new Map();

/** Register one of this module's popovers. Returns a function that forgets it. */
function registerPopover(id, closer) {
  POPOVER_CLOSERS.set(String(id), closer);
  return () => POPOVER_CLOSERS.delete(String(id));
}

/**
 * §2.1's MUTUAL-EXCLUSION RULE, as one helper any caller may use: opening any
 * menu or popover first closes any other one that is open (the Fig 14
 * collision - a panel painted over the control it was opened from).
 *
 * It shuts every popover THIS module owns (the Presets menu, the Current
 * Models panel and the Faces panel), the page's own Galaxy Options panel by
 * its id, and then says so on the window as `jarvis:hud-close-popovers` with
 * `{ except, closed }` - the hook the page's remaining popovers can listen
 * for. `except` names the popover that is opening and must stay open.
 *
 * Returns the ids it actually closed. It never throws: a node test may call
 * it with no document at all, and a page without one of these popovers simply
 * has nothing to close.
 */
export function closeHudPopovers(except) {
  const keep = typeof except === "string" ? except : "";
  const closed = [];
  for (const [id, close] of [...POPOVER_CLOSERS]) {
    if (id === keep) continue;
    try {
      if (close() === true) closed.push(id);
    } catch { /* a fake document in a node test */ }
  }
  try {
    const doc = globalThis.document;
    const panel = doc && keep !== "galaxy-options" ? doc.getElementById("galaxy-options") : null;
    if (panel && !panel.hidden) {
      panel.hidden = true;
      panel.setAttribute("aria-hidden", "true");
      for (const id of GALAXY_DOOR_IDS) {
        const door = doc.getElementById(id);
        if (door) door.setAttribute("aria-expanded", "false");
      }
      closed.push("galaxy-options");
    }
  } catch { /* no page */ }
  try {
    globalThis.dispatchEvent(new CustomEvent("jarvis:hud-close-popovers", {
      detail: { except: keep, closed: closed.slice() },
    }));
  } catch { /* a window without CustomEvent */ }
  return closed;
}

/* ── 5. The Current Models panel (the owner's ask, 2026-10-26) ───────────── */

/**
 * The three reads behind the panel, in the order it shows them. All three are
 * on `hud_proxy.rs`'s fixed read list (`allowed_get`), so in the desktop shell
 * the bootstrap's fetch shim sends each one to `hud_get` with Rust's token; in
 * a plain browser they are the routes themselves, with the page's own
 * `X-Jarvis-Client: hud` header. `/api/models` was NOT on the list before this
 * panel: it is read-only model facts, never a switch (`/api/models/switch`
 * stays refused, and so does every other write).
 */
export const CURRENT_MODELS_READS = ["/api/models", "/api/status", "/api/presets"];

/** One GET of one HUD read, on whichever road this page has. Throws with a
 *  plain sentence; the caller turns that into "the PC did not answer". */
export async function readHudPath(win, path) {
  const response = await win.fetch(apiUrlFor(win, path), {
    cache: "no-store",
    headers: apiHeadersFor(win),
  });
  if (!response.ok) throw new Error(`the PC answered ${response.status}`);
  return response.json();
}

/**
 * Read the panel's three facts from the PC. Each read settles on its own, so
 * one route the PC cannot answer (an older backend with no `/api/models`, or a
 * failed status) leaves the other two sections telling the truth instead of
 * blanking the whole panel. Nothing here is retried, guessed or cached.
 */
export async function readCurrentModelsOnPc(win) {
  const settled = (path) => readHudPath(win, path).then(
    (value) => ({ ok: true, value }),
    (error) => ({ ok: false, error: errorTextOf(error) }),
  );
  const answers = await Promise.all(CURRENT_MODELS_READS.map(settled));
  return { models: answers[0], status: answers[1], presets: answers[2] };
}

const objectOf = (value) => (value && typeof value === "object" && !Array.isArray(value)
  ? value : {});
const stringOf = (value) => (typeof value === "string" ? value.trim() : "");
const numberOrNull = (value) => (typeof value === "number" && Number.isFinite(value)
  ? value : null);

/** The one sentence the owner asked for, exactly, when the PC names nothing. */
export const NO_MODEL_IN_MEMORY = "The PC did not say any model is in memory right now.";

/** `No preset chosen yet - the PC routes on its own.`, with an em dash. */
export const NO_PRESET_CHOSEN = "No preset chosen yet \u2014 the PC routes on its own.";

/**
 * The panel's three read sections, in plain words, from the PC's own answers.
 * PURE: no DOM, no fetch, no clock - so every honest empty state is proved in
 * node, and the panel itself only places these lines.
 *
 * Each section is a list of `{text, dim}` lines: `dim` is an absence or a
 * refusal (the panel draws it in the page's grey "empty" style), not a fact.
 * A fact is only ever built from a field the PC actually sent.
 */
export function currentModelsWords(reads) {
  return {
    answering: answeringWords(reads && reads.models, reads && reads.status, reads && reads.presets),
    loaded: loadedWords(reads && reads.models),
    focus: focusWords(reads && reads.presets),
  };
}

function answeringWords(models, status, presets) {
  const lines = [];
  if (!models || !models.ok) {
    lines.push({ text: "The PC did not answer when asked which model is answering.", dim: true });
    return lines;
  }
  const body = objectOf(models.value);
  const recorded = stringOf(body.current);
  const previous = stringOf(body.previous);
  // The model the chosen focus preset runs is what answers (the top chip says
  // the same). The models route only keeps the LAST model SWITCH it was told
  // about, which a preset apply or a restart can leave behind (the owner's
  // field report, 2026-12-05: this panel said gemma4 while another model was
  // answering). So the preset's model wins when there is one.
  const pbody = presets && presets.ok ? objectOf(presets.value) : {};
  const chosenModel = stringOf(pbody.chosen_preset) ? stringOf(pbody.chosen_model) : "";
  // 2026-12-08: the PC also READS the lane. When it says the chosen preset's
  // model is not what is loaded (`answering.matches === false`), the model it
  // names is the one answering and the panel says that, with the reason - the
  // owner saw General on screen while the 9B answered.
  const ans = objectOf(pbody.answering);
  const fellBack = ans.matches === false && stringOf(ans.model) !== "" && chosenModel !== "";
  const fromPreset = fellBack ? stringOf(ans.model) : chosenModel;
  const current = fromPreset || recorded;
  if (current) lines.push({ text: current, dim: false });
  else lines.push({ text: "The PC did not name a model it is answering with.", dim: true });
  if (fellBack) {
    lines.push({
      text: `Your chosen preset is set to ${chosenModel}, but it is not loaded, so ${current} is answering instead.`,
      dim: false,
    });
  }
  if (!fellBack && fromPreset && recorded && recorded !== fromPreset) {
    lines.push({ text: `The last model switch recorded was ${recorded}.`, dim: true });
  } else if (!fellBack && previous && previous !== current) {
    lines.push({ text: `Before that: ${previous}`, dim: true });
  }
  const fallback = status && status.ok ? stringOf(objectOf(status.value).default_model) : "";
  if (current && fallback && fallback !== current) {
    lines.push({ text: `The PC's default model is ${fallback}.`, dim: true });
  } else if (current && status && !status.ok) {
    lines.push({
      text: "The PC did not answer when asked for its status, so whether it has a "
        + "different default model is unknown.",
      dim: true,
    });
  }
  return lines;
}

function loadedWords(models) {
  if (!models || !models.ok) {
    return [{ text: "The PC did not answer when asked what is loaded.", dim: true }];
  }
  const offload = objectOf(objectOf(models.value).offload);
  const rows = (Array.isArray(offload.models) ? offload.models : [])
    .filter((row) => row && typeof row === "object");
  if (offload.available === false || !rows.length) {
    return [{ text: NO_MODEL_IN_MEMORY, dim: true }];
  }
  return rows.map((row) => {
    const name = stringOf(row.name) || "(the PC did not name it)";
    const size = numberOrNull(row.size_mb);
    const vram = numberOrNull(row.vram_mb);
    const onGpu = numberOrNull(row.on_gpu_percent);
    const bits = [];
    if (size !== null) bits.push(`${size} MB in memory`);
    if (vram !== null) bits.push(`${vram} MB of that on the graphics card`);
    if (onGpu !== null) bits.push(`${onGpu}% on the GPU`);
    return { text: bits.length ? `${name} \u2014 ${bits.join(", ")}` : name, dim: false };
  });
}

function focusWords(presets) {
  if (!presets || !presets.ok) {
    return [{ text: "The PC did not answer when asked which focus preset is chosen.", dim: true }];
  }
  const body = objectOf(presets.value);
  if (body.available === false) {
    // The PC's own reason key is `error` (a 503 body); `why` is the older
    // shape and is still read (2026-10-27 audit F8).
    return [{ text: stringOf(body.error) || stringOf(body.why)
      || "This PC's Jarvis cannot list focus presets.", dim: true }];
  }
  const chosen = stringOf(body.chosen_preset);
  if (!chosen) return [{ text: NO_PRESET_CHOSEN, dim: false }];
  const rows = Array.isArray(body.presets) ? body.presets : [];
  const row = rows.find((item) => item && typeof item === "object" && item.id === chosen);
  const title = (row && stringOf(row.title)) || chosen;
  const model = stringOf(body.chosen_model) || (row && stringOf(row.model)) || "";
  return [{
    text: model ? `Chosen focus preset: ${title} (${model})` : `Chosen focus preset: ${title}`,
    dim: false,
  }];
}

const PANEL_ID = "current-models-panel";

function nodeOf(doc, tag, className, text) {
  const made = doc.createElement(tag);
  if (className) made.className = className;
  if (text !== undefined) made.textContent = text;
  return made;
}

/**
 * Mount the Current Models panel and the two doors that open it (2026-10-27).
 * The page calls this once.
 *
 * THE DOORS ARE THE MODEL NAME ITSELF: the stage bar's chip (`#chip-model-door`,
 * visible in five of six shells) and Ambient's top-left pill
 * (`#chip-model-door-ambient`, because the bar's chip is display:none in that
 * shell - P1-2 of the HUD audit). Both are plain buttons that only open the one
 * panel; `#current-models` and its separate button are gone.
 *
 * WHAT IT IS: one READ of the PC's own model facts, plus the SAME lane route
 * the compact lane dropdown in that slot always offered. Clicking a route
 * clicks the page's own `#lanes .lane` button - so `S.lane`, the chip, the
 * Cloud button and the chat body all move exactly as they did before - and the
 * mark is then read back off `#lanes`, never set from the click. There is no
 * POST, no command, no approval card, no model switch and no new route.
 *
 * WHEN THE PC DOES NOT ANSWER: each of the three sections says so in its own
 * words and changes nothing; no value is invented.
 */
export function mountCurrentModels(options = {}) {
  const doc = options.document || globalThis.document;
  const win = options.window || globalThis.window || globalThis;
  if (!doc || !doc.body) return null;
  const DOOR_IDS = ["chip-model-door", "chip-model-door-ambient"];
  const doors = DOOR_IDS.map((id) => doc.getElementById(id)).filter(Boolean);
  if (!doors.length) return null;
  if (doors.some((door) => door.dataset.currentModels === "1")) {
    return globalThis.__jarvisCurrentModels || null;
  }

  let panel = null;
  let reading = false;
  let readings = null;
  // Which door opened it, so Escape and Close put focus back where it came
  // from - the Ambient pill's door when Ambient opened it (P2-6).
  let openedFrom = null;
  const lanesBox = () => doc.getElementById("lanes");

  /** The page's own lane buttons, as the panel's routes: one source of truth,
   *  re-read every render so a lane `renderLanes()` added or removed shows up
   *  here and the pressed mark is the PAGE's, never this panel's. */
  function routeRows() {
    const box = lanesBox();
    const buttons = box ? Array.from(box.querySelectorAll(".lane")) : [];
    return buttons.map((source) => {
      const label = source.querySelector("span");
      const tag = source.querySelector(".tag");
      return {
        lane: source.dataset.lane || "",
        label: (label && label.textContent) || source.dataset.lane || "",
        tag: (tag && tag.textContent) || "",
        pressed: source.getAttribute("aria-pressed") === "true",
        source,
      };
    });
  }

  function section(heading) {
    const group = nodeOf(doc, "div", "hud-presets-group");
    group.appendChild(nodeOf(doc, "p", "hud-presets-head", heading));
    return group;
  }

  function line(parent, text, dim) {
    parent.appendChild(nodeOf(doc, "p", dim ? "hud-presets-empty" : "hud-models-fact", text));
  }

  function renderRoutes(group) {
    line(group, "The next message only: it raises no card and switches no model.", true);
    line(group, "To change the model itself instead, open the Presets menu - that asks ONE card.", true);
    // The cloud is no longer a mode in this list (2026-10-27): it is the rail's
    // Cloud button and the Presets menu's Cloud section, and saying so here is
    // the one place the owner would look for it.
    line(group, "For the cloud, use the rail's Cloud button or the Presets menu's Cloud section.", true);
    const rows = routeRows();
    if (!rows.length) {
      line(group, "This page has no lanes to route, so there is nothing to choose here.", true);
      return;
    }
    for (const row of rows) {
      const button = nodeOf(doc, "button", "hud-presets-item hud-models-route");
      button.type = "button";
      button.dataset.lane = row.lane;
      button.setAttribute("aria-pressed", row.pressed ? "true" : "false");
      if (row.pressed) button.title = "The next message goes this way now.";
      button.appendChild(nodeOf(doc, "span", "", row.label));
      if (row.tag) button.appendChild(nodeOf(doc, "span", "tag", row.tag));
      button.addEventListener("click", () => {
        const again = routeRows().find((item) => item.lane === row.lane);
        if (!again) return;
        // The PAGE's button does the routing; this panel only asked for it.
        again.source.click();
        // Re-read #lanes after the page has repainted it: the mark follows the
        // page's own aria-pressed, so a route that the page refused cannot be
        // marked here as if it had happened.
        render();
        const moved = Array.from(panel.querySelectorAll(".hud-models-route"))
          .find((item) => item.dataset.lane === row.lane);
        if (moved) moved.focus();
      });
      group.appendChild(button);
    }
  }

  function render() {
    if (!panel) return;
    const scroll = panel.querySelector(".hud-presets-scroll");
    if (!scroll) return;
    const words = readings ? currentModelsWords(readings) : null;
    // The panel RE-RENDERS right after it opens (refresh() renders before its
    // read lands and again after), so the route the keyboard was on would be
    // thrown away - the same bug the Presets menu fixed, and the reason the
    // panel's own Escape never fired (P2-5 of the HUD audit). Remember it and
    // put it back.
    const active = doc.activeElement;
    const keepLane = active && scroll.contains(active) && active.dataset
      ? active.dataset.lane || "" : "";
    scroll.textContent = "";

    const heading = section("Answering now");
    if (words) for (const row of words.answering) line(heading, row.text, row.dim);
    else line(heading, reading ? "Reading the PC..." : "Open this panel to read the PC.", true);
    scroll.appendChild(heading);

    const loaded = section("Loaded right now");
    if (words) for (const row of words.loaded) line(loaded, row.text, row.dim);
    else line(loaded, reading ? "Reading the PC..." : "Open this panel to read the PC.", true);
    scroll.appendChild(loaded);

    const focus = section("Chosen focus preset");
    if (words) for (const row of words.focus) line(focus, row.text, row.dim);
    else line(focus, reading ? "Reading the PC..." : "Open this panel to read the PC.", true);
    scroll.appendChild(focus);

    const routes = section("Route the next message");
    renderRoutes(routes);
    scroll.appendChild(routes);

    const refreshButton = panel.querySelector("#current-models-refresh");
    if (refreshButton) {
      refreshButton.disabled = reading;
      refreshButton.textContent = reading ? "Refreshing..." : "Refresh";
    }
    if (keepLane) {
      const again = [...panel.querySelectorAll(".hud-models-route")]
        .find((item) => item.dataset.lane === keepLane);
      if (again && typeof again.focus === "function") again.focus({ preventScroll: true });
    }
  }

  function ensurePanel() {
    if (panel && panel.isConnected) return panel;
    // The panel wears the Presets menu's own popover classes (`hud-presets-*`):
    // one panel look, one set of tokens, nothing new to keep in step.
    panel = nodeOf(doc, "div", "hud-presets-menu hud-models-panel");
    panel.id = PANEL_ID;
    panel.hidden = true;
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-label", "Current Models");
    panel.appendChild(nodeOf(doc, "p", "hud-presets-title", "Current Models"));
    panel.appendChild(nodeOf(doc, "div", "hud-presets-scroll"));
    const actions = nodeOf(doc, "div", "hud-models-actions");
    // Q3 (Gemini packet #8, 2026-10-26): the panel answers "what is Jarvis
    // using"; switching the model preset or the Cloud lane stays ONE click
    // away in the rail's own Presets menu, which already owns both. This door
    // only asks that page's own button to open - it copies no lane list, sends
    // nothing and changes no model itself.
    const presetsButton = nodeOf(doc, "button", "hud-presets-small", "Open Presets menu");
    presetsButton.type = "button";
    presetsButton.id = "current-models-presets";
    presetsButton.setAttribute("aria-label", "Open the Presets menu to switch the model preset");
    presetsButton.addEventListener("click", () => {
      close(false);
      const rail = doc.getElementById("rail-presets");
      if (rail) rail.click();
    });
    const refreshButton = nodeOf(doc, "button", "hud-presets-small", "Refresh");
    refreshButton.type = "button";
    refreshButton.id = "current-models-refresh";
    refreshButton.addEventListener("click", () => { refresh(); });
    const closeButton = nodeOf(doc, "button", "hud-presets-close", "Close");
    closeButton.type = "button";
    closeButton.setAttribute("aria-label", "Close the Current Models panel");
    closeButton.addEventListener("click", () => close(true));
    actions.append(presetsButton, refreshButton, closeButton);
    panel.appendChild(actions);
    doc.body.appendChild(panel);
    // Escape is heard from the DOCUMENT, not from the panel: the panel's own
    // keydown only fires while something inside it holds focus, and the
    // render that follows opening had already dropped focus to <body> - the
    // exact failure the Presets menu fixed, which this branch did not copy
    // (P2-5). `stopPropagation` so ONE Escape closes ONE thing (P3-1).
    doc.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || !panel || panel.hidden) return;
      event.preventDefault();
      event.stopPropagation();
      close(true);
    }, true);
    doc.addEventListener("pointerdown", (event) => {
      if (!panel || panel.hidden) return;
      if (panel.contains(event.target)) return;
      // BOTH doors are exempt: a second click on a door is the toggle, and
      // dismissing on pointerdown first would turn it into close-then-reopen.
      if (doors.some((door) => door.contains(event.target))) return;
      close(false);
    }, true);
    return panel;
  }

  /** Under the door that opened it, kept inside the window - the same
   *  placement rule the Presets menu uses, including the vertical clamp: this
   *  panel declares `max-height:72vh` too, so from the Ambient pill at the top
   *  of a 640px window an unclamped `rect.bottom + 6` would put its Close
   *  button off-screen (P2-1). */
  function place(door) {
    const host = door || openedFrom || doors[0];
    const rect = host && typeof host.getBoundingClientRect === "function"
      ? host.getBoundingClientRect()
      : { left: 16, bottom: 40 };
    const viewportWidth = Number(win.innerWidth) || 360;
    const viewportHeight = Number(win.innerHeight) || 0;
    const width = Math.min(352, Math.max(240, viewportWidth - 16));
    const left = Math.max(8, Math.min(viewportWidth - width - 8, rect.left));
    const height = panel.offsetHeight || 0;
    const below = Math.round(rect.bottom + 6);
    const top = viewportHeight
      ? Math.max(8, Math.min(below, viewportHeight - height - 8))
      : Math.max(8, below);
    panel.style.left = `${Math.round(left)}px`;
    panel.style.top = `${Math.round(top)}px`;
  }

  async function refresh() {
    if (reading) return;
    reading = true;
    render();
    try {
      readings = await readCurrentModelsOnPc(win);
    } finally {
      reading = false;
      render();
      // The read is what moves the panel's height; re-clamp after it lands.
      if (panel && !panel.hidden) place(openedFrom);
    }
  }

  function sayDoors(open) {
    for (const door of doors) door.setAttribute("aria-expanded", open ? "true" : "false");
  }

  function open(from) {
    // §2.1 (2026-11-09): one popover at a time, whichever opened.
    closeHudPopovers(PANEL_ID);
    ensurePanel();
    openedFrom = from || openedFrom || doors[0];
    render();
    panel.hidden = false;
    panel.setAttribute("aria-hidden", "false");
    sayDoors(true);
    place(openedFrom);
    const first = panel.querySelector(".hud-models-route") || panel.querySelector("button");
    if (first) first.focus();
    // Always a fresh read: the PC's loaded model can change between openings.
    refresh();
  }

  function close(returnFocus) {
    if (!panel || panel.hidden) return;
    panel.hidden = true;
    panel.setAttribute("aria-hidden", "true");
    sayDoors(false);
    const back = openedFrom || doors[0];
    if (returnFocus && back) back.focus();
  }

  // The page's own lane changes (a click in the rail, the Cloud button, a
  // preset apply) repaint #lanes; the panel follows that, and only that.
  const lanes = lanesBox();
  if (lanes && typeof globalThis.MutationObserver === "function") {
    const observer = new globalThis.MutationObserver(() => {
      if (panel && !panel.hidden) render();
    });
    observer.observe(lanes, { childList: true, subtree: true, attributes: true });
  }

  // Both doors: a click opens the one panel under the door that was clicked,
  // and a second click closes it back to that same door.
  for (const door of doors) {
    door.dataset.currentModels = "1";
    door.addEventListener("click", () => {
      if (panel && !panel.hidden) close(true);
      else open(door);
    });
  }

  // §2.1: this panel joins the same one-popover-at-a-time rule.
  registerPopover(PANEL_ID, () => {
    if (!panel || panel.hidden) return false;
    close(false);
    return true;
  });
  const controller = {
    open,
    close: () => close(false),
    refresh,
    panel: () => panel,
    get readings() { return readings; },
  };
  try { globalThis.__jarvisCurrentModels = controller; } catch { /* ignore */ }
  return controller;
}

export { MENU_ID, PANEL_ID, STATUS_ID };

/* ── 6. The face models panel (the owner's ask, 2026-10-28) ───────────────── */

/**
 * The face model picker, from the owner's own words:
 *
 *   "add a jarvis model icon to the left column of the jarvis desktop that has
 *    all of the jarvis models (face models)"
 *
 * ONE LIST, THE ONE THAT ALREADY EXISTS. The rows are `faces-spec.js`'s own
 * `faces` array - the file the Faces window draws (`faces.html` loads it as a
 * script tag), generated from `jarvis-visual-spec.json` by
 * `scripts/build-faces-spec.py`, and the same JSON `spec.rs` compiles in for
 * the tray. This module copies no name and no id: the page loads that file and
 * the rows are rendered from it, so a face added to the spec shows up here
 * with no code change at all.
 *
 * ONE MECHANISM, THE ONE THAT ALREADY EXISTS. A click calls the HUD's narrow
 * `hud_set_face` command (`appearance.rs`, the `hud-faces` capability set),
 * which sets `appearance.face` and saves through the SAME `set_appearance` the
 * Faces window's own save uses: this PC's settings store first, then
 * `POST /api/appearance`. So `appearance.json` on the PC is the record, the
 * phone wears the same face, and a HUD reload keeps it - the shell pushes the
 * saved document into every page load (`appearance::adopt` -> `push_to_hud`).
 * There is no new store, no second state and no localStorage: a face lives in
 * ONE place.
 *
 * THE MARK COMES FROM THE SHELL, NOT FROM THE CLICK. The current face is
 * `appearance.face` - or the spec's own first face when nothing was ever
 * chosen, the same fallback `faces.html` uses (`if (!faceId || !FACE[faceId])
 * faceId = SPEC.faces[0].id`). The save's own answer and the
 * `jarvis-appearance` push are what move the mark; a refused or failed save
 * marks nothing.
 *
 * WHAT IT IS NOT: no card (a face is cosmetic - `appearance.rs` says why it
 * needs none), no colour, binding or animal change (the command carries one
 * face id), no route added, and no second Faces window. Colours, patterns and
 * the animal stay that window's.
 */

const FACE_PANEL_ID = "hud-faces-menu";
const FACE_DOOR_ID = "rail-faces";
const FACE_NO_SHELL = "Switching the face needs the Atlas desktop window.";

/** The face the owner's document names, or the spec's own first face. */
export function currentFaceId(spec, appearance) {
  const faces = Array.isArray(spec && spec.faces) ? spec.faces : [];
  const ids = faces
    .map((face) => (face && typeof face.id === "string" ? face.id : ""))
    .filter(Boolean);
  const chosen = appearance && typeof appearance.face === "string" ? appearance.face : "";
  if (chosen && ids.includes(chosen)) return chosen;
  return ids[0] || "";
}

/** EVERY face the spec holds, in its own order, exactly one marked current. */
export function faceRows(spec, appearance) {
  const faces = Array.isArray(spec && spec.faces) ? spec.faces : [];
  const current = currentFaceId(spec, appearance);
  const rows = [];
  for (const face of faces) {
    if (!face || typeof face.id !== "string" || !face.id) continue;
    rows.push({
      id: face.id,
      name: typeof face.name === "string" && face.name ? face.name : face.id,
      geometry: typeof face.geometry === "string" ? face.geometry : "",
      current: face.id === current,
      archived: face.archived === true,
    });
  }
  return rows;
}

/**
 * The rows the panel SHOWS (the owner's pick of 2026-12-12, "fewer look-alike
 * faces"): a face the spec puts away (`faces[].archived` - Geodesic and
 * Kirkwood, the set audit's look-alikes of Fullerene and Orbit) waits behind
 * "More faces". It is never removed: `more` shows every face, and the face
 * being worn is shown whatever `more` says, so nobody's own face can vanish.
 * The Faces window and the phone's Appearance screen hide the same faces.
 */
export function shownFaceRows(rows, more) {
  const list = Array.isArray(rows) ? rows : [];
  return more ? list : list.filter((row) => !row.archived || row.current);
}

/** How many faces "More faces" would add (the worn face never counts). */
export function extraFaceCount(rows) {
  return (Array.isArray(rows) ? rows : []).filter((row) => row.archived && !row.current).length;
}

/** The toggle's words, the same in the panel and the Faces window. */
export function moreFacesWords(count, more) {
  const n = Number(count) || 0;
  if (more) return n === 1 ? "Hide the extra face" : `Hide the ${n} extra faces`;
  return n === 1 ? "Show 1 more face" : `Show ${n} more faces`;
}

/** What the panel says after a save. The shell's own `shared`/`note` decide:
 *  a save that stayed on this machine says so instead of claiming the phone
 *  already has it (`appearance.rs` `Loaded`). */
export function faceSwitchWords(row, loaded) {
  const name = row && row.name ? row.name : "that face";
  const shared = Boolean(loaded && loaded.shared === true);
  const note = loaded && typeof loaded.note === "string" ? loaded.note.trim() : "";
  if (shared) return `Now wearing ${name}.`;
  return `Now wearing ${name}. ${note || "Saved on this machine only."}`;
}

/** The ONE write: the HUD's own `hud_set_face`, one face id. In a plain
 *  browser there is no road at all - the page holds no token and the
 *  bootstrap refuses a write - which is why the door stays hidden without a
 *  shell instead of opening a menu whose every row would fail. */
export async function setFaceOnPc(win, id) {
  const core = shellCoreOf(win);
  if (!core) throw new Error(FACE_NO_SHELL);
  return call("hud_set_face", { face: id }, "action", win);
}

/** The HUD's own hud_set_galaxy_look, one look id (2026-10-28).
 *
 *  The owner's "galaxy models": the Galaxy's LOOK is now one key in the same
 *  appearance document as the face, so choosing one in the HUD's Look switch is
 *  what the phone draws and what the Brain window shows - and a look chosen
 *  there arrives here on the ppearance event. Same shape and same road as
 *  [setFaceOnPc]: this page holds no token, so ONE narrow Rust command is the
 *  only way a look leaves the window, and it carries an id and nothing else.
 */
export async function setGalaxyLookOnPc(win, id) {
  const core = shellCoreOf(win);
  if (!core) throw new Error(FACE_NO_SHELL);
  return call("hud_set_galaxy_look", { look: id }, "action", win);
}

/**
 * Mount the face models panel behind `#rail-faces` in the HUD's left column.
 *
 * The panel wears the Presets menu's own popover classes (`hud-presets-*`), so
 * it is the page's one panel look and there is nothing new to keep in step;
 * placement, Escape-from-the-document, the outside click and the focus return
 * are the Current Models panel's rules (`mountCurrentModels`), copied because
 * they are the things that were wrong there first (HUD audit P2-5/P3-1).
 *
 * The options exist for the node test, not for the page: `spec`, `appearance`,
 * `document`, `window`, `shellPresent`, `setFace`, `doorId`.
 */
export function mountFacePicker(options = {}) {
  const doc = options.document || globalThis.document;
  const win = options.window || globalThis.window || globalThis;
  if (!doc || !doc.body) return null;
  // This device's saved face size, applied before the panel exists: the page's
  // head script is the no-flash half (it runs before first paint), and this is
  // the same one number rather than a second setting. It needs no shell.
  let size = faceSizeOf(win);
  applyFaceSize(doc, size);
  const door = doc.getElementById(options.doorId || FACE_DOOR_ID);
  if (!door) return null;   // an older page: no door, so nothing to wire
  const shellPresent = typeof options.shellPresent === "boolean"
    ? options.shellPresent
    : Boolean(shellCoreOf(win));
  // No shell, no command: leave the door hidden (the page draws it `hidden`)
  // rather than offer a menu that could only apologise.
  if (!shellPresent) {
    door.hidden = true;
    return null;
  }
  if (door.dataset.facePicker === "1") return globalThis.__jarvisFacePicker || null;
  door.dataset.facePicker = "1";
  door.hidden = false;

  let panel = null;
  let spec = options.spec || null;
  let appearance = options.appearance
    || (win && win.__jarvisAppearance)
    || null;
  let specState = spec ? "ready" : "reading";   // reading | reading-call | ready | failed
  let busy = "";                                // the face id being saved
  let note = "";                                // the last sentence, kept across renders
  let more = false;                             // "More faces": the put-away faces shown
  const setFace = options.setFace || setFaceOnPc;

  /** The canonical list, from the spec's own file. `faces-spec.js` is a
   *  classic script whose whole effect is `window.JARVIS_SPEC = Object.freeze(
   *  ...)`, so importing it as a module does exactly the same thing - no
   *  fetch, no copied list and no parser of our own. */
  async function loadSpec() {
    if (spec) return spec;
    if (win && win.JARVIS_SPEC) return win.JARVIS_SPEC;
    const mod = await import("./faces-spec.js");
    return (win && win.JARVIS_SPEC) || (mod && (mod.JARVIS_SPEC || mod.default)) || null;
  }

  function readSpec() {
    if (spec || specState === "reading-call") return;
    specState = "reading-call";
    loadSpec().then((read) => {
      spec = read || null;
      specState = spec ? "ready" : "failed";
    }).catch(() => {
      spec = null;
      specState = "failed";
    }).then(() => {
      if (panel && !panel.hidden) render();
    });
  }

  function ensurePanel() {
    if (panel && panel.isConnected) return panel;
    panel = nodeOf(doc, "div", "hud-presets-menu hud-faces-panel");
    panel.id = FACE_PANEL_ID;
    panel.hidden = true;
    panel.setAttribute("role", "dialog");
    panel.setAttribute("aria-label", "Atlas faces");
    panel.appendChild(nodeOf(doc, "p", "hud-presets-title", "Atlas faces"));
    panel.appendChild(sizeRow());
    panel.appendChild(nodeOf(doc, "div", "hud-presets-scroll"));
    const line = nodeOf(doc, "p", "hud-presets-line");
    line.setAttribute("role", "status");
    line.setAttribute("aria-live", "polite");
    panel.appendChild(line);
    const actions = nodeOf(doc, "div", "hud-models-actions");
    const closeButton = nodeOf(doc, "button", "hud-presets-close", "Close");
    closeButton.type = "button";
    closeButton.setAttribute("aria-label", "Close the Atlas faces panel");
    closeButton.addEventListener("click", () => close(true));
    actions.appendChild(closeButton);
    panel.appendChild(actions);
    doc.body.appendChild(panel);
    // Escape is heard from the DOCUMENT: the panel's own keydown only fires
    // while something inside it holds focus, and a render can drop focus to
    // <body> - the exact failure the Current Models panel fixed (P2-5).
    doc.addEventListener("keydown", (event) => {
      if (event.key !== "Escape" || !panel || panel.hidden) return;
      event.preventDefault();
      event.stopPropagation();
      close(true);
    }, true);
    doc.addEventListener("pointerdown", (event) => {
      if (!panel || panel.hidden) return;
      if (panel.contains(event.target)) return;
      // The door is exempt: a second click on it is the toggle.
      if (door.contains(event.target)) return;
      close(false);
    }, true);
    return panel;
  }

  function render() {
    if (!panel) return;
    const scroll = panel.querySelector(".hud-presets-scroll");
    if (!scroll) return;
    // Opening and saving both render, so remember the row the keyboard was on
    // and put it back (the bug the Current Models panel fixed, P2-5).
    const active = doc.activeElement;
    const keep = active && scroll.contains(active) && active.dataset
      ? active.dataset.face || "" : "";
    scroll.textContent = "";
    const all = faceRows(spec, appearance);
    const rows = shownFaceRows(all, more);
    const extra = extraFaceCount(all);
    if (!rows.length) {
      const words = specState === "failed"
        ? "The face list could not be read, so there is nothing to pick here."
        : "Reading the face list...";
      scroll.appendChild(nodeOf(doc, "p", "hud-presets-empty", words));
    } else {
      scroll.appendChild(nodeOf(doc, "p", "hud-presets-head",
        `${rows.length} face models - the same list the Faces window draws`));
      for (const row of rows) {
        const button = nodeOf(doc, "button", "hud-presets-item hud-faces-item");
        button.type = "button";
        button.dataset.face = row.id;
        button.setAttribute("aria-pressed", row.current ? "true" : "false");
        button.title = row.geometry ? `${row.name}: ${row.geometry}` : row.name;
        button.appendChild(nodeOf(doc, "span", "hud-faces-name", row.name));
        button.appendChild(nodeOf(doc, "span", "hud-faces-id", row.current ? "current" : row.id));
        if (busy === row.id) {
          button.disabled = true;
          button.setAttribute("aria-busy", "true");
        }
        button.addEventListener("click", () => pick(row));
        scroll.appendChild(button);
      }
      // "More faces": the put-away faces are one press away, never gone.
      if (extra > 0) {
        const toggle = nodeOf(doc, "button", "hud-presets-item hud-faces-more",
          moreFacesWords(extra, more));
        toggle.type = "button";
        toggle.dataset.more = "1";
        toggle.setAttribute("aria-pressed", more ? "true" : "false");
        toggle.addEventListener("click", () => {
          more = !more;
          render();
          const again = scroll.querySelector(".hud-faces-more");
          if (again && typeof again.focus === "function") again.focus({ preventScroll: true });
        });
        scroll.appendChild(toggle);
      }
    }
    const line = panel.querySelector(".hud-presets-line");
    if (line) line.textContent = note;
    if (keep) {
      const again = [...scroll.querySelectorAll(".hud-faces-item")]
        .find((item) => item.dataset.face === keep);
      if (again && typeof again.focus === "function") again.focus({ preventScroll: true });
    }
    paintSizes();
    // THE FIRST OPEN'S CLIP (the owner's field bug, 2026-10-29: "the faces
    // panel is clipped on its first open ... Close off-screen; reopens fine").
    // The panel is placed when `open()` runs, and at that moment the face list
    // has not been read yet - the spec is imported lazily by `readSpec()`, so
    // the panel is still one "Reading the face list..." line tall, is put just
    // under its door, and only THEN grows to its full 25 rows (468px in a
    // 650px window: measured, the panel's own top stayed at 495 and its Close
    // sat at 928-952, off the bottom). The second open measured the grown panel
    // and landed correctly, which is why it looked like a first-open-only bug.
    // Placing after every render that lands while the panel is open is the
    // whole fix: a repaint that changes the panel's height re-places it.
    if (panel && !panel.hidden) place();
  }

  /** ONE face click. The mark is NOT set from this click: the save's own
   *  answer (the document the shell saved) and the shell's push are what say
   *  which face is worn. */
  async function pick(row) {
    if (!row || busy) return;
    if (row.current) {
      note = `${row.name} is already the face Atlas wears.`;
      render();
      return;
    }
    busy = row.id;
    note = `Switching to ${row.name}...`;
    render();
    try {
      const loaded = await setFace(win, row.id);
      if (loaded && typeof loaded === "object") appearance = loaded;
      note = faceSwitchWords(row, loaded);
    } catch (error) {
      note = `The face did not change: ${errorTextOf(error)}`;
    } finally {
      busy = "";
      render();
    }
  }

  /** The three sizes, in the panel's own `.hud-presets-item` look: real
   *  buttons in a `role="group"`, so Tab reaches each one and every one says
   *  whether it is the chosen size - the same `aria-pressed` idiom the face
   *  rows above use. Placed after the title and OUTSIDE `.hud-presets-scroll`,
   *  so a render of the 25 faces never wipes it and it is seen without
   *  scrolling. */
  function sizeRow() {
    const row = nodeOf(doc, "div", "hud-faces-size");
    row.setAttribute("role", "group");
    row.setAttribute("aria-label", "Face size");
    row.appendChild(nodeOf(doc, "span", "hud-faces-size-label", "Face size"));
    const choices = nodeOf(doc, "div", "hud-faces-sizes");
    for (const choice of FACE_SIZES) {
      const button = nodeOf(doc, "button", "hud-presets-item hud-faces-size-item",
        FACE_SIZE_WORDS[choice]);
      button.type = "button";
      button.dataset.size = choice;
      button.setAttribute("aria-label", `${FACE_SIZE_WORDS[choice]} face size`);
      button.addEventListener("click", () => pickSize(choice));
      choices.appendChild(button);
    }
    row.appendChild(choices);
    return row;
  }

  /** Repaint the pressed mark from the ONE remembered number. */
  function paintSizes() {
    if (!panel) return;
    for (const button of panel.querySelectorAll(".hud-faces-size-item")) {
      button.setAttribute("aria-pressed", button.dataset.size === size ? "true" : "false");
    }
  }

  /** ONE size click: remember it on this device, apply it to the page's one
   *  multiplier, and say what changed. It touches no command, no route and no
   *  other preference - the theme and the worn face are untouched. */
  function pickSize(choice) {
    size = rememberFaceSize(win, choice, doc);
    paintSizes();
    note = `Face size: ${FACE_SIZE_WORDS[size]}. This device only.`;
    const line = panel && panel.querySelector(".hud-presets-line");
    if (line) line.textContent = note;
  }

  /** Under the door, kept inside the window - the Current Models rule. */
  function place() {
    const rect = door && typeof door.getBoundingClientRect === "function"
      ? door.getBoundingClientRect()
      : { left: 16, bottom: 40 };
    const viewportWidth = Number(win.innerWidth) || 360;
    const viewportHeight = Number(win.innerHeight) || 0;
    const width = Math.min(352, Math.max(240, viewportWidth - 16));
    const left = Math.max(8, Math.min(viewportWidth - width - 8, rect.left));
    const height = (panel && panel.offsetHeight) || 0;
    const below = Math.round(rect.bottom + 6);
    const top = viewportHeight
      ? Math.max(8, Math.min(below, viewportHeight - height - 8))
      : Math.max(8, below);
    panel.style.left = `${Math.round(left)}px`;
    panel.style.top = `${Math.round(top)}px`;
  }

  function sayDoor(open) {
    door.setAttribute("aria-expanded", open ? "true" : "false");
  }

  function open() {
    // §2.1 (2026-11-09): one popover at a time, whichever opened.
    closeHudPopovers(FACE_PANEL_ID);
    ensurePanel();
    readSpec();
    render();
    panel.hidden = false;
    panel.setAttribute("aria-hidden", "false");
    sayDoor(true);
    place();
    const first = panel.querySelector('.hud-faces-item[aria-pressed="true"]')
      || panel.querySelector(".hud-faces-item")
      || panel.querySelector("button");
    if (first && typeof first.focus === "function") first.focus();
  }

  function close(returnFocus) {
    if (!panel || panel.hidden) return;
    panel.hidden = true;
    panel.setAttribute("aria-hidden", "true");
    sayDoor(false);
    if (returnFocus && typeof door.focus === "function") door.focus();
  }

  door.addEventListener("click", () => {
    if (panel && !panel.hidden) close(true);
    else open();
  });
  sayDoor(false);

  // The shell pushes every saved document into this page (`jarvis-appearance`,
  // hud_bootstrap.js `appearanceChanged`), and that push is what repaints the
  // mark - a save made in the Faces window moves it too.
  if (win && typeof win.addEventListener === "function") {
    win.addEventListener("jarvis-appearance", (event) => {
      const next = event && event.detail;
      if (!next || typeof next !== "object") return;
      appearance = next;
      if (panel && !panel.hidden) render();
    });
  }

  // §2.1: the face panel joins the same one-popover-at-a-time rule.
  registerPopover(FACE_PANEL_ID, () => {
    if (!panel || panel.hidden) return false;
    close(false);
    return true;
  });
  const controller = {
    open,
    close: () => close(false),
    panel: () => panel,
    door,
    rows: () => faceRows(spec, appearance),
    shown: () => shownFaceRows(faceRows(spec, appearance), more),
    get specState() { return specState; },
    get appearance() { return appearance; },
  };
  try { globalThis.__jarvisFacePicker = controller; } catch { /* a frozen global in a test */ }
  return controller;
}

/* The face panel's own two ids, exported HERE rather than added to the line
 * above: `tests/hud-current-models.mjs` slices the Current Models section up to
 * that exact line, so the face panel lives after it and keeps that pin true. */
export { FACE_PANEL_ID, FACE_DOOR_ID };

/* ── 7. The face size (the owner's ask, 2026-10-28) ──────────────────────── */

/**
 * ONE device-local size for the face, next to the face list:
 *
 *   "in the jarvis faces in the left column of the hud there should also be a
 *    size option on desktop"
 *
 * Small / Medium / Large multiply whatever size the page's own layout gives
 * the face - the `--face-scale` rules beside `#reactor` in `jarvis_hud.html` -
 * so the layout owns the base and this owns one number. That is why no shell
 * needed a second rule: Cockpit keeps 220px, Studio 48px, Ambient 320px, the
 * pinned core 96/88px, and each of them moves by 0.75 / 1 / 1.25.
 *
 * DEVICE-LOCAL, by the owner's words "on desktop": the choice is THIS
 * WebView's `localStorage` under `jarvis.face.size`, the same per-device road
 * as `jarvis.theme`, and the page's head script reads the same key before
 * first paint so the first frame is already the chosen size. It is not the
 * PC's settings store, calls no command, posts nothing and raises no card.
 *
 * WHAT IT IS NOT: not the theme (no other key is written), not the face (it
 * never touches `appearance`), not the layout, and not a second source for
 * either - the list and the save above stay exactly as they were.
 */

const FACE_SIZE_KEY = "jarvis.face.size";
const FACE_SIZES = ["small", "medium", "large"];
const FACE_SIZE_WORDS = { small: "Small", medium: "Medium", large: "Large" };

/** The size this device remembers, or Medium (the layout's own size). */
export function faceSizeOf(win) {
  try {
    const stored = win && win.localStorage ? win.localStorage.getItem(FACE_SIZE_KEY) : null;
    return FACE_SIZES.indexOf(stored) >= 0 ? stored : "medium";
  } catch {
    return "medium";
  }
}

/** Put the size on the page: the ONE value the stylesheet reads. */
export function applyFaceSize(doc, size) {
  const chosen = FACE_SIZES.indexOf(size) >= 0 ? size : "medium";
  if (doc && doc.documentElement) doc.documentElement.setAttribute("data-face-size", chosen);
  return chosen;
}

/** Remember the choice on THIS device and apply it. Storage that refuses
 *  (private mode, a cleared profile) still gets the size for this page: the
 *  setting is a look, and losing the memory is no reason for the click to do
 *  nothing. */
export function rememberFaceSize(win, size, doc) {
  const chosen = applyFaceSize(doc || (win && win.document), size);
  try {
    if (win && win.localStorage) win.localStorage.setItem(FACE_SIZE_KEY, chosen);
  } catch { /* private mode / no storage: the look still applies */ }
  return chosen;
}

export { FACE_SIZE_KEY, FACE_SIZES };
