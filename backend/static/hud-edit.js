/**
 * hud-edit.js - "Edit HUD" mode for the desktop HUD (H2 of the editable-HUD
 * design, 2026-10-21; rulings 23-27 in
 * `rulings_r1_r7_reminders_and_editable_hud_2026_10_21.md`).
 *
 * WHAT IT IS. The H1 module (`hud-layout.js`) owns the DATA - the card
 * registry, the built-in layouts, the closed-world normalizer, the
 * protected-card rule. This module owns the EDITOR: the pure reducer every
 * input calls, and the card toolbars, drawers and region rendering. It is
 * imported by the HUD page as an external module (the page's inline-script
 * count does not change and its CSP stays as it was).
 *
 * THE ONE RULE. Every click and every undo calls the SAME `applyAction`. There
 * is no second mutation path. Every returned layout has been through H1's
 * `normalizeLayout`, so the protected cards are present and visible, orders
 * are canonical, and save-then-load cannot rewrite the result.
 *
 * ONE SIMPLE EDITOR (2026-11-30, the owner's choice 2A): show, hide and move
 * cards, fold them, and switch layouts - from one place, with one Done.
 * Dragging, card sizes and the copy-and-paste layout code were removed. Saved
 * layouts that already carry a size keep it. The saved-layout choices that
 * used to sit in the Presets menu live in the ribbon's Layouts drawer.
 *
 * SINCE 2026-10-29 IT ALSO OWNS THE MAIN SCREEN'S FEATURE CARDS. That is a
 * DIFFERENT question from the layout: `hud-layout.js` arranges the HUD's own
 * panels, while the catalogue in section 0 chooses which JARVIS FEATURES are
 * drawn on the main screen and in what order (the owner's requirement of that
 * day). It lives here, not in its own served file, because the page's closed
 * whitelist would need five lists in five files before a browser could fetch
 * one; see section 0's banner for the whole reason.
 *
 * WHAT H2 EDITS (honest scope, said in the page's own words too). The cards
 * whose DOM is a self-contained section - the six Bento inspector cards, the
 * three left-rail panels, the approvals queue and (when the shell creates it)
 * the Atlas-bar button - can move between three regions (left rail, stage
 * top, right rail), collapse and (except protected) hide.
 * The MAIN STAGE (conversation, the Galaxy view, the composer and the stage
 * tabs) is the stage: its registry rows still round-trip, but H2 does not
 * reparent the live stage, so its toolbar explains that instead of pretending
 * a move happened. Stage-card editing is H3/H4 territory.
 *
 * 2026-11-09, THE OWNER'S UI REVIEW (Q6-Q8 of the HUD redesign spec): the
 * editor stopped looking like scaffolding. Three things changed and nothing
 * else:
 *   1. `Edit HUD` is a DOCKED RIBBON at the top of the window grid
 *      (`#shell > #hud-edit-bar`, row 1, full width) instead of a panel that
 *      floated over the middle of the canvas it edits. It pushes the stage
 *      down, so 0px of the layout is covered while editing.
 *   2. every per-card control row is HIDDEN unless Edit HUD is on - normal use
 *      has clean cards - and while editing, a card's row speaks plain words:
 *      `Move:` `[< Left Column] [^ Move Up] [v Move Down] [Right Column >]`,
 *      `Visibility:` `[ Hide this card ]` (or a locked badge for a safety
 *      surface).
 *   3. the `Panels` and `Advanced` tabs are RETIRED (Q7): the Cards drawer
 *      now carries the hidden/always-visible information as plain state chips.
 * The DOM hooks - `data-hud-edit-command`, `data-hud-edit-region`,
 * `data-hud-edit-card` - are still there, and every layout change goes through
 * `applyAction`, so buttons and undo remain ONE door.
 */

import {
  CARD_REGISTRY,
  DEFAULT_PRESET_ID,
  REGIONS,
  PRESETS,
  cardRow,
  effectiveCollapsed,
  isUserLayout,
  normalizeLayout,
  presetLayout,
  userLayouts,
} from "./hud-layout.js";
import { loadLayout, saveLayout } from "./hud-layout-store.js";
import {
  applyUserLayout,
  deleteUserLayout,
  duplicateLayout,
  ensureCustomCopy,
  layoutDisplayName,
  layoutSubtitle,
  renameUserLayout,
} from "./hud-presets.js";

/* =========================================================================
 * 0. The main-screen feature catalogue (the owner's requirement, 2026-10-29)
 *
 * WHY THIS LIVES IN THIS MODULE RATHER THAN ITS OWN FILE. The page imports
 * exactly the modules the backend's closed whitelist serves, and adding a new
 * served file means five lists in five files (the whitelist, both SHIPPED
 * lists, the re-take rule's BESIDE table and the deploy copy) before a browser
 * can fetch it. The catalogue is the editor's own data - Edit HUD is the only
 * thing that writes it - so it belongs beside the editor instead, and this
 * module is already served, already twinned and already imported by the page.
 *
 * WHAT IT IS. One entry per FEATURE that may be a card on the HUD's main
 * screen. The keys are `features/features.json`'s own ids, so a card can never
 * name a feature that does not exist. The safety surfaces (approvals, Stop
 * everything, app lock, What asks first, the stale link) are deliberately NOT
 * in the catalogue: ruling 25 says a layout may never hide or move the one
 * surface a pending approval must reach, and keeping them out of the data makes
 * that a property rather than a check somebody could forget.
 *
 * THE THREE DOORS ARE ONE REDUCER. `applyHomeAction` is the only way the
 * main-screen document changes - the Add button, the Remove button, the arrow
 * keys, the reset and the tests all call it.
 * ========================================================================= */

/** The version of the document shape this build reads and writes. */
export const HOME_CARDS_VERSION = 1;

/** The most cards the main screen may hold: the catalogue's own size. */
export const MAX_HOME_CARDS = 24;

/**
 * The editor's four sizes, in the desktop grid's columns. `min_size` is the
 * smallest an owner may shrink a card to; on the phone `S` and `M` mean one
 * column and `L`/`T` mean full width.
 */
export const HOME_SIZES = Object.freeze({
  S: Object.freeze({ key: "S", label: "Small", col_span: 4, row_span: 1 }),
  M: Object.freeze({ key: "M", label: "Medium", col_span: 6, row_span: 1 }),
  L: Object.freeze({ key: "L", label: "Wide", col_span: 12, row_span: 1 }),
  T: Object.freeze({ key: "T", label: "Tall", col_span: 12, row_span: 2 }),
});

/** The size order, smallest first - the only sizes a document may name. */
export const SIZE_ORDER = Object.freeze(["S", "M", "L", "T"]);

/**
 * Where a card opens. The vocabulary is deliberately tiny and is translated by
 * each app: `stage:<tab>` is one of the HUD's stage tabs, `settings:<section>`
 * is one of the Settings page's own sections, and the phone reads both with its
 * own existing navigation. A card whose `opens` this build does not know is
 * still drawn - it just opens nothing, which is honest.
 */
export const OPENS = Object.freeze([
  "stage:today",
  "stage:reminders",
  "stage:galaxy",
  "stage:memory",
  "stage:telemetry",
  "settings:today",
  "settings:memory",
  "settings:pictures",
  "settings:voice",
  "settings:models",
  "settings:hardware",
  "settings:spending",
  "settings:retirement",
  "settings:projects",
  "settings:learning",
  "settings:topics",
  "settings:wiki",
  "settings:quiz",
  "settings:decks",
  "settings:focus",
  "settings:skills",
  "settings:calendar",
  "settings:briefing",
  "settings:compute",
  "settings:briefing",
  "settings:pinned",
  "settings:undo",
  "settings:jobs",
  "settings:main",
  "settings:topics",
]);

/**
 * One catalogue row, frozen down to its `apps` list. `Object.freeze` on the
 * outer array alone is not enough - it is shallow, so `HOME_CARDS[0].label =
 * "x"` would still succeed and every screen in the same page would then be
 * drawing a rewritten label. Freezing each row (and its array) is what makes
 * the catalogue a constant an editor cannot edit, which the test suite proves.
 */
function freezeCardRow(card) {
  return Object.freeze({ ...card, apps: Object.freeze(card.apps.slice()) });
}

/**
 * THE CATALOGUE: one entry per feature that may be a main-screen card.
 *
 * `key`        the feature's own id in `features/features.json` (one id is one
 *              feature in both apps).
 * `label`      the owner's words, shown unchanged by the editor and both apps.
 * `about`      one plain sentence, for the Add row and the card itself.
 * `apps`       which app can draw it: `desktop`, `phone`, or both.
 * `default_on` whether a fresh install has it on the main screen.
 * `size`       the size it is added at; `min_size` the smallest it may become.
 * `opens`      where the card takes you (the vocabulary above).
 * `feature`    the feature whose on/off state the card reports, when that is
 *              not the key itself. `null` means "the card is the feature".
 */
/** The panel each stage tab shows on the main page (the same ids the page's
 *  own nav flashes), so Open can tell a shown panel from a hidden one. */
export const HOME_STAGE_PANEL = Object.freeze({
  reminders: Object.freeze(["rail-reminders"]),
  telemetry: Object.freeze(["rail-telemetry"]),
  // Today's tab shows what is waiting; the "Today & Reminders" panel carries
  // today's plan. Either one on the glass answers "Today".
  today: Object.freeze(["rail-waiting", "rail-reminders"]),
});

/** Where Open goes instead when the layout hides that panel: the Tasks page
 *  carries the same Coming up list, with the same controls. */
export const HOME_FALLBACK_PLACE = Object.freeze({
  reminders: "coming-up",
});

/** Where Open really goes for a card whose own page is not the top of
 *  Settings (before 2026-12-30 they all opened that). `card` is an element id
 *  on brain.html (`view` is its tab) or settings.html. Cards without a row
 *  here open the place their `opens` names. */
const brainCard = (view, card) => Object.freeze({ window: "brain", view, card });
const settingsCard = (card) => Object.freeze({ window: "settings", card });
export const HOME_DESTINATIONS = Object.freeze({
  calendar: brainCard("myday", "myday-calendar-card"),
  briefing: brainCard("myday", "briefing-card"),
  "pinned-facts": brainCard("memory", "memory-profile-card"),
  topics: brainCard("memory", "topics-card"),
  wiki: brainCard("memory", "wiki-card"),
  pictures: brainCard("projects", "pictures-root"),
  quiz: brainCard("work", "quiz-card"),
  decks: brainCard("work", "decks-card"),
  focus: brainCard("work", "focus-card"),
  jobs: brainCard("tasks", "jobs-card"),
  "voice-check": settingsCard("voice"),
  models: brainCard("faculties", "models-card"),
  compute: brainCard("faculties", "compute-card"),
  skills: brainCard("faculties", "skills-card"),
  spending: settingsCard("spending"),
  retirement: brainCard("work", "retirement-card"),
  projects: brainCard("projects", "projects-root"),
});

export const HOME_CARDS = Object.freeze([
  // ---- the four that are on from the start: the HUD's own main screen
  {
    key: "today",
    label: "Today",
    about: "Today's plan and what is left of it.",
    apps: ["desktop", "phone"],
    default_on: true,
    size: "M",
    min_size: "S",
    opens: "stage:today",
    feature: "today",
  },
  {
    key: "coming-up",
    label: "Coming up",
    about: "Timers, alarms, reminders and the to-do list.",
    apps: ["desktop", "phone"],
    default_on: true,
    size: "M",
    min_size: "S",
    opens: "stage:reminders",
    feature: "coming-up",
  },
  {
    key: "now",
    label: "Right now",
    about: "What Atlas is doing at this moment.",
    apps: ["desktop", "phone"],
    default_on: true,
    size: "S",
    min_size: "S",
    opens: "stage:telemetry",
    feature: "now",
  },
  {
    key: "settings-entry",
    label: "Settings",
    about: "Every setting, in one place.",
    apps: ["desktop", "phone"],
    default_on: true,
    size: "S",
    min_size: "S",
    opens: "settings:main",
    feature: "settings-entry",
  },
  // ---- planning and the day
  {
    key: "calendar",
    label: "Calendar",
    about: "What is booked, and what is next.",
    apps: ["desktop"],
    default_on: false,
    size: "M",
    min_size: "S",
    opens: "settings:calendar",
    feature: "calendar",
  },
  {
    key: "briefing",
    label: "Morning briefing",
    about: "The three lines worth reading first.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "M",
    min_size: "S",
    opens: "settings:briefing",
    feature: "briefing",
  },
  // ---- memory
  {
    key: "memory-tab",
    label: "Memory",
    about: "Everything Atlas remembers, and where to forget it.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "M",
    min_size: "S",
    opens: "stage:memory",
    feature: "memory-tab",
  },
  {
    key: "pinned-facts",
    label: "Always keep in mind",
    about: "Facts pinned to every answer.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "S",
    min_size: "S",
    opens: "settings:pinned",
    feature: "pinned-facts",
  },
  {
    key: "topics",
    label: "Topics",
    about: "A mode for each topic of what Atlas learns.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "S",
    min_size: "S",
    opens: "settings:topics",
    feature: "topics",
  },
  {
    key: "wiki",
    label: "Wiki",
    about: "The wiki Atlas builds from your notes.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "M",
    min_size: "S",
    opens: "settings:wiki",
    feature: "wiki",
  },
  {
    key: "galaxy",
    label: "Galaxy",
    about: "The names Atlas holds and the links between them.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "T",
    min_size: "L",
    opens: "stage:galaxy",
    feature: "galaxy",
  },
  // ---- screen and pictures
  {
    key: "pictures",
    label: "Pictures",
    about: "What Atlas has seen on your screen, and the pictures it kept.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "M",
    min_size: "S",
    opens: "settings:pictures",
    feature: "pictures",
  },
  // ---- study
  {
    key: "quiz",
    label: "Quiz me on a text",
    about: "Questions made from your own words.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "M",
    min_size: "S",
    opens: "settings:quiz",
    feature: "quiz",
  },
  {
    key: "decks",
    label: "Study decks",
    about: "The fading-card decks and the radar.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "M",
    min_size: "S",
    opens: "settings:decks",
    feature: "decks",
  },
  // ---- work
  {
    key: "focus",
    label: "Focus session",
    about: "One job at a time, until the bell.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "S",
    min_size: "S",
    opens: "settings:focus",
    feature: "focus",
  },
  {
    key: "jobs",
    label: "Background jobs",
    about: "Work that outlives the conversation.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "M",
    min_size: "S",
    opens: "settings:jobs",
    feature: "jobs",
  },
  // The "Undo shelf" card that stood here was retired on 2026-12-13 with the
  // shelf it opened (nothing on the PC ever filled it). Undo now sits under
  // the answer that made the change. A saved layout that still names "undo"
  // simply drops it, like any key this build does not know.
  // ---- voice
  {
    key: "voice-check",
    label: "Voice check",
    about: "Say one line and hear how it sounds.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "S",
    min_size: "S",
    opens: "settings:voice",
    feature: "voice-check",
  },
  // ---- the machine
  {
    key: "models",
    label: "Models",
    about: "Which model answers, and where it runs.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "M",
    min_size: "S",
    opens: "settings:models",
    feature: "models",
  },
  {
    key: "compute",
    label: "Compute",
    about: "What the graphics cards are doing.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "S",
    min_size: "S",
    opens: "settings:compute",
    feature: "compute",
  },
  {
    key: "skills",
    label: "Skills",
    about: "What Atlas has been taught to do.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "S",
    min_size: "S",
    opens: "settings:skills",
    feature: "skills",
  },
  // ---- money
  {
    key: "spending",
    label: "Spending",
    about: "Spending summaries from a bank file.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "M",
    min_size: "S",
    opens: "settings:spending",
    feature: "spending",
  },
  {
    key: "retirement",
    label: "Retirement what-if",
    about: "What the numbers look like later.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "M",
    min_size: "S",
    opens: "settings:retirement",
    feature: "retirement",
  },
  // ---- projects
  {
    key: "projects",
    label: "Projects",
    about: "What is on, and how far along it is.",
    apps: ["desktop", "phone"],
    default_on: false,
    size: "M",
    min_size: "S",
    opens: "settings:projects",
    feature: "projects",
  },
].map(freezeCardRow));

const BY_KEY = new Map(HOME_CARDS.map((card) => [card.key, card]));

/** What `about` says when a build is asked for a card it does not have. */
const UNKNOWN_ABOUT = "This build of Atlas does not have that card.";

/** The catalogue entry for one key, or null. */
export function homeCard(key) {
  return BY_KEY.get(key) || null;
}

/** Every card this app can draw, in catalogue order. `app` may be omitted. */
export function catalogueFor(app = null) {
  if (!app) return HOME_CARDS.slice();
  return HOME_CARDS.filter((card) => card.apps.includes(app));
}

/** The four size words, for the editor's buttons. */
export function sizeInfo(key) {
  return HOME_SIZES[key] || null;
}

/** The smallest size this card may become, as a size object (or null). */
export function minSizeOf(card) {
  if (!card) return null;
  return HOME_SIZES[card.min_size] || HOME_SIZES.S;
}

/** The size this card is drawn at when it is added, as a size object. */
export function defaultSizeOf(card) {
  if (!card) return null;
  const size = HOME_SIZES[card.size] || HOME_SIZES.M;
  const min = minSizeOf(card);
  // A default smaller than the minimum is a catalogue typo; the minimum wins,
  // because the minimum is the promise the editor keeps.
  return SIZE_ORDER.indexOf(size.key) < SIZE_ORDER.indexOf(min.key) ? min : size;
}

/* =========================================================================
 * 1. The document - closed world, one normalizer
 * ========================================================================= */

function textOf(value, max, fallback = "") {
  if (typeof value !== "string") return fallback;
  const trimmed = value.trim().replace(/\s+/g, " ");
  return trimmed ? trimmed.slice(0, max) : fallback;
}

function intIn(value, lo, hi, fallback) {
  const n = typeof value === "number" ? value : Number(value);
  if (!Number.isInteger(n) || n < lo || n > hi) return fallback;
  return n;
}

/** One card entry from untrusted data, or null when the key is not a card. */
function entryOf(raw, index) {
  if (!raw || typeof raw !== "object" || Array.isArray(raw)) return null;
  const key = textOf(raw.key, 40);
  if (!BY_KEY.has(key)) return null;
  return {
    key,
    on: typeof raw.on === "boolean" ? raw.on : true,
    order: intIn(raw.order, 0, MAX_HOME_CARDS, index),
  };
}

/**
 * The document this build means. CLOSED WORLD, exactly `normalizeLayout`'s
 * rule: only catalogue keys survive, a duplicate keeps its first place, `order`
 * is re-numbered 0..n-1 in the order the entries sorted to, unknown fields are
 * dropped (never copied through), and a wrong or missing `version` is not
 * repaired field by field - it is replaced by the default document, because
 * guessing what an older document meant is how a layout silently becomes a
 * different one.
 */
export function normalizeHomeCards(doc) {
  if (!doc || typeof doc !== "object" || Array.isArray(doc)) return defaultHomeCards();
  if (doc.version !== HOME_CARDS_VERSION) return defaultHomeCards();
  const seen = new Set();
  const cards = [];
  for (const raw of Array.isArray(doc.cards) ? doc.cards : []) {
    const entry = entryOf(raw, cards.length);
    if (!entry || seen.has(entry.key)) continue;
    if (cards.length >= MAX_HOME_CARDS) break;
    seen.add(entry.key);
    cards.push(entry);
  }
  cards.sort((a, b) => a.order - b.order || a.key.localeCompare(b.key));
  cards.forEach((entry, index) => { entry.order = index; });
  return {
    version: HOME_CARDS_VERSION,
    cards,
    updated_at: intIn(doc.updated_at, 0, 2 ** 52, 0),
  };
}

/** A fresh document holding exactly the catalogue's default-on cards. */
export function defaultHomeCards() {
  const cards = HOME_CARDS.filter((card) => card.default_on)
    .map((card, index) => ({ key: card.key, on: true, order: index }));
  return { version: HOME_CARDS_VERSION, cards, updated_at: 0 };
}

/** Whether a document is exactly the shipped default (so the editor can say so). */
export function isDefaultHomeCards(doc) {
  const clean = normalizeHomeCards(doc);
  const base = defaultHomeCards();
  if (clean.cards.length !== base.cards.length) return false;
  return clean.cards.every((entry, index) => {
    const other = base.cards[index];
    return other && entry.key === other.key && entry.on === other.on;
  });
}

/**
 * The cards the main screen actually draws, in order, for one app.
 *
 * A card the owner folded away (`on: false`) stays in the document and in the
 * editor's own list, so it can be drawn again - but it is NOT drawn here. That
 * is the promise the "Fold away" note makes.
 */
export function homeCardsFor(doc, app = "desktop") {
  const clean = normalizeHomeCards(doc);
  return clean.cards
    .filter((entry) => {
      const card = BY_KEY.get(entry.key);
      return Boolean(card) && card.apps.includes(app) && entry.on !== false;
    })
    .sort((a, b) => a.order - b.order)
    .map((entry) => ({ ...entry, card: BY_KEY.get(entry.key) }));
}

/** The catalogue cards this app can draw that are NOT on the main screen. */
export function missingHomeCards(doc, app = "desktop") {
  const clean = normalizeHomeCards(doc);
  const have = new Set(clean.cards.map((entry) => entry.key));
  return catalogueFor(app).filter((card) => !have.has(card.key));
}

/** The cards another app draws and this one does not, for an honest note. */
export function cardsOnlyOnOtherApp(doc, app = "desktop") {
  const clean = normalizeHomeCards(doc);
  const other = app === "phone" ? "desktop" : "phone";
  return clean.cards
    .map((entry) => BY_KEY.get(entry.key))
    .filter((card) => card && !card.apps.includes(app) && card.apps.includes(other));
}

/* =========================================================================
 * 2. The one reducer - add, remove, reorder, switch off
 * ========================================================================= */

/** Re-number `order` contiguously in array order. */
function renumberHomeCards(cards) {
  cards.forEach((entry, index) => { entry.order = index; });
  return cards;
}


/**
 * One action -> `{ doc, changed, refused, note }`. Pure: never mutates `doc`,
 * always returns a document that is a fixed point of `normalizeHomeCards`.
 * Every input - the Add button, the Remove button, the arrow keys, a reset and
 * the tests - calls this ONE function, which is what makes the editor's promise
 * mechanical rather than a matter of remembering.
 */
export function applyHomeAction(doc, action) {
  const base = normalizeHomeCards(doc);
  const act = action && typeof action === "object" ? action : {};
  const cards = base.cards.map((entry) => ({ ...entry }));
  const find = (key) => cards.find((entry) => entry.key === key);
  const say = (changed, note = "", refused = false) => {
    const next = changed
      ? normalizeHomeCards({ ...base, cards: renumberHomeCards(cards),
        updated_at: Math.floor(Date.now() / 1000) })
      : base;
    return { doc: next, changed, refused, note };
  };
  const refuse = (note) => ({ doc: base, changed: false, refused: true, note });

  switch (act.type) {
    case "addCard": {
      const card = BY_KEY.get(textOf(act.key, 40));
      if (!card) return refuse("That is not a feature this HUD can put on the main screen.");
      if (find(card.key)) return refuse(`${card.label} is already on the main screen.`);
      if (cards.length >= MAX_HOME_CARDS) return refuse("The main screen is full.");
      const at = act.index === undefined
        ? cards.length
        : clampInt(act.index, 0, cards.length, cards.length);
      cards.splice(at, 0, { key: card.key, on: true, order: at });
      return say(true, `${card.label} is on the main screen.`);
    }
    case "removeCard": {
      const key = textOf(act.key, 40);
      const card = BY_KEY.get(key);
      const at = cards.findIndex((entry) => entry.key === key);
      if (at < 0) return refuse(`${card ? card.label : "That card"} is not on the main screen.`);
      cards.splice(at, 1);
      return say(true, `${card ? card.label : key} is off the main screen.`);
    }
    case "moveCard": {
      const key = textOf(act.key, 40);
      const card = BY_KEY.get(key);
      const at = cards.findIndex((entry) => entry.key === key);
      if (at < 0) return refuse(`${card ? card.label : "That card"} is not on the main screen.`);
      let to;
      if (act.index !== undefined) {
        to = clampInt(act.index, 0, cards.length - 1, at);
      } else {
        const delta = clampInt(act.delta, -MAX_HOME_CARDS, MAX_HOME_CARDS, 0);
        to = clampInt(at + delta, 0, cards.length - 1, at);
      }
      if (to === at) {
        return { doc: base, changed: false, refused: false, note: "" };
      }
      cards.splice(to, 0, cards.splice(at, 1)[0]);
      return say(true, `${card ? card.label : key} moved ${to < at ? "up" : "down"}.`);
    }
    case "setCardOn": {
      const key = textOf(act.key, 40);
      const card = BY_KEY.get(key);
      const entry = find(key);
      if (!entry) return refuse(`${card ? card.label : "That card"} is not on the main screen.`);
      const want = act.on === undefined ? !entry.on : Boolean(act.on);
      if (entry.on === want) return { doc: base, changed: false, refused: false, note: "" };
      entry.on = want;
      return say(true, `${card ? card.label : key} is ${want ? "drawn" : "folded away"}.`);
    }
    case "resetHome": {
      if (isDefaultHomeCards(base)) {
        return { doc: base, changed: false, refused: false, note: "That is already the usual set." };
      }
      return {
        doc: defaultHomeCards(),
        changed: true,
        refused: false,
        note: "Back to the usual four cards.",
      };
    }
    default:
      return refuse("That is not an edit this HUD knows.");
  }
}

/* =========================================================================
 * 3. The off state - never blank, never raw JSON
 * ========================================================================= */

/**
 * What a card draws, given what the screen knows about its feature.
 *
 * `availability` is a plain object: `{ key: "on" | "off" | "missing" }`. A key
 * that is absent, or whose value is anything else, means **not asked** - and
 * "not asked" is drawn as a normal card, because "I have not checked" is not
 * "turned off". That is the same honesty rule `/api/status` runs on: a latch
 * that is `null` is "the PC has not said", never "not latched".
 */
export function cardState(key, availability = null) {
  const said = availability && typeof availability === "object"
    ? availability[key] : undefined;
  if (said === "on") return "on";
  if (said === "off") return "off";
  if (said === "missing") return "missing";
  return "on";
}

/**
 * The words a card draws for its state. Never empty, never JSON: the `off` and
 * `missing` lines are whole sentences an owner can act on.
 */
export function stateWords(card, state) {
  const label = card && card.label ? card.label : "This card";
  if (state === "off") return `${label} is turned off. Turn it on in Settings.`;
  if (state === "missing") return `${label} is not on this PC yet.`;
  return (card && card.about) || UNKNOWN_ABOUT;
}

/* =========================================================================
 * 4. Reading and writing the document (portability, the store, the tests)
 * ========================================================================= */

/** The document as JSON text, for a backup, a paste or the backend route. */
export function homeCardsJson(doc) {
  const clean = normalizeHomeCards(doc);
  return JSON.stringify({
    version: clean.version,
    cards: clean.cards.map((entry) => ({ key: entry.key, on: entry.on, order: entry.order })),
    updated_at: clean.updated_at,
  });
}

/** A stored or pasted document, or null when it is not even an object. */
export function parseHomeCards(text) {
  if (typeof text !== "string" || !text.trim()) return null;
  let value;
  try {
    value = JSON.parse(text);
  } catch {
    return null;
  }
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  return normalizeHomeCards(value);
}

/** The catalogue as the plain rows the phone reads (no functions, no Map). */
export function catalogueRows() {
  return HOME_CARDS.map((card) => ({
    key: card.key,
    label: card.label,
    about: card.about,
    apps: card.apps.slice(),
    default_on: card.default_on,
    size: card.size,
    min_size: card.min_size,
    opens: card.opens,
    feature: card.feature,
  }));
}

/** One line saying what the main screen holds, for the editor's status line. */
export function describeHomeCards(doc) {
  const clean = normalizeHomeCards(doc);
  if (!clean.cards.length) return "The main screen has no feature cards.";
  const words = clean.cards.map((entry) => {
    const card = BY_KEY.get(entry.key);
    return card ? card.label : entry.key;
  });
  return `Main screen: ${words.join(", ")}.`;
}

/** Human words for the five regions (the registry's own vocabulary). */
export const REGION_LABEL = Object.freeze({
  header: "Header",
  left_rail: "Left rail",
  stage_top: "Stage top",
  stage_main: "Stage",
  right_rail: "Right rail",
});

/** The regions H2 lets a panel card live in. */
export const EDIT_REGIONS = Object.freeze(["left_rail", "stage_top", "right_rail"]);

/**
 * The cards H2 can actually move: the ones whose DOM is a standalone section.
 * `approvals` is here (protected: it may move, it may never be hidden, and its
 * region is locked by the ruling). Everything else in the registry is FIXED:
 * the main stage, the composer, the Galaxy view, the header controls and any
 * card whose DOM does not exist on this page yet.
 */
export const MOVABLE_IDS = Object.freeze([
  "nav",
  "lanes",
  "systems",
  "bar_launcher",
  "approvals",
  "calendar",
  "waiting",
  "telemetry",
  "tools",
  "brain_stats",
  "budget",
  "voice_stats",
]);

/** Card id -> the existing DOM element(s) that make up that card. */
export const CARD_DOM = Object.freeze({
  nav: ["#rail-nav"],
  lanes: ["#rail-lanes"],
  systems: ["#rail-systems"],
  bar_launcher: ["#hud-open-bar"],
  approvals: ["#approvals", "#initiative"],
  calendar: ["#rail-calendar"],
  waiting: ["#rail-waiting"],
  telemetry: ["#rail-telemetry"],
  tools: ["#rail-tools"],
  brain_stats: ["#rail-memory"],
  budget: ["#rail-budget"],
  voice_stats: ["#rail-voice"],
});

/** Cards that H2 shows but deliberately does not reparent, with their reason. */
export const FIXED_IDS = Object.freeze({
  emergency_stop: "Stop everything is a fixed control in the header (Alt+Shift+X also works).",
  voice_controls: "The voice controls stay beside the composer.",
  conversation: "The conversation is the main stage.",
  composer: "The ask box is the main stage.",
  galaxy: "The Galaxy is the main stage's tab, not a panel card.",
  reminders: "Reminders and Today open in the main stage.",
  memory: "Memory opens in the main stage.",
});
export const FIXED_REASON = "This part of the HUD stays where it is.";

const REGION_SET = new Set(EDIT_REGIONS);
const MOVABLE_SET = new Set(MOVABLE_IDS);
const PROTECTED_SET = new Set(
  CARD_REGISTRY.filter((card) => card.protected).map((card) => card.id),
);

/**
 * A CARD ADDED TO THE HUD AFTER THE OWNER SAVED A LAYOUT (2026-10-29).
 *
 * The owner's rule: every easily-accessible feature must be addable to the main
 * screen from Edit HUD. A saved layout document is a CLOSED list - a card it
 * does not name gets no shell, is drawn nowhere and is listed nowhere - so a
 * card added in a later release would be both invisible AND unaddable for
 * anyone who had ever saved a layout, which is the owner. Adding a registry row
 * alone therefore is not enough; this is the other half.
 *
 * A movable card the registry knows and the document does not carry is put back
 * at its registry defaults, IN MEMORY. Nothing is written: opening the HUD is
 * not an edit, and the first real change the owner makes saves the document
 * that by then already carries the card. `normalizeLayout` is what re-sorts
 * everything, so the restored card lands in its own region and order.
 */
export function withRegistryCards(doc) {
  const layout = normalizeLayout(doc);
  const have = new Set(layout.cards.map((card) => card.id));
  const missing = MOVABLE_IDS.filter((id) => !have.has(id));
  if (!missing.length) return layout;
  return normalizeLayout({
    ...layout,
    cards: layout.cards.concat(missing.map((id) => cardRow(id, {}))),
  });
}
const CARD_BY_ID = new Map(CARD_REGISTRY.map((card) => [card.id, card]));

/* =========================================================================
 * 1. The pure reducer - ONE writer for every input
 * ========================================================================= */

function orderInRegion(cards, region) {
  return cards
    .filter((card) => card.region === region)
    .sort((a, b) => a.order - b.order || String(a.id).localeCompare(String(b.id)));
}

/** Re-number `order` contiguously 0..n-1 in each region (canonical order). */
function renumber(cards) {
  const out = [];
  for (const region of REGIONS) {
    orderInRegion(cards, region).forEach((card, index) => {
      out.push({ ...card, order: index });
    });
  }
  return out;
}

/**
 * One action -> `{ layout, changed, refused, note }`. Pure: never mutates
 * `layout`, always returns a document that is a fixed point of `normalizeLayout`.
 */
export function applyAction(layout, action, { pendingCount = 0 } = {}) {
  const base = normalizeLayout(layout);
  const act = action && typeof action === "object" ? action : {};
  const cards = base.cards.map((card) => ({ ...card, options: { ...card.options } }));
  const find = (id) => cards.find((card) => card.id === id);
  const say = (changed, note = "", refused = false) => {
    const doc = changed ? normalizeLayout(baseDocument(base, cards)) : base;
    if (changed) doc.updated_at = Math.floor(Date.now() / 1000);
    return { layout: doc, changed, refused, note };
  };
  const refuse = (note) => ({ layout: base, changed: false, refused: true, note });
  const whole = (next, note) => {
    const doc = normalizeLayout(next);
    doc.updated_at = Math.floor(Date.now() / 1000);
    return { layout: doc, changed: true, refused: false, note };
  };

  switch (act.type) {
    case "moveCard": {
      const card = find(act.id);
      if (!card) return refuse("That card is not in this layout.");
      if (!MOVABLE_SET.has(card.id)) return refuse(FIXED_REASON);
      if (!REGION_SET.has(act.region)) return refuse("That is not a region this editor can move a card to.");
      if (PROTECTED_SET.has(card.id)) {
        return refuse(`${CARD_BY_ID.get(card.id).label} always stays in ${REGION_LABEL[card.region]}.`);
      }
      if (card.region === act.region) {
        return { layout: base, changed: false, refused: false, note: `${CARD_BY_ID.get(card.id).label} is already in ${REGION_LABEL[act.region]}.` };
      }
      const target = orderInRegion(cards, act.region);
      const index = clampInt(act.index, 0, target.length, target.length);
      target.splice(index, 0, card);
      target.forEach((entry, at) => { entry.order = at; });
      card.region = act.region;
      const source = orderInRegion(cards, base.cards.find((c) => c.id === card.id).region)
        .filter((entry) => entry.id !== card.id);
      source.forEach((entry, at) => { entry.order = at; });
      return say(true, `${CARD_BY_ID.get(card.id).label} moved to ${REGION_LABEL[act.region]}.`);
    }
    case "reorderCard": {
      const card = find(act.id);
      if (!card) return refuse("That card is not in this layout.");
      if (!MOVABLE_SET.has(card.id)) return refuse(FIXED_REASON);
      const list = orderInRegion(cards, card.region);
      const at = list.findIndex((entry) => entry.id === card.id);
      const to = clampInt(at + clampInt(act.delta, -50, 50, 0), 0, list.length - 1, at);
      if (to === at) return { layout: base, changed: false, refused: false, note: "" };
      list.splice(to, 0, list.splice(at, 1)[0]);
      list.forEach((entry, index) => { entry.order = index; });
      return say(true, `${CARD_BY_ID.get(card.id).label} moved ${to < at ? "up" : "down"}.`);
    }
    case "toggleCollapsed": {
      const card = find(act.id);
      if (!card) return refuse("That card is not in this layout.");
      card.collapsed = act.collapsed === undefined ? !card.collapsed : Boolean(act.collapsed);
      const shown = effectiveCollapsed(card, pendingCount);
      return say(true, `${CARD_BY_ID.get(card.id).label} is ${shown ? "folded" : "open"}.`);
    }
    case "setVisible": {
      const card = find(act.id);
      if (!card) return refuse("That card is not in this layout.");
      const want = act.visible === undefined ? !card.visible : Boolean(act.visible);
      if (PROTECTED_SET.has(card.id) && !want) return refuse(`${CARD_BY_ID.get(card.id).label} can never be hidden.`);
      if (!MOVABLE_SET.has(card.id)) return refuse(FIXED_REASON);
      card.visible = want;
      return say(true, `${CARD_BY_ID.get(card.id).label} is ${want ? "shown" : "hidden"}.`);
    }
    // Chat-made sizes (2026-12-06, "make the conversation wider"): one word
    // from CHAT_SIZE_WORDS changes the card's own columns and rows inside the
    // limits the layout document already enforces. Fixed parts of the HUD keep
    // their size, exactly as they keep their place.
    case "setSize": {
      const card = find(act.id);
      if (!card) return refuse("That card is not in this layout.");
      if (!MOVABLE_SET.has(card.id)) return refuse(FIXED_REASON);
      const word = String(act.change || "");
      if (!CHAT_SIZE_WORDS.includes(word)) return refuse("That is not a size this HUD knows.");
      const label = CARD_BY_ID.get(card.id).label;
      let cols = card.col_span;
      let rows = card.row_span;
      if (word === "wider" || word === "bigger") cols += CHAT_COL_STEP;
      if (word === "narrower" || word === "smaller") cols -= CHAT_COL_STEP;
      if (word === "taller" || word === "bigger") rows += 1;
      if (word === "shorter" || word === "smaller") rows -= 1;
      if (word === "full") cols = 12;
      if (word === "half") cols = 6;
      cols = clampInt(cols, CHAT_MIN_COLS, 12, card.col_span);
      rows = clampInt(rows, 1, 4, card.row_span);
      if (cols === card.col_span && rows === card.row_span) {
        const edge = word === "wider" || word === "taller" || word === "bigger" || word === "full"
          ? "as big as it goes" : "as small as it goes";
        return { layout: base, changed: false, refused: false, note: `${label} is already ${edge}.` };
      }
      card.col_span = cols;
      card.row_span = rows;
      return say(true, `${label} is now ${cols} of 12 columns wide and ${rows} high.`);
    }
    case "resetToPreset": {
      const preset = PRESETS.find((entry) => entry.id === act.id);
      if (!preset) return refuse("That preset does not exist.");
      return { layout: presetLayout(preset.id), changed: true, refused: false, note: `Reset to ${layoutDisplayName(preset.id)}.` };
    }
    // The saved-layout choices (2026-11-30: they live in Edit HUD now). Each
    // one answers with a whole normalized document that keeps the library.
    case "usePreset": {
      const preset = PRESETS.find((entry) => entry.id === act.id);
      if (!preset) return refuse("That layout does not exist.");
      if (base.id === preset.id) return { layout: base, changed: false, refused: false, note: "" };
      return whole({ ...presetLayout(preset.id), user_presets: userLayouts(base) },
        `Layout: ${layoutDisplayName(preset.id)}.`);
    }
    case "useUserLayout": {
      const entry = userLayouts(base).find((item) => item.id === act.id);
      if (!entry) return refuse("That layout is not saved here.");
      if (base.id === entry.id) return { layout: base, changed: false, refused: false, note: "" };
      return whole(applyUserLayout(base, entry.id), `Layout: ${entry.name}.`);
    }
    case "renameUserLayout": {
      const renamed = renameUserLayout(base, act.id, act.name);
      if (renamed.refused) return refuse(renamed.refused);
      const entry = userLayouts(renamed.doc).find((item) => item.id === act.id);
      return whole(renamed.doc, `Renamed to "${entry.name}".`);
    }
    case "deleteUserLayout": {
      const entry = userLayouts(base).find((item) => item.id === act.id);
      if (!entry) return refuse("That layout is not saved here.");
      return whole(deleteUserLayout(base, entry.id), `Deleted "${entry.name}".`);
    }
    case "duplicateLayout": {
      const copy = duplicateLayout(base);
      if (copy.refused) return refuse(copy.refused);
      return whole(copy.doc, `Saved as "${copy.doc.name}".`);
    }
    case "replaceLayout": {
      const doc = normalizeLayout(act.layout);
      return { layout: doc, changed: true, refused: false, note: act.note || "" };
    }
    default:
      return refuse("That is not an edit this HUD knows.");
  }
}

/** The size words chat may use, the step a "wider" or "narrower" takes (a
 *  quarter of the 12 columns), and the narrowest a card may be made. */
export const CHAT_SIZE_WORDS = Object.freeze([
  "wider", "narrower", "taller", "shorter", "bigger", "smaller", "full", "half",
]);
const CHAT_COL_STEP = 3;
const CHAT_MIN_COLS = 3;

/** Rebuild a document from an edited card list (keeps every other field). */
function baseDocument(source, cards) {
  return {
    ...source,
    cards: renumber(cards),
    updated_at: Math.floor(Date.now() / 1000),
  };
}

function clampInt(value, lo, hi, fallback) {
  const n = typeof value === "number" ? value : Number(value);
  if (!Number.isInteger(n)) return fallback;
  return Math.min(hi, Math.max(lo, n));
}

/* =========================================================================
 * 2. The editor: rendering, toolbar, drawers, autosave, undo
 * ========================================================================= */

/** The actions that choose or manage whole layouts. They already name the
 *  document to keep, so the "first edit of a built-in makes a copy" step is
 *  skipped for them. */
const LAYOUT_LIBRARY_ACTIONS = new Set([
  "usePreset", "useUserLayout", "renameUserLayout", "deleteUserLayout", "duplicateLayout",
]);

/** The Cards drawer's column headings, in plain words. */
const COLUMN_WORDS = Object.freeze({
  left_rail: "Left column",
  stage_top: "Top of the middle",
  right_rail: "Right column",
});

const SAVE_DEBOUNCE_MS = 400;
const UNDO_LIMIT = 50;

/** This window's own key for the main-screen cards (DESIGN.md section 4). */
const HOME_STORE_KEY = "jarvis.hud.home_cards.v1";

/**
 * Mount the editor on the live page. Returns a controller; the page's own
 * glue calls this once. Safe to call in a plain browser: without the shell
 * there is no save road, so the button hides itself (the tests that need it
 * stub the shell).
 */
export function mountHudEditor(options = {}) {
  const doc = options.document || globalThis.document;
  if (!doc) throw new Error("hud-edit needs a document");
  const store = options.store || { loadLayout, saveLayout };
  const shellPresent = typeof options.shellPresent === "boolean"
    ? options.shellPresent
    : Boolean(globalThis.__TAURI__ && globalThis.__TAURI__.core);
  let layout = null;
  let editing = false;
  let entrySnapshot = null;
  const undoStack = [];
  let saveTimer = null;
  let saving = false;
  let lastSavedAt = null;
  const cardShells = new Map();   // id -> shell element
  const regionEls = new Map();    // region -> element
  let statusEl = null;
  let barEl = null;
  let badgeEl = null;
  let editTab = "cards";       // the drawer the bar names (Cards by default)
  let drawerOpen = null;       // which drawer is actually unfolded, or none
  let selectedCard = null;     // the ONE card the canvas outlines as picked
  let layoutPrompt = null;     // {kind: "rename"|"delete", id, value} in Layouts
  let homeDoc = null;      // the main screen's feature cards
  let homeStrip = null;    // the strip they are drawn in

  const byId = (id) => doc.getElementById(id);
  const labelOf = (id) => (CARD_BY_ID.get(id) || { label: id }).label;
  const pendingCount = () => {
    try {
      const text = byId("appr-badge") ? byId("appr-badge").textContent : "";
      const n = parseInt(String(text).replace(/[^0-9]/g, ""), 10);
      return Number.isFinite(n) ? n : 0;
    } catch { return 0; }
  };

  function announce(words) {
    if (!statusEl) return;
    statusEl.textContent = words;
  }

  // ---------------------------------------------------------------- regions
  function ensureRegions() {
    if (regionEls.size) return;
    const shell = byId("shell");
    const left =
      (doc.querySelector(".rail.left") || null);
    const right = byId("rail-right");
    const stage = byId("stage");
    if (left) {
      const el = doc.createElement("div");
      el.className = "hud-region hud-region-left";
      el.setAttribute("data-hud-region", "left_rail");
      el.setAttribute("aria-label", REGION_LABEL.left_rail);
      left.insertBefore(el, byId("rail-nav"));
      regionEls.set("left_rail", el);
    }
    if (stage) {
      const el = doc.createElement("div");
      el.className = "hud-region hud-region-stage-top";
      el.setAttribute("data-hud-region", "stage_top");
      el.setAttribute("aria-label", REGION_LABEL.stage_top);
      stage.insertBefore(el, byId("banner") || stage.firstChild);
      regionEls.set("stage_top", el);
    }
    if (right) {
      const el = doc.createElement("div");
      el.className = "hud-region hud-region-right";
      el.setAttribute("data-hud-region", "right_rail");
      el.setAttribute("aria-label", REGION_LABEL.right_rail);
      right.insertBefore(el, byId("rail-close") ? byId("rail-close").nextSibling : right.firstChild);
      regionEls.set("right_rail", el);
    }
    if (!regionEls.size && shell) {
      // A very old page with no rails at all: one region so edit mode still
      // has somewhere honest to say it cannot move anything.
      const el = doc.createElement("div");
      el.className = "hud-region";
      el.setAttribute("data-hud-region", "right_rail");
      shell.appendChild(el);
      regionEls.set("right_rail", el);
    }
  }

  function makeShell(id) {
    const shell = doc.createElement("section");
    shell.className = "hud-card";
    shell.setAttribute("data-hud-card", id);
    shell.setAttribute("aria-label", labelOf(id));
    const head = doc.createElement("header");
    head.className = "hud-card-head";
    const title = doc.createElement("span");
    title.className = "hud-card-title";
    title.textContent = labelOf(id);
    head.appendChild(title);
    // The hover hint (Q6, 2026-11-09): while Edit HUD is on, every editable
    // card says what a click on it does. It is drawn on hover only, so the
    // canvas is not a wall of labels, and it is never a control of its own -
    // the card itself is the control (`onMainScreenClick` selects it).
    const pill = doc.createElement("span");
    pill.className = "hud-card-edit-pill";
    pill.setAttribute("aria-hidden", "true");
    pill.textContent = "Click to edit";
    head.appendChild(pill);
    // Shown only while the card is hidden and Edit HUD is on: the ghost needs
    // to say what state the card is in, not just look dimmer.
    const word = doc.createElement("span");
    word.className = "hud-card-hidden-word";
    word.textContent = "hidden";
    word.hidden = true;
    head.appendChild(word);
    head.appendChild(buildToolbar(id));
    const body = doc.createElement("div");
    body.className = "hud-card-body";
    shell.appendChild(head);
    shell.appendChild(body);
    cardShells.set(id, shell);
    // Move the real card nodes in ONCE; ids and listeners are not cloned.
    for (const selector of CARD_DOM[id] || []) {
      const node = doc.querySelector(selector);
      if (node) body.appendChild(node);
    }
    return shell;
  }

  function buildToolbar(id) {
    const wrap = doc.createElement("div");
    wrap.className = "hud-card-tools";
    wrap.setAttribute("role", "group");
    wrap.setAttribute("aria-label", `${labelOf(id)} layout controls`);
    const button = (command, text, title, extra = {}) => {
      const b = doc.createElement("button");
      b.type = "button";
      b.className = "hud-tool";
      b.setAttribute("data-hud-edit-command", command);
      b.setAttribute("data-hud-edit-card", id);
      b.textContent = text;
      b.title = title;
      b.setAttribute("aria-label", title);
      if (extra.disabled) {
        b.disabled = true;
        b.setAttribute("aria-disabled", "true");
      }
      if (extra.reason) b.setAttribute("title", `${title}\n${extra.reason}`);
      return b;
    };
    // The words that turn a row of glyphs into plain choices (Q6/Q9,
    // 2026-11-09). They are decoration for the eye only: every button
    // keeps its own aria-label, so a screen reader hears the control.
    const word = (text) => {
      const span = doc.createElement("span");
      span.className = "hud-tool-word";
      span.setAttribute("aria-hidden", "true");
      span.textContent = text;
      return span;
    };
    const protectedCard = PROTECTED_SET.has(id);
    const fixed = !MOVABLE_SET.has(id);

    // ---- Move: -----------------------------------------------------------
    // Four buttons, in the order the owner reads them: the two columns either
    // side, and up/down inside the column it is in now. The column buttons are
    // how a card changes column (ruling 27: one pointer, one press), and
    // they move the card on screen at once (doAction -> render).
    wrap.appendChild(word("Move:"));
    wrap.appendChild(button("left", "\u25c0 Left Column",
      `Move ${labelOf(id)} to the column on its left`,
      { disabled: fixed || protectedCard }));
    wrap.appendChild(button("up", "\u25b2 Move Up", `Move ${labelOf(id)} up`, { disabled: fixed }));
    wrap.appendChild(button("down", "\u25bc Move Down", `Move ${labelOf(id)} down`, { disabled: fixed }));
    wrap.appendChild(button("right", "Right Column \u25b6",
      `Move ${labelOf(id)} to the column on its right`,
      { disabled: fixed || protectedCard }));
    // The same direct region selector the toolbar always had, KEPT IN THE DOM
    // and driven by hud.mjs and the field test (they set its value and fire
    // `change`), but not drawn: the two column buttons above are its visible
    // form now. Hiding it keeps one handler (`onRegionChange`) for both.
    const regionWrap = doc.createElement("label");
    regionWrap.className = "hud-tool-select hud-tool-under";
    regionWrap.textContent = "Move to";
    const select = doc.createElement("select");
    select.setAttribute("data-hud-edit-region", id);
    select.setAttribute("aria-label", `Move ${labelOf(id)} to another region`);
    for (const region of EDIT_REGIONS) {
      const option = doc.createElement("option");
      option.value = region;
      option.textContent = REGION_LABEL[region];
      select.appendChild(option);
    }
    select.disabled = fixed || protectedCard;
    if (protectedCard) select.title = `${labelOf(id)} always stays in ${REGION_LABEL[(CARD_BY_ID.get(id) || {}).region] || "its region"}.`;
    if (fixed) select.title = FIXED_IDS[id] || FIXED_REASON;
    regionWrap.appendChild(select);
    wrap.appendChild(regionWrap);

    // ---- Visibility: -----------------------------------------------------
    // One control, both directions (the 2026-10-28 field-test fix), in plain
    // words. A protected surface never shows a hide button that could work:
    // its control IS the locked badge, and it is disabled (hud.mjs reads that
    // and the reason in its title).
    wrap.appendChild(word("Visibility:"));
    const hide = button("hide", "Hide this card", `Hide ${labelOf(id)}`,
      { disabled: fixed || protectedCard });
    if (protectedCard) {
      hide.setAttribute("aria-description", `${labelOf(id)} can never be hidden.`);
    }
    if (fixed) hide.setAttribute("title", `${FIXED_IDS[id] || FIXED_REASON}`);
    wrap.appendChild(hide);
    // Fold is not in the review's three groups, but it is an edit-mode
    // behaviour the field test and hud.mjs both drive, so it stays - quietly,
    // after Visibility, in the same plain register.
    wrap.appendChild(button("collapse", "Fold", `Fold ${labelOf(id)}`));
    return wrap;
  }

  function ensureShells() {
    for (const card of layout.cards) {
      if (!MOVABLE_SET.has(card.id)) continue;
      if (cardShells.has(card.id)) continue;
      const shell = makeShell(card.id);
      const region = regionEls.get(EDIT_REGIONS.includes(card.region) ? card.region : "right_rail");
      if (region) region.appendChild(shell);
    }
    // The Atlas-bar button is created by the shell bootstrap after this page
    // runs; catch it the first time we render after it appears.
    if (MOVABLE_SET.has("bar_launcher") && !cardShells.has("bar_launcher") && byId("hud-open-bar")) {
      const shell = makeShell("bar_launcher");
      const region = regionEls.get(
        (layout.cards.find((c) => c.id === "bar_launcher") || {}).region || "left_rail",
      );
      if (region) region.appendChild(shell);
    }
  }

  function render() {
    ensureRegions();
    ensureShells();
    if (!layout) return;
    const pending = pendingCount();
    const byRegion = new Map(EDIT_REGIONS.map((region) => [region, []]));
    for (const card of layout.cards) {
      if (!MOVABLE_SET.has(card.id)) continue;
      const shell = cardShells.get(card.id);
      if (!shell) continue;
      const regionName = EDIT_REGIONS.includes(card.region) ? card.region : "right_rail";
      byRegion.get(regionName).push(card);
      // 2026-10-28 (the owner's Edit HUD field test): a hidden card must stay
      // reachable WHILE EDITING, or its own Show control can never be clicked
      // again. So in edit mode a hidden card is painted as a dimmed ghost (its
      // header and toolbar; the page CSS folds its body away, so the card
      // itself stays hidden). Outside edit mode the shell is hidden exactly as
      // the card is, as before.
      shell.hidden = !card.visible && !editing;
      shell.classList.toggle("hud-card-hidden", !card.visible);
      shell.classList.toggle("hud-card-collapsed", effectiveCollapsed(card, pending));
      shell.setAttribute("data-hud-movable", "yes");
      shell.style.setProperty("--hud-span", String(card.col_span));
      shell.style.setProperty("--hud-rows", String(card.row_span));
      shell.setAttribute(
        "data-hud-span",
        `${card.col_span}x${card.row_span}`,
      );
      const hiddenWord = shell.querySelector(".hud-card-hidden-word");
      if (hiddenWord) hiddenWord.hidden = card.visible;
      // The two column buttons are disabled at the column the card already
      // occupies - so a refusal is visible before it is pressed rather than a
      // sentence in the status line afterwards.
      const regionAt = EDIT_REGIONS.indexOf(card.region);
      const leftBtn = shell.querySelector('[data-hud-edit-command="left"]');
      const rightBtn = shell.querySelector('[data-hud-edit-command="right"]');
      if (leftBtn && !PROTECTED_SET.has(card.id) && MOVABLE_SET.has(card.id)) {
        leftBtn.disabled = regionAt <= 0;
        leftBtn.setAttribute("aria-disabled", String(regionAt <= 0));
      }
      if (rightBtn && !PROTECTED_SET.has(card.id) && MOVABLE_SET.has(card.id)) {
        rightBtn.disabled = regionAt < 0 || regionAt >= EDIT_REGIONS.length - 1;
        rightBtn.setAttribute("aria-disabled",
          String(regionAt < 0 || regionAt >= EDIT_REGIONS.length - 1));
      }
      const collapseBtn = shell.querySelector('[data-hud-edit-command="collapse"]');
      if (collapseBtn) {
        const folded = effectiveCollapsed(card, pending);
        collapseBtn.setAttribute("aria-pressed", folded ? "true" : "false");
        collapseBtn.textContent = folded ? "Open" : "Fold";
        collapseBtn.title = `${folded ? "Open" : "Fold"} ${labelOf(card.id)}`;
        collapseBtn.setAttribute("aria-label", collapseBtn.title);
      }
      const hideBtn = shell.querySelector('[data-hud-edit-command="hide"]');
      if (hideBtn) {
        // The same pattern as Fold above: the words name the action the press
        // takes, and aria-pressed says what the card is now. One control, both
        // directions - the field test found the old one could only hide.
        // A protected surface's control is the locked badge Q6 asks for: it is
        // disabled by `buildToolbar`, and its title still names the card so the
        // refusal is explained (`hud.mjs` reads both).
        const hidden = !card.visible;
        const locked = PROTECTED_SET.has(card.id);
        hideBtn.setAttribute("aria-pressed", hidden ? "true" : "false");
        hideBtn.textContent = locked
          ? "\uD83D\uDD12 Always visible for safety"
          : (hidden ? "Show this card" : "Hide this card");
        hideBtn.title = `${hidden ? "Show" : "Hide"} ${labelOf(card.id)}`;
        hideBtn.setAttribute("aria-label", locked
          ? `${labelOf(card.id)} is always visible for safety`
          : hideBtn.title);
      }
    }
    for (const [region, cards] of byRegion) {
      const el = regionEls.get(region);
      if (!el) continue;
      cards.sort((a, b) => a.order - b.order || a.id.localeCompare(b.id));
      for (const card of cards) {
        const shell = cardShells.get(card.id);
        if (shell && shell.parentElement !== el) el.appendChild(shell);
      }
    }
    doc.body.setAttribute("data-hud-edit", editing ? "on" : "off");
    if (barEl) barEl.hidden = !editing;
    if (!editing && badgeEl) badgeEl.setAttribute("aria-expanded", "false");
    if (editing) renderPanes();
    renderHomeStrip();
    updateBadge();
    updateRibbon();
    syncEditBand();
    if (options.onRender) {
      try { options.onRender(layout, { editing }); } catch { /* never break the page */ }
    }
  }

  /* THE RIBBON'S TWO LIVE PIECES (Q8): the layout's name and the number of
   * cards this layout is keeping hidden. Both are read from the document, so
   * they cannot drift from what the canvas shows. */
  function updateRibbon() {
    if (!barEl || !layout) return;
    const name = barEl.querySelector("#hud-edit-layout-name");
    if (name) name.textContent = currentLayoutName();
    const hidden = layout.cards.filter((card) => MOVABLE_SET.has(card.id) && !card.visible).length
      + normalizeHomeCards(homeDoc).cards.filter((entry) => entry.on === false).length;
    const cardsButton = byId("hud-edit-add-cards");
    if (cardsButton) {
      cardsButton.textContent = hidden ? `Cards (${hidden} hidden)` : "Cards";
      cardsButton.title = hidden
        ? `Show, hide or move cards. ${hidden} card${hidden === 1 ? " is" : "s are"} hidden.`
        : "Show, hide or move cards";
    }
  }

  /* THE SAFETY STRIP OWNS THE TOP OF THE WINDOW (Q14). `#hud-safety` is
   * `position: fixed` at the top centre and only the Studio shell reserves room
   * for it (hud-link.css); the ribbon is docked at the very top of the window
   * grid, so in every other shell it would be painted under that strip. This
   * measures the overlap once per render while editing and pushes the ribbon's
   * own content down by exactly that much - no fixed guess, no second band, and
   * nothing about the strip's own rules changes. */
  function syncEditBand() {
    if (!doc.body) return;
    const shell = byId("shell");
    const strip = byId("hud-safety");
    let band = 0;
    if (editing && shell && strip) {
      try {
        const shown = doc.defaultView ? doc.defaultView.getComputedStyle(strip).display : "none";
        if (shown && shown !== "none") {
          const style = doc.defaultView.getComputedStyle(shell);
          const already = parseFloat(style.paddingTop) || 0;
          const contentTop = shell.getBoundingClientRect().top + already;
          const stripBottom = strip.getBoundingClientRect().bottom;
          band = Math.max(0, Math.round(stripBottom - contentTop));
        }
      } catch { band = 0; }
    }
    doc.body.style.setProperty("--hud-edit-band", `${band}px`);
  }

  // -------------------------------------------------------------- save/undo
  function scheduleSave() {
    if (saveTimer) clearTimeout(saveTimer);
    if (saving) { saveTimer = setTimeout(scheduleSave, SAVE_DEBOUNCE_MS); return; }
    saveTimer = setTimeout(flushSave, SAVE_DEBOUNCE_MS);
  }

  async function flushSave() {
    saveTimer = null;
    saving = true;
    try {
      const answer = await store.saveLayout(layout);
      if (answer && answer.layout) layout = answer.layout;
      if (answer && answer.saved) {
        lastSavedAt = new Date();
        try {
          globalThis.dispatchEvent(new CustomEvent("jarvis:hud-layout-saved",
            { detail: layout }));
        } catch { /* an old engine: the badge still shows the name */ }
        announce("Saved.");
      } else {
        announce(`Not saved: ${(answer && answer.error) || "the PC refused the write"}.`);
      }
    } catch (error) {
      announce(`Not saved: ${error && error.message ? error.message : error}`);
    } finally {
      saving = false;
      render();
    }
  }

  /** One Undo step: both documents as they are now. Layout edits and the
   *  main-screen cards share the stack, so Undo and Cancel cover both. */
  function snapshotNow() {
    return { layout, home: homeDoc };
  }

  function remember() {
    undoStack.push(snapshotNow());
    if (undoStack.length > UNDO_LIMIT) undoStack.shift();
  }

  /** Put the main-screen cards back, and keep them stored that way. */
  function restoreHome(home) {
    if (home === homeDoc) return "";
    homeDoc = home;
    const answer = writeHomeDoc(homeDoc);
    return answer.saved ? "" : `Not saved: ${answer.error}.`;
  }

  function doAction(action, { snapshot = true } = {}) {
    const before = layout;
    const result = applyAction(layout, action, { pendingCount: pendingCount() });
    if (!result.changed) {
      if (result.note) announce(result.note);
      return result;
    }
    if (snapshot) remember();
    layoutPrompt = null;
    // H3 (Ruling 27): the first change to a SHIPPED layout is made to the
    // owner's copy, never silently to the built-in. Reset keeps a custom copy
    // a custom copy (its name and its saved layout survive a reset).
    let next = result.layout;
    let note = result.note;
    if (action.type === "resetToPreset") {
      if (isUserLayout(before)) {
        next = normalizeLayout({
          ...next,
          id: before.id,
          name: before.name,
          user_presets: userLayouts(before),
        });
      }
    } else if (!isUserLayout(before) && !LAYOUT_LIBRARY_ACTIONS.has(action.type)) {
      next = ensureCustomCopy(next);
      note = `${note ? `${note} ` : ""}Editing your copy "${next.name}".`;
    }
    layout = next;
    render();
    scheduleSave();
    if (note) announce(note);
    return { ...result, layout };
  }

  function undo() {
    const previous = undoStack.pop();
    if (!previous) { announce("Nothing to undo."); return; }
    layoutPrompt = null;
    const layoutMoved = previous.layout !== layout;
    layout = previous.layout;
    const failed = restoreHome(previous.home);
    render();
    if (layoutMoved) scheduleSave();
    announce(failed || "Undone.");
  }

  // H3-PM-2 (post-merge audit, 2026-10-22): entering edit mode must never
  // leave a protected card behind a closed rail. Every rail the current shell
  // slides away (or hides outright, like split-stage's right rail) is marked
  // `.edit-reveal`, which the page CSS brings on screen; leaving edit mode
  // removes the mark so the shell's own look returns untouched.
  const editRevealedRails = new Set();
  function revealRailsForEditing() {
    const view = doc.defaultView;
    const rails = [doc.querySelector(".rail.left"), doc.getElementById("rail-right")]
      .filter(Boolean);
    for (const rail of rails) {
      if (editing) {
        const style = view ? view.getComputedStyle(rail) : null;
        const box = rail.getBoundingClientRect();
        const hidden = !style || style.display === "none" || box.right <= 1
          || box.left >= (view ? view.innerWidth : 0) - 1;
        if (hidden) {
          rail.classList.add("edit-reveal");
          editRevealedRails.add(rail);
        }
      } else if (editRevealedRails.has(rail)) {
        rail.classList.remove("edit-reveal");
        editRevealedRails.delete(rail);
      }
    }
  }

  function setEditing(on) {
    const focusWasHere = Boolean(doc.activeElement && (doc.activeElement.id === "hud-edit-toggle"
      || (barEl && barEl.contains(doc.activeElement))));
    editing = Boolean(on);
    layoutPrompt = null;
    if (editing) {
      entrySnapshot = snapshotNow();
      undoStack.length = 0;
      editTab = "cards";          // the owner's default: Cards, no drawer open
      drawerOpen = null;
      selectedCard = null;
      if (doc.body) doc.body.setAttribute("data-hud-edit-tab", editTab);
      announce("");
    } else {
      drawerOpen = null;
      selectedCard = null;
      if (saveTimer) flushSave();
    }
    revealRailsForEditing();
    render();
    updateEditButton();
    // The button that was pressed has just been hidden: keep the keyboard on
    // the control that took its place.
    if (focusWasHere) {
      const next = byId(editing ? "hud-edit-add-cards" : "hud-edit-toggle");
      if (next && typeof next.focus === "function") next.focus();
    }
  }

  function updateEditButton() {
    const button = byId("hud-edit-toggle");
    if (!button) return;
    button.setAttribute("aria-pressed", editing ? "true" : "false");
    // ONE Done (2026-11-30): while editing, the ribbon's Done is the way out,
    // so this button steps aside instead of being a second one.
    button.hidden = editing || !shellPresent;
  }

  // ------------------------------------------------------------ interactions
  function cardFromEvent(target) {
    const shell = target && target.closest ? target.closest("[data-hud-card]") : null;
    return shell ? shell.getAttribute("data-hud-card") : null;
  }

  function onToolbarClick(event) {
    const button = event.target && event.target.closest
      ? event.target.closest("[data-hud-edit-command]") : null;
    if (!button) return;
    event.preventDefault();
    const id = button.getAttribute("data-hud-edit-card");
    const command = button.getAttribute("data-hud-edit-command");
    if (button.disabled) {
      announce(button.title || FIXED_REASON);
      return;
    }
    if (!editing) return;
    if (command === "up") doAction({ type: "reorderCard", id, delta: -1 });
    else if (command === "down") doAction({ type: "reorderCard", id, delta: 1 });
    else if (command === "left" || command === "right") {
      // The two plain-words column buttons (Q6, 2026-11-09): one region per
      // press, the SAME `moveCard` action the old `Move to` select sent, so the
      // document a click produces is identical to the one a select produces.
      const card = layout.cards.find((entry) => entry.id === id);
      if (!card) { announce(FIXED_REASON); return; }
      const at = EDIT_REGIONS.indexOf(card.region);
      const next = command === "left" ? at - 1 : at + 1;
      if (next < 0 || next >= EDIT_REGIONS.length) {
        announce(`${labelOf(id)} is already in ${REGION_LABEL[card.region]}.`);
        return;
      }
      doAction({ type: "moveCard", id, region: EDIT_REGIONS[next], index: 0 });
    } else if (command === "collapse") doAction({ type: "toggleCollapsed", id });
    else if (command === "hide") {
      // A real toggle (2026-10-28, the owner's field test). The setVisible
      // action already flips the card's own state when no value is given -
      // never a second mutation path, and never a hard-coded hide.
      doAction({ type: "setVisible", id });
    }
  }

  function onRegionChange(event) {
    const select = event.target && event.target.closest
      ? event.target.closest("[data-hud-edit-region]") : null;
    if (!select) return;
    const id = select.getAttribute("data-hud-edit-region");
    if (!editing) return;
    doAction({ type: "moveCard", id, region: select.value, index: 0 });
  }

  // -------------------------------------------------------------- key handling
  function onKeyDown(event) {
    if (event.key === "Escape") {
      if (editing && layoutPrompt) {
        event.preventDefault();
        layoutPrompt = null;
        renderPanes();
        return;
      }
      if (editing) {
        event.preventDefault();
        setEditing(false);
        announce("HUD editing finished.");
      }
      return;
    }
    if (editing && (event.ctrlKey || event.metaKey) && String(event.key).toLowerCase() === "z") {
      event.preventDefault();
      undo();
    }
  }

  // --------------------------------------------------------------------- bar
  /* THE EDIT HUD, SIMPLIFIED TWICE.
   *
   * 2026-10-31 (owner: "the edit hud needs to be way more simplified with the
   * options under menu tabs instead of everything all at once"): the bar kept
   * the four whole-edit controls and added four tabs.
   *
   * 2026-11-09 (owner's UI review, Q6-Q8): it is a DOCKED RIBBON now, on two
   * drawers instead of four tabs. `Panels` and `Advanced` are GONE (Q7 - the
   * Advanced tab had no controls at all, and the Panels tab duplicated the
   * column buttons each card already has): what they said is folded into the
   * Cards drawer as plain state chips (`Shown`, `Hidden`,
   * `\uD83D\uDD12 Required for Safety`). The four whole-edit controls keep their
   * ids and their handlers, and only their words and their place changed:
   * Undo, Reset to Default, Cancel (the old "Discard changes"), Done. */
  const EDIT_TABS = Object.freeze([
    ["cards", "Cards"], ["presets", "Presets"],
  ]);
  // The retired tab ids, kept as a one-way alias so a stale id (an old saved
  // session attribute, a script, a back-compat test) answers with the drawer
  // that replaced it instead of doing nothing at all.
  const RETIRED_TABS = Object.freeze([["panels", "cards"], ["advanced", "cards"]]);

  function paneFor(name) {
    return barEl ? barEl.querySelector(`[data-hud-edit-pane="${name}"]`) : null;
  }

  function setEditTab(name) {
    const retired = RETIRED_TABS.find(([id]) => id === name);
    const wanted = retired ? retired[1] : name;
    if (!EDIT_TABS.some(([id]) => id === wanted)) return;
    editTab = wanted;
    if (doc.body) doc.body.setAttribute("data-hud-edit-tab", wanted);
    renderPanes();
  }

  /** The drawer a button opens, or `null` when it is already open (a toggle). */
  function toggleDrawer(name) {
    const wanted = editTab === name && drawerOpen === name ? null : name;
    drawerOpen = wanted;
    if (wanted) {
      editTab = wanted;
      if (doc.body) doc.body.setAttribute("data-hud-edit-tab", wanted);
    }
    renderPanes();
  }

  /** Select ONE card (the outline on the canvas says which one), or none. */
  function selectEditCard(id) {
    if (id && !MOVABLE_SET.has(id)) return;
    selectedCard = id || null;
    // Picking a card answers in the Cards drawer: it is where that card's
    // state is written, so the drawer is the surface that must be right - but
    // it is NOT opened by a pick, because a drawer sliding open over the stage
    // for every click is exactly the "everything at once" the owner objected
    // to. Only the body attribute moves, so the page's stylesheet can follow.
    if (selectedCard) {
      editTab = "cards";
      if (doc.body) doc.body.setAttribute("data-hud-edit-tab", editTab);
      // The canvas scrolls the picked card into view, so a pick from the drawer
      // is answered on the card itself and not off screen.
      const shell = cardShells.get(selectedCard);
      if (shell && shell.scrollIntoView) {
        try { shell.scrollIntoView({ block: "nearest" }); } catch { /* an old engine */ }
      }
    }
    renderPanes();
  }

  function paneWords(text, className) {
    const p = doc.createElement("p");
    p.className = className || "hud-edit-pane-said";
    p.textContent = text;
    return p;
  }

  function paneButton(label, extra = {}) {
    const b = doc.createElement("button");
    b.type = "button";
    b.className = extra.className || "ghost hud-edit-pane-btn";
    b.textContent = label;
    for (const [key, value] of Object.entries(extra.attrs || {})) b.setAttribute(key, value);
    return b;
  }

  /** A small ↑ or ↓ for one row of the Cards drawer. */
  function arrowButton(delta, label, attrs, disabled) {
    const b = paneButton(delta < 0 ? "\u2191" : "\u2193", {
      className: "ghost hud-edit-arrow",
      attrs: { ...attrs, "aria-label": label, title: label },
    });
    if (disabled) {
      b.disabled = true;
      b.setAttribute("aria-disabled", "true");
    }
    return b;
  }

  /** The Shown / Hidden switch both halves of the Cards drawer use. */
  function shownChip(name, shown, attrs) {
    const label = shown ? `Hide ${name}` : `Show ${name}`;
    return paneButton(shown ? "Shown \u2713" : "Hidden", {
      className: "hud-edit-card-chip" + (shown ? " is-shown" : " is-hidden"),
      attrs: { ...attrs, "aria-pressed": String(!shown), "aria-label": label, title: label },
    });
  }

  function subHeading(text) {
    const heading = doc.createElement("h3");
    heading.className = "hud-edit-pane-head";
    heading.textContent = text;
    return heading;
  }

  function cardList() {
    const list = doc.createElement("div");
    list.className = "hud-edit-card-list";
    list.setAttribute("role", "list");
    return list;
  }

  function cardRowEl() {
    const row = doc.createElement("div");
    row.className = "hud-edit-card-row";
    row.setAttribute("role", "listitem");
    return row;
  }

  /* ONE LIST FOR EVERY CARD (2026-11-30): the HUD's panels, column by column,
   * then the feature cards on the main screen. Each row says its name, moves up
   * or down, and is shown or hidden. */
  function renderCardsPane() {
    const pane = paneFor("cards");
    if (!pane) return;
    pane.textContent = "";
    pane.appendChild(paneWords("Show, hide or move cards. Pick a name to outline that card."));
    for (const region of EDIT_REGIONS) {
      const cards = orderInRegion(
        layout.cards.filter((card) => MOVABLE_SET.has(card.id)), region);
      if (!cards.length) continue;
      pane.appendChild(subHeading(COLUMN_WORDS[region]));
      const list = cardList();
      cards.forEach((card, index) => list.appendChild(panelRow(card, index, cards.length)));
      pane.appendChild(list);
    }
    renderHomeRows(pane);
  }

  function panelRow(card, index, count) {
    const row = cardRowEl();
    const pick = paneButton(labelOf(card.id), {
      className: "hud-edit-card-pick" + (card.id === selectedCard ? " is-selected" : ""),
      attrs: {
        "data-hud-edit-card-pick": card.id,
        "aria-pressed": String(card.id === selectedCard),
      },
    });
    row.appendChild(pick);
    row.appendChild(arrowButton(-1, `Move ${labelOf(card.id)} up`,
      { "data-hud-edit-move": card.id, "data-hud-edit-delta": "-1" }, index === 0));
    row.appendChild(arrowButton(1, `Move ${labelOf(card.id)} down`,
      { "data-hud-edit-move": card.id, "data-hud-edit-delta": "1" }, index === count - 1));
    // THE STATE CHIP (Q7, 2026-11-09): which cards are hidden and which can
    // never be, in one plain word beside the name - and for a card that MAY be
    // hidden it is also the switch, sending the same `setVisible` action.
    if (PROTECTED_SET.has(card.id)) {
      const chip = doc.createElement("span");
      chip.className = "hud-edit-card-chip is-locked";
      chip.textContent = "\uD83D\uDD12 Required for Safety";
      chip.title = `${labelOf(card.id)} can never be hidden.`;
      row.appendChild(chip);
    } else {
      row.appendChild(shownChip(labelOf(card.id), card.visible,
        { "data-hud-edit-visible": card.id }));
    }
    return row;
  }

  function renderPresetsPane() {
    const pane = paneFor("presets");
    if (!pane) return;
    pane.textContent = "";
    pane.appendChild(paneWords("Pick a layout. Switching is one Undo away."));
    const builtIns = cardList();
    for (const preset of PRESETS) {
      builtIns.appendChild(layoutRow({
        id: preset.id,
        name: layoutDisplayName(preset.id),
        hint: layoutSubtitle(preset.id),
        chosen: layout.id === preset.id,
        use: { "data-hud-edit-preset": preset.id },
      }));
    }
    pane.appendChild(builtIns);
    pane.appendChild(subHeading("My layouts"));
    const library = userLayouts(layout);
    if (!library.length) {
      pane.appendChild(paneWords("None yet. Changing a built-in layout saves your own copy here."));
    } else {
      const mine = cardList();
      for (const entry of library) mine.appendChild(savedLayoutRow(entry));
      pane.appendChild(mine);
    }
    pane.appendChild(paneButton("Save a copy of this layout", {
      attrs: { "data-hud-edit-duplicate": "" },
    }));
  }

  function layoutRow({ id, name, hint, chosen, use }) {
    const row = cardRowEl();
    row.setAttribute("data-hud-edit-layout-row", id);
    const label = doc.createElement("span");
    // Q9 (2026-11-09): the shared `is-chosen` highlighted rectangle is the ONE
    // way a chosen row is drawn - and the state is spelled once, as "Current".
    label.className = "hud-edit-preset-name" + (chosen ? " is-chosen" : "");
    label.textContent = name;
    if (hint) {
      const small = doc.createElement("small");
      small.className = "hud-edit-preset-hint";
      small.textContent = hint;
      label.appendChild(small);
    }
    row.appendChild(label);
    if (chosen) {
      row.appendChild(paneWords("Current", "hud-edit-pane-tag"));
    } else {
      row.appendChild(paneButton("Use", {
        className: "ghost hud-edit-apply",
        attrs: { ...use, "aria-label": `Use the layout ${name}` },
      }));
    }
    return row;
  }

  function savedLayoutRow(entry) {
    const prompt = layoutPrompt && layoutPrompt.id === entry.id ? layoutPrompt : null;
    if (prompt && prompt.kind === "rename") {
      const row = cardRowEl();
      const input = doc.createElement("input");
      input.type = "text";
      input.maxLength = 60;
      input.className = "hud-edit-rename";
      input.value = prompt.value;
      input.setAttribute("data-hud-edit-rename-input", entry.id);
      input.setAttribute("aria-label", `New name for ${entry.name}`);
      input.addEventListener("input", () => { prompt.value = input.value; });
      input.addEventListener("keydown", (event) => {
        if (event.key === "Enter") { event.preventDefault(); saveRename(); }
      });
      row.appendChild(input);
      row.appendChild(paneButton("Save name", { attrs: { "data-hud-edit-rename-save": entry.id } }));
      row.appendChild(paneButton("Keep old name", { attrs: { "data-hud-edit-prompt-close": "" } }));
      return row;
    }
    if (prompt && prompt.kind === "delete") {
      const row = cardRowEl();
      row.appendChild(paneWords(
        `Delete "${entry.name}"? After you press Done it cannot be brought back.`,
        "hud-edit-confirm"));
      row.appendChild(paneButton("Delete it", {
        className: "ghost hud-edit-danger",
        attrs: { "data-hud-edit-delete-yes": entry.id },
      }));
      row.appendChild(paneButton("Keep it", { attrs: { "data-hud-edit-prompt-close": "" } }));
      return row;
    }
    const row = layoutRow({
      id: entry.id,
      name: entry.name,
      hint: "",
      chosen: layout.id === entry.id,
      use: { "data-hud-edit-use": entry.id },
    });
    row.appendChild(paneButton("Rename", {
      attrs: { "data-hud-edit-rename": entry.id, "aria-label": `Rename ${entry.name}` },
    }));
    row.appendChild(paneButton("Delete", {
      className: "ghost hud-edit-pane-btn hud-edit-danger",
      attrs: { "data-hud-edit-delete": entry.id, "aria-label": `Delete ${entry.name}` },
    }));
    return row;
  }

  /** Open the rename or delete question for one saved layout. */
  function askLayout(kind, id) {
    const entry = userLayouts(layout).find((item) => item.id === id);
    if (!entry) return;
    layoutPrompt = { kind, id, value: entry.name };
    renderPanes();
    const pane = paneFor("presets");
    const target = pane && pane.querySelector(kind === "rename"
      ? "[data-hud-edit-rename-input]" : "[data-hud-edit-prompt-close]");
    if (target) {
      target.focus();
      if (target.select) target.select();
    }
  }

  function saveRename() {
    if (!layoutPrompt || layoutPrompt.kind !== "rename") return;
    const { id, value } = layoutPrompt;
    const entry = userLayouts(layout).find((item) => item.id === id);
    if (entry && value.trim() === entry.name) {
      layoutPrompt = null;
      renderPanes();
      return;
    }
    // A refused name (an empty one) leaves the question open with its words.
    const prompt = layoutPrompt;
    const result = doAction({ type: "renameUserLayout", id, name: value });
    if (result.refused) layoutPrompt = prompt;
  }

  /** What the focused drawer control is, so a redraw can put focus back. */
  function drawerFocusKey(node) {
    if (!node || !node.getAttributeNames) return "";
    return node.getAttributeNames()
      .filter((name) => name.startsWith("data-"))
      .sort()
      .map((name) => `[${name}="${String(node.getAttribute(name)).replace(/["\\]/g, "")}"]`)
      .join("");
  }

  function renderPanes() {
    if (!barEl || !editing || !layout) return;
    if (doc.body) doc.body.setAttribute("data-hud-edit-tab", editTab);
    for (const [name] of EDIT_TABS) {
      // A DRAWER, not a tab strip: the ribbon's own button says whether its
      // drawer is unfolded, and only one drawer is ever open (Q8).
      const button = barEl.querySelector(`[data-hud-edit-drawer="${name}"]`);
      if (button) {
        button.setAttribute("aria-expanded", String(drawerOpen === name));
        button.setAttribute("aria-controls", `hud-edit-pane-${name}`);
      }
      if (name === "presets" && badgeEl) {
        badgeEl.setAttribute("aria-expanded", String(drawerOpen === name));
      }
      const pane = paneFor(name);
      if (pane) pane.hidden = drawerOpen !== name;
    }
    for (const shell of cardShells.values()) {
      const id = shell.getAttribute("data-hud-card");
      shell.setAttribute("data-hud-edit-selected",
        selectedCard && id === selectedCard ? "true" : "false");
    }
    const panes = barEl.querySelector(".hud-edit-panes");
    const active = doc.activeElement;
    const key = panes && active && panes.contains(active) ? drawerFocusKey(active) : "";
    renderCardsPane();
    renderPresetsPane();
    if (key) {
      const again = panes.querySelector(key);
      if (again && !again.disabled && again !== doc.activeElement) {
        try { again.focus({ preventScroll: true }); } catch { /* an old engine */ }
      }
    }
  }

  /** A plain click on a card selects it (its options move into the bar), while
   *  a click on one of its controls still does what that control does OUTSIDE
   *  edit mode. Inside edit mode `onMainScreenClick` below has already taken
   *  the event, so this only runs for the editor's own controls. */
  function onEditCardClick(event) {
    if (!editing || !event || !event.target || !event.target.closest) return;
    // A click on a card's OWN controls is that control's business: it must not
    // re-render the bar or move the toolbar out from under the pointer. CI's
    // rapid-action/debounce check and the field test both drive these buttons;
    // only a click on the card itself picks the card.
    if (event.target.closest(".hud-card-tools, button, select, input, textarea, a, [role='button']")) {
      return;
    }
    const shell = event.target.closest("[data-hud-card]");
    if (!shell) return;
    const id = shell.getAttribute("data-hud-card");
    if (!id || !MOVABLE_SET.has(id)) return;
    if (id !== selectedCard) selectEditCard(id);
  }

  /* THE MAIN SCREEN IS A SELECTOR WHILE EDITING (the owner's report of
   * 2026-11-09): "in the edit HUD, when i click on any part including the left
   * column icons, there should be the edit options that appear. right now when
   * i click on it it just opens the icon's intended menu." A first click on a
   * card must pick it, never run the card: the nav icons must not switch view,
   * a card's buttons must not approve/send/open anything, and a link inside one
   * must not navigate. So the click is caught in the CAPTURE phase at the
   * document, before any of the page's own handlers, and stopped there. One
   * interception covers every card and every control they draw, and it cannot
   * change what any of them does outside edit mode because it only exists then.
   *
   * The editor's own controls keep the click they were given: the edit bar
   * (Done / Undo / Reset / Cancel, its drawers, and the selected card's
   * toolbar while it is moved there), each card's toolbar, the [Edit HUD]
   * button, and the fixed Stop control. */
  const EDITOR_OWN_CLICK = [
    "#hud-edit-bar",
    ".hud-card-tools",
    "#hud-edit-toggle",
    "#hud-stop",
  ].join(", ");

  function onMainScreenClick(event) {
    if (!editing || !event || !event.target || !event.target.closest) return;
    if (event.target.closest(EDITOR_OWN_CLICK)) return;
    // Before the page's own listener can run: this click is a selection.
    event.preventDefault();
    event.stopPropagation();
    const shell = event.target.closest("[data-hud-card]");
    if (shell) {
      const id = shell.getAttribute("data-hud-card");
      if (id && MOVABLE_SET.has(id)) selectEditCard(id);
      return;
    }
    // The left column's own controls (Presets, Live, the face-models button,
    // Calendar, Brain, Galaxy, the Studio dock and Galaxy options) are the
    // Navigation card's rail, not cards of their own - so a click on one
    // selects Navigation, the card that column is, instead of opening the
    // menu the icon stands for.
    if (event.target.closest(".rail.left") && selectedCard !== "nav") {
      selectEditCard("nav");
    }
  }

  /* THE DOCKED RIBBON (Q8 of the owner's 2026-11-09 review).
   *
   * It is a child of `#shell`, not of `#stage`: `#shell` is the window's grid,
   * so `grid-row: 1; grid-column: 1 / -1` makes this a full-width band UNDER
   * the window header and ABOVE the three columns, and the columns simply move
   * down. Nothing is covered: the old bar floated over the middle of the very
   * canvas it edited (Fig 8 of the review).
   *
   * Its hierarchy is the review's, left to right: what you are editing, the
   * two drawers, the quiet whole-edit buttons, and ONE loud way out.
   *   `Editing Layout: <name>` | `[Cards (N hidden)]` `[Layouts v]`
   *   | .......... | Undo | Reset to Default | Cancel | [v Done]
   * Every id the four whole-edit controls ever had is unchanged
   * (`hud-edit-undo`, `hud-edit-reset`, `hud-edit-discard`, `hud-edit-done`):
   * only the words and the order are new, and the handlers are the same ones.
   */
  function ensureBar() {
    const shell = byId("shell");
    if (!shell) return;
    barEl = doc.createElement("div");
    barEl.className = "hud-edit-bar hud-edit-banner";
    barEl.id = "hud-edit-bar";
    barEl.hidden = true;
    barEl.setAttribute("role", "region");
    barEl.setAttribute("aria-label", "Editing this layout");
    // Built node by node: this page has an HTML-sink rule (tests/html-sinks.mjs)
    // and a capture bar has no dynamic text needing markup.
    const heading = doc.createElement("strong");
    heading.className = "hud-edit-title";
    heading.textContent = "Editing Layout: ";
    const layoutName = doc.createElement("span");
    layoutName.className = "hud-edit-layout-name";
    layoutName.id = "hud-edit-layout-name";
    heading.appendChild(layoutName);
    const words = doc.createElement("span");
    words.className = "hud-edit-words";
    words.textContent = "Click a card to move or hide it.";
    const left = doc.createElement("div");
    left.className = "hud-edit-left";
    left.append(heading, words);
    // The Cards drawer's button is also the "what is hidden?" answer (Q7): the
    // count is in its own words, so a hidden card cannot be forgotten.
    const cardsButton = barButton("hud-edit-add-cards", "cards", "Cards");
    const presetsButton = barButton("hud-edit-switch-preset", "presets", "Layouts \u25be");
    left.append(cardsButton, presetsButton);
    const status = doc.createElement("span");
    status.className = "hud-edit-status";
    status.id = "hud-edit-status";
    status.setAttribute("role", "status");
    status.setAttribute("aria-live", "polite");
    const right = doc.createElement("div");
    right.className = "hud-edit-right";
    right.appendChild(status);
    barEl.append(left);
    for (const [what, text, extra] of [
      ["undo", "Undo", "hud-edit-quiet"],
      ["reset", "Reset to Default", "hud-edit-quiet"],
      ["discard", "Cancel", "hud-edit-quiet"],
      ["done", "\u2713 Done", "hud-edit-done"],
    ]) {
      const button = doc.createElement("button");
      button.type = "button";
      button.className = `ghost ${extra}`;
      button.id = `hud-edit-${what}`;
      button.setAttribute("data-hud-edit-global", what);
      button.textContent = text;
      right.appendChild(button);
    }
    barEl.appendChild(right);
    const panes = doc.createElement("div");
    panes.className = "hud-edit-panes";
    for (const [name] of EDIT_TABS) {
      const pane = doc.createElement("div");
      pane.className = "hud-edit-pane";
      pane.id = `hud-edit-pane-${name}`;
      pane.hidden = true;
      pane.setAttribute("role", "region");
      pane.setAttribute("data-hud-edit-pane", name);
      pane.setAttribute("aria-label", name === "cards" ? "Cards" : "Layouts");
      panes.appendChild(pane);
    }
    barEl.appendChild(panes);
    // `grid-row: 1; grid-column: 1 / -1` is the page's stylesheet; the DOM is
    // what makes that possible - the FIRST child of the window grid.
    shell.insertBefore(barEl, shell.firstChild);
    statusEl = doc.getElementById("hud-edit-status");
    barEl.addEventListener("click", (event) => {
      const target = event.target && event.target.closest ? event.target : null;
      if (!target) return;
      const drawer = target.closest("[data-hud-edit-drawer]");
      if (drawer) { toggleDrawer(drawer.getAttribute("data-hud-edit-drawer")); return; }
      const pick = target.closest("[data-hud-edit-card-pick]");
      if (pick) {
        const id = pick.getAttribute("data-hud-edit-card-pick");
        selectEditCard(id === selectedCard ? null : id);
        return;
      }
      // The Cards drawer's own Shown/Hidden switch (Q7): the same `setVisible`
      // action every other visibility control sends.
      const stateChip = target.closest("[data-hud-edit-visible]");
      if (stateChip && !stateChip.disabled) {
        doAction({ type: "setVisible", id: stateChip.getAttribute("data-hud-edit-visible") });
        return;
      }
      const move = target.closest("[data-hud-edit-move]");
      if (move && !move.disabled) {
        doAction({
          type: "reorderCard",
          id: move.getAttribute("data-hud-edit-move"),
          delta: Number(move.getAttribute("data-hud-edit-delta")),
        });
        return;
      }
      if (onLayoutsClick(target)) return;
      const button = target.closest("[data-hud-edit-global]");
      if (!button) return;
      const what = button.getAttribute("data-hud-edit-global");
      if (what === "undo") undo();
      else if (what === "done") { setEditing(false); announce("HUD editing finished."); }
      else if (what === "reset") doAction({ type: "resetToPreset", id: layout.base_preset });
      else if (what === "discard" && entrySnapshot) {
        layout = entrySnapshot.layout;
        const failed = restoreHome(entrySnapshot.home);
        undoStack.length = 0;
        setEditing(false);
        render();
        scheduleSave();
        announce(failed || "Changes cancelled.");
      }
    });
  }

  /** The Layouts drawer's own buttons. True when the click was one of them. */
  function onLayoutsClick(target) {
    const on = (attr) => {
      const node = target.closest(`[${attr}]`);
      return node ? node.getAttribute(attr) : null;
    };
    const preset = on("data-hud-edit-preset");
    if (preset !== null) { doAction({ type: "usePreset", id: preset }); return true; }
    const use = on("data-hud-edit-use");
    if (use !== null) { doAction({ type: "useUserLayout", id: use }); return true; }
    const rename = on("data-hud-edit-rename");
    if (rename !== null) { askLayout("rename", rename); return true; }
    if (on("data-hud-edit-rename-save") !== null) { saveRename(); return true; }
    const remove = on("data-hud-edit-delete");
    if (remove !== null) { askLayout("delete", remove); return true; }
    const yes = on("data-hud-edit-delete-yes");
    if (yes !== null) { doAction({ type: "deleteUserLayout", id: yes }); return true; }
    if (on("data-hud-edit-prompt-close") !== null) {
      layoutPrompt = null;
      renderPanes();
      return true;
    }
    if (on("data-hud-edit-duplicate") !== null) {
      doAction({ type: "duplicateLayout" });
      return true;
    }
    return false;
  }

  /** One ribbon button that opens a drawer. `data-hud-edit-drawer` is what the
   *  bar's own click handler and renderPanes talk to. */
  function barButton(id, drawer, text) {
    const button = doc.createElement("button");
    button.type = "button";
    button.className = "ghost hud-edit-drawer-btn";
    button.id = id;
    button.setAttribute("data-hud-edit-drawer", drawer);
    button.setAttribute("aria-expanded", "false");
    button.setAttribute("aria-controls", `hud-edit-pane-${drawer}`);
    button.textContent = text;
    return button;
  }

  /* The one on-screen name for a layout, the same words the Presets menu uses
   * ("Just Talk", not the internal "Cockpit"). */
  function currentLayoutName() {
    return layoutDisplayName(layout || DEFAULT_PRESET_ID);
  }

  function updateBadge() {
    if (!badgeEl || !layout) return;
    const name = currentLayoutName();
    badgeEl.textContent = `Layout: ${name}`;
    // Layouts are chosen in Edit HUD (2026-11-30), so the badge says that.
    const where = shellPresent
      ? "Change it in Edit HUD." : "Change it in the Atlas desktop app.";
    badgeEl.title = `HUD layout: ${name}. ${where}`;
    badgeEl.setAttribute("aria-label", `HUD layout: ${name}. ${where}`);
  }

  function ensureToggle() {
    const bar = doc.querySelector(".stage-bar");
    if (!bar) return;
    // F1 (2026-10-22): the `Layout: <name>` badge sits next to [Edit HUD]. It
    // names the saved HUD layout, and a click opens Edit HUD at its Layouts
    // drawer (2026-11-30) - the badge itself never chooses or saves a layout.
    badgeEl = doc.createElement("button");
    badgeEl.type = "button";
    badgeEl.className = "ghost hud-layout-badge";
    badgeEl.id = "hud-layout-badge";
    badgeEl.setAttribute("aria-expanded", "false");
    badgeEl.disabled = !shellPresent;
    badgeEl.addEventListener("click", () => openLayouts());
    const button = doc.createElement("button");
    button.type = "button";
    button.className = "ghost hud-edit-toggle";
    button.id = "hud-edit-toggle";
    button.setAttribute("aria-pressed", "false");
    button.title = "Move, fold or hide cards, or switch layouts";
    button.textContent = "Edit HUD";
    button.setAttribute("aria-label", "Edit HUD layout");
    bar.append(badgeEl, button);
    button.hidden = !shellPresent;
    button.addEventListener("click", () => {
      setEditing(!editing);
    });
    updateBadge();
  }

  /** The badge's door: Edit HUD with the Layouts drawer open, or closed again
   *  when it already is. */
  function openLayouts() {
    if (!shellPresent) return;
    if (!editing) {
      setEditing(true);
      drawerOpen = null;
    }
    toggleDrawer("presets");
  }

  // ------------------------------------- the main screen's feature cards
  //
  // THE OWNER'S REQUIREMENT (2026-10-29). "Add them to the main screen through
  // the edit jarvis hud on desktop" - so the strip of feature cards at the top
  // of the stage and the Add/Remove/Reorder panel are BOTH drawn from this one
  // module, and both come out of the same `applyHomeAction`. Nothing else in
  // the page changes: the page already mounts this module on every load, so a
  // new served file would mean five lists in five files (the backend's closed
  // whitelist, both SHIPPED lists, the re-take table and the deploy copy)
  // before a browser could fetch it - and the catalogue is the editor's own
  // data, so it belongs here.
  //
  // WHERE THE CHOICE IS KEPT. This window's own storage, under one key. It is
  // read once at boot and written after every change; "not saved" is said out
  // loud rather than painted as saved. Moving it into the PC's settings store
  // and publishing it for the phone is the parity slice's next step - the
  // document shape is already the one both apps will read (see DESIGN.md).

  function readHomeDoc() {
    try {
      const storage = globalThis.localStorage;
      const raw = storage ? storage.getItem(HOME_STORE_KEY) : null;
      return (raw ? parseHomeCards(raw) : null) || defaultHomeCards();
    } catch {
      return defaultHomeCards();
    }
  }

  function writeHomeDoc(next) {
    try {
      const storage = globalThis.localStorage;
      if (!storage) return { saved: false, error: "this window has no store" };
      storage.setItem(HOME_STORE_KEY, homeCardsJson(next));
      return { saved: true };
    } catch (error) {
      return { saved: false, error: "this window refused to store it" };
    }
  }

  /** The strip's container, created once at the top of the stage. Its rules
   *  live in the page's own <style> ("THE MAIN SCREEN'S FEATURE-CARD STRIP" in
   *  jarvis_hud.html): the packaged CSP refuses a stylesheet built at run time,
   *  so nothing in this module may create one. */
  function ensureHomeStrip() {
    if (homeStrip && homeStrip.isConnected !== false) return homeStrip;
    const stage = byId("stage");
    if (!stage) return null;
    const wrap = doc.createElement("section");
    wrap.className = "hud-home-cards";
    wrap.id = "hud-home-cards";
    wrap.setAttribute("aria-label", "Your main screen");
    // Below the stage tabs and above the banner: the same place the editor's
    // own stage-top region is made, so a page that already asserts what is
    // at the top of the stage keeps its answer.
    stage.insertBefore(wrap, byId("banner") || byId("stage-menu") || stage.firstChild);
    homeStrip = wrap;
    return wrap;
  }

  /** What the page knows about one card's feature: a real answer or nothing. */
  function homeAvailability() {
    const seen = {};
    for (const card of HOME_CARDS) {
      const opens = String(card.opens || "");
      if (!opens.startsWith("stage:")) continue;
      const tab = opens.slice("stage:".length);
      // The feature's own stage tab is the page's own proof that the feature
      // exists in this build: a card whose tab is not on the page is drawn as
      // "not on this PC yet" rather than as a door to nowhere.
      seen[card.key] = doc.querySelector(`[data-hud-tab-choice="${tab}"]`)
        ? "on" : "missing";
    }
    return seen;
  }

  /** True when the panel a stage tab shows is really on screen (not hidden
   *  by the layout, an ancestor, or display:none). */
  function panelShown(name) {
    const ids = HOME_STAGE_PANEL[name];
    if (!ids) return true;   // nothing to check: trust the tab
    return ids.some((id) => onGlass(doc.getElementById(id)));
  }

  function onGlass(panel) {
    if (!panel) return false;
    if (typeof panel.getBoundingClientRect !== "function") return !panel.hidden;
    // On the glass, not merely in the page: Simple keeps the right rail as a
    // closed drawer just past the window's right edge (measured 2026-12-01).
    const box = panel.getBoundingClientRect();
    const view = (doc.defaultView && doc.defaultView.innerWidth) || 0;
    return box.width > 0 && box.height > 0 && box.right > 0 && (!view || box.left < view);
  }

  /** Open the right-rail drawer when the panel lives in it (the same press the
   *  One box menu's drawer rows make). True when it then is on the glass. */
  function revealInDrawer(name) {
    const rail = doc.getElementById("rail-right");
    const toggle = doc.getElementById("rail-toggle");
    if (!rail || !toggle) return false;
    // The first of the tab's panels that lives in the drawer and has a size
    // (a panel the layout hides altogether has none, so the drawer stays shut).
    const panel = (HOME_STAGE_PANEL[name] || []).map((id) => doc.getElementById(id))
      .find((el) => el && rail.contains(el) && (typeof el.getBoundingClientRect !== "function"
        || el.getBoundingClientRect().width > 0));
    if (!panel) return false;
    if (!rail.classList.contains("open")) toggle.click();
    // The drawer slides in, so the panel is not measurably on the glass for a
    // moment yet: the drawer saying it is open is the answer.
    if (!rail.classList.contains("open")) return false;
    const box = typeof panel.getBoundingClientRect === "function"
      ? panel.getBoundingClientRect() : null;
    if (box && !(box.width > 0 && box.height > 0)) return false;
    try { panel.scrollIntoView({ block: "nearest" }); } catch { /* older engine */ }
    return true;
  }

  /** One visible sentence on a main-screen card, replacing the last one. */
  function homeTileNote(key, words) {
    announce(words);
    const tile = doc.querySelector(`[data-home-card-tile="${key}"]`);
    if (!tile) return;
    let note = tile.querySelector(".hud-home-note");
    if (!note) {
      note = doc.createElement("p");
      note.className = "hud-home-note";
      note.setAttribute("role", "status");
      tile.appendChild(note);
    }
    note.textContent = words;
  }

  /** Open the place one card stands for: a stage tab, or the Settings window. */
  function openHomeCard(key) {
    const card = homeCard(key);
    if (!card) return;
    const opens = String(card.opens || "");
    // "Today" promises the day's plan, which is the My day page, not the
    // reminders side panel (field test, 2026-12-28).
    const dayPlan = key === "today" && globalThis.__TAURI__ && globalThis.__TAURI__.core;
    if (dayPlan) {
      dayPlan.invoke("open_fix_place", { place: "myday" });
      return;
    }
    if (opens.startsWith("stage:")) {
      const name = opens.slice(6);
      const tab = doc.querySelector(`[data-hud-tab-choice="${name}"]`);
      if (!tab) {
        announce(`${card.label} is not on this PC yet.`);
        return;
      }
      tab.click();
      // 2026-12-01 (the owner's PC, Simple layout): the tab is always on the
      // page, but a layout may hide the PANEL it shows - Simple hides the
      // Reminders and speed panels - and then Open did nothing at all. So
      // check the panel really is on screen; when it is not, take the owner
      // to the same thing in the Brain where there is one, and otherwise SAY
      // on the card why nothing opened and how to show it.
      if (panelShown(name) || revealInDrawer(name)) return;
      const place = HOME_FALLBACK_PLACE[name];
      const invoke = globalThis.__TAURI__ && globalThis.__TAURI__.core
        ? globalThis.__TAURI__.core.invoke : null;
      if (place && invoke) {
        try {
          invoke("open_fix_place", { place });
          homeTileNote(card.key, `${card.label} is hidden in this layout, so it opened in the Brain.`);
          return;
        } catch { /* fall through to the sentence */ }
      }
      homeTileNote(card.key, `${card.label} is hidden in this layout. Press Edit HUD to show it, `
        + "or choose another layout.");
      return;
    }
    const invoke = globalThis.__TAURI__ && globalThis.__TAURI__.core
      ? globalThis.__TAURI__.core.invoke : null;
    if (!invoke) {
      announce(`${card.label} opens in Settings, which is on the PC.`);
      return;
    }
    // Navigation only: the same command the Settings gear and the first-run
    // card already use, and it changes no setting. The card's own place is
    // left in storage for the window to read (the roads main.js and brain.js
    // already use: BRAIN_PLACE_KEY and SETTINGS_PLACE_KEY).
    const to = HOME_DESTINATIONS[card.key];
    const where = to && to.window === "brain" ? "the Brain" : "Settings";
    try {
      if (to) {
        const storage = globalThis.localStorage;
        if (to.window === "brain") {
          storage.setItem("jarvis.brain.place",
            JSON.stringify({ place: to.view, card: to.card, at: Date.now() }));
        } else {
          storage.setItem("jarvis.settings.place",
            JSON.stringify({ place: to.card, at: Date.now() }));
        }
      }
    } catch { /* no storage: the window opens at its top */ }
    try {
      invoke("open_fix_place", { place: to ? to.window : "settings" });
      announce(`${card.label}: opened ${where}.`);
    } catch {
      announce(`${card.label} opens in ${where}, which is on the PC.`);
    }
  }

  /** The main-screen feature cards' half of the Cards drawer. A card on the
   *  screen moves up or down; every card is Shown or Hidden. */
  function renderHomeRows(pane) {
    pane.appendChild(subHeading("Main screen cards"));
    const clean = normalizeHomeCards(homeDoc);
    const list = cardList();
    list.id = "hud-home-cards-editor";
    clean.cards.forEach((entry, index) => {
      const card = homeCard(entry.key);
      if (card) list.appendChild(homeRow(card, entry, index, clean.cards.length));
    });
    for (const card of missingHomeCards(homeDoc, "desktop")) {
      list.appendChild(homeRow(card, null, 0, 0));
    }
    pane.appendChild(list);
    pane.appendChild(paneButton("Reset to the usual four", {
      attrs: { "data-home-command": "reset" },
    }));
  }

  function homeRow(card, entry, index, count) {
    const row = cardRowEl();
    row.setAttribute("data-home-row", card.key);
    const name = doc.createElement("span");
    name.className = "hud-edit-home-name";
    name.textContent = card.label;
    row.appendChild(name);
    if (entry) {
      row.appendChild(arrowButton(-1, `Move ${card.label} earlier on the main screen`,
        { "data-home-command": "up", "data-home-card": card.key }, index === 0));
      row.appendChild(arrowButton(1, `Move ${card.label} later on the main screen`,
        { "data-home-command": "down", "data-home-card": card.key }, index === count - 1));
    }
    const shown = Boolean(entry) && entry.on !== false;
    row.appendChild(shownChip(`${card.label} on the main screen`, shown, {
      "data-home-command": entry ? "switch" : "add",
      "data-home-card": card.key,
    }));
    return row;
  }

  /** Redraw the strip: the cards the owner chose, then (editing) the panel. */
  function renderHomeStrip() {
    const wrap = ensureHomeStrip();
    if (!wrap) return;
    wrap.textContent = "";
    const head = doc.createElement("h2");
    head.textContent = "Your main screen";
    wrap.appendChild(head);
    const cards = homeCardsFor(homeDoc, "desktop");
    const availability = homeAvailability();
    const grid = doc.createElement("div");
    grid.className = "hud-home-grid";
    for (const entry of cards) {
      const card = entry.card;
      const state = cardState(card.key, availability);
      const tile = doc.createElement("article");
      tile.className = `hud-home-card is-${state}`;
      tile.setAttribute("data-home-card-tile", card.key);
      const title = doc.createElement("h3");
      title.textContent = card.label;
      tile.appendChild(title);
      const line = doc.createElement("p");
      // The off state is a whole sentence, never a blank box and never JSON.
      line.textContent = stateWords(card, state);
      tile.appendChild(line);
      const open = doc.createElement("button");
      open.type = "button";
      open.className = "hud-home-open";
      open.setAttribute("data-home-command", "open");
      open.setAttribute("data-home-card", card.key);
      open.textContent = String(card.opens).startsWith("stage:") ? "Open" : "Open Settings";
      open.title = `Open ${card.label}`;
      tile.appendChild(open);
      grid.appendChild(tile);
    }
    if (!cards.length) {
      const line = doc.createElement("p");
      line.textContent = editing
        ? "The main screen has no feature cards. Press Cards above to show some."
        : "The main screen has no feature cards. Press Edit HUD, then Cards.";
      grid.appendChild(line);
    }
    wrap.appendChild(grid);
  }

  /** One writer for the main-screen document - show, hide, move, reset. */
  function homeAction(action) {
    const result = applyHomeAction(homeDoc, action);
    if (!result.changed) {
      if (result.note) announce(result.note);
      return result;
    }
    if (editing) remember();
    homeDoc = result.doc;
    const answer = writeHomeDoc(homeDoc);
    renderHomeStrip();
    renderPanes();
    updateRibbon();
    announce(answer.saved ? result.note : `Not saved: ${answer.error}.`);
    return result;
  }

  function onHomeClick(event) {
    const button = event.target && event.target.closest
      ? event.target.closest("[data-home-command]") : null;
    if (!button) return;
    event.preventDefault();
    const command = button.getAttribute("data-home-command");
    const key = button.getAttribute("data-home-card");
    if (command === "open") { openHomeCard(key); return; }
    if (!editing) return;
    if (command === "add") homeAction({ type: "addCard", key });
    else if (command === "remove") homeAction({ type: "removeCard", key });
    else if (command === "up") homeAction({ type: "moveCard", key, delta: -1 });
    else if (command === "down") homeAction({ type: "moveCard", key, delta: 1 });
    else if (command === "switch") homeAction({ type: "setCardOn", key });
    else if (command === "reset") homeAction({ type: "resetHome" });
  }

  // ------------------------------------------------------------------- mount
  function wire() {
    // Registered in the CAPTURE phase (last argument `true`): while Edit HUD is
    // on, this is what turns a first click on the main screen into a selection
    // before the page's own handler can run. See `onMainScreenClick`.
    doc.addEventListener("click", onMainScreenClick, true);
    doc.addEventListener("click", onToolbarClick);
    doc.addEventListener("click", onHomeClick);
    doc.addEventListener("click", onEditCardClick);
    doc.addEventListener("change", onRegionChange);
    doc.addEventListener("keydown", onKeyDown);
    ensureBar();
    ensureToggle();
    // The bootstrap pushes the saved layout (H1) and asks for edit mode when
    // Settings opens this window for editing.
    const adopt = (doc) => {
      if (editing || !doc) return;
      layout = normalizeLayout(doc);
      render();
    };
    globalThis.addEventListener("jarvis:hud-layout", (event) => adopt(event.detail));
    // The bootstrap's read is asynchronous and the editor may mount first.
    // Poll briefly for its global/event result, then stop (no timer leaks).
    let tries = 0;
    const waitForLayout = setInterval(() => {
      tries += 1;
      if (globalThis.__jarvisHudLayout) adopt(globalThis.__jarvisHudLayout);
      if (tries >= 20 || globalThis.__jarvisHudLayout) clearInterval(waitForLayout);
    }, 100);
    globalThis.addEventListener("jarvis:hud-edit-request", () => setEditing(true));
  }

  async function boot() {
    // The H1 bootstrap owns the SAVED document; this page must not read the
    // store itself at boot - that read would save a migrated layout as a side
    // effect, and a page load is not an edit. Until the bootstrap pushes its
    // answer, the old three-way value is the honest preview.
    // F1 (2026-10-22): the bootstrap's saved document is the only source;
    // this page no longer reads the retired localStorage layout key. Until it
    // arrives, Cockpit is the honest preview, exactly as the page paints.
    // 2026-10-29: `withRegistryCards` puts back any card the registry has
    // gained since that document was saved, so a new card (the Calendar) is
    // reachable in Edit HUD for an owner who already saved a layout.
    layout = withRegistryCards(globalThis.__jarvisHudLayout || presetLayout("cockpit"));
    // PWA slice 2: a browser has no bootstrap to push a saved document, so
    // the editor reads THIS browser's own layout (hud-layout-store.js's
    // browser branch: localStorage, never the host PC's store). The desktop
    // path above is untouched: with a shell the bootstrap still pushes.
    if (!shellPresent && globalThis.__JARVIS_WEB_MODE) {
      try {
        const answer = await store.loadLayout();
        if (answer && answer.layout) layout = withRegistryCards(answer.layout);
      } catch { /* the page keeps the Cockpit preview */ }
    }
    homeDoc = readHomeDoc();
    wire();
    render();
    updateEditButton();
    return controller;
  }

  const controller = {
    get layout() { return layout; },
    get editing() { return editing; },
    get homeCards() { return normalizeHomeCards(homeDoc); },
    homeAction(action) { return homeAction(action); },
    setLayout(next) { layout = withRegistryCards(next); render(); },
    enter() { setEditing(true); },
    exit() { setEditing(false); },
    apply(action) { return doAction(action); },
    render,
    undo,
    flush: flushSave,
    openLayouts,
  };
  return boot();
}
