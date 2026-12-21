/**
 * Focus presets - the reading and the words the desktop draws.
 *
 * The PC owns this feature. `backend/jarvis_presets.py` and the generated
 * `backend/fixtures/work_presets.json` are the contract: nine presets (an id,
 * title, focus, what, cost, worse, model, lane, context, pending, heavy-mode and
 * the one apply block), the hardware block and the recommendations. This file
 * only reads that answer and turns it into the small view objects the quickbar
 * and Settings draw. It deliberately knows no preset name or id: a preset
 * added, renamed or removed by the PC must appear, disappear or move without a
 * desktop release.
 *
 * The contract may advertise `apply_route` before this desktop app has the
 * bridge, Rust route and capability needed to use it. The ONE action therefore
 * needs BOTH: the contract's route AND the app-side `APPLY_BRIDGE_WIRED` flag.
 * That flag is false until the app-side apply wiring lands, so a backend that
 * is ahead of the app leaves the button disabled with the existing waiting
 * line instead of promising an action this app cannot send.
 *
 * It is a plain ES module with no DOM and no Tauri import so `node
 * tests/focus-presets.mjs` can exercise every rule without a webview. The DOM
 * wiring lives in focus-presets-bar.js (the command bar) and
 * focus-presets-settings.js (Settings -> Focus presets).
 *
 * NOTHING HERE APPLIES A PRESET. There is one action in the whole feature -
 * "Use this preset" - and only a click on that button posts it. A page load,
 * a link reconnect, a changed selection and a fresh reading all draw words and
 * nothing else.
 */

/** This page's own words. Every preset's words come from the PC. */
export const TITLE = "Focus presets";
export const KICKER = "What are you about to work on?";
export const HOW_TO =
  "Pick the preset closest to the work. The PC shows what each one is for, " +
  "which model and graphics card it uses, and what it is honestly worse at " +
  "before you choose anything.";
export const ONE_CARD =
  "Picking a local preset that is not heavy switches the model at once, and " +
  "picking another switches straight back. A heavy preset (it pauses the " +
  "other models first) and the cloud service row (it changes where your " +
  "words go) still raise their one approval card on the PC.";
export const ACTION = "Use this preset";
export const CURRENT_WORDS = "Current";
export const PICK_FIRST = "Pick a preset first.";
export const ALREADY_CHOSEN = "This preset is already chosen.";
export const STALE_WORDS =
  "The PC link is stale. Wait for it to come back, then try again.";
export const UNAVAILABLE_WORDS =
  "This PC does not have the preset selector yet. Update the backend by " +
  "running apply-patches.ps1.";
export const BAD_ANSWER_WORDS =
  "The PC answered, but not in a way this app can read. Update the backend " +
  "by running apply-patches.ps1.";
export const NO_PRESETS_WORDS = "The PC listed no presets.";
export const NO_CHOICE_WORDS = "No preset chosen yet";
export const BEING_PREPARED = "Being prepared";
/** The COST of a heavy preset, in plain words: both cards, and the other models
 *  paused while it runs. It is NOT a refusal any more (2026-11-02): the PC's
 *  pooled both-card lane exists, so such a row is a real choice and this
 *  sentence is what the owner reads before choosing it. The PC sends its own
 *  `heavy_words`; this is only the fallback for an older PC. */
export const HEAVY_WORDS =
  "This preset needs both cards at once as one pooled lane. While it runs, " +
  "the other two models are paused - they come back when you apply " +
  "another preset. Loading it takes about half a minute.";
export const APPLY_WAITING =
  "The apply/lane patch is not on the PC yet. Until it lands, no preset can " +
  "be applied; nothing changes here.";
export const CONTRACT_SHAPE_UPDATE =
  "This PC's Atlas sent the older preset contract shape. Update the backend " +
  "by running apply-patches.ps1, then open this again.";

/**
 * Is the DESKTOP APP wired to apply a preset yet?
 *
 * A contract route is not enough: `/api/work/apply` can be advertised by the
 * backend while this app still has no bridge command, Rust forwarding route or
 * permission grant for it. The one button must stay disabled in that state or
 * it would promise an action the app cannot carry out.
 *
 * This is `true` now that the app-side bridge commands, invoke_handler entries
 * and capability grants exist (`src-tauri/src/focus_presets.rs`). The contract
 * route is still required too: an older backend with no `/api/work/apply` in
 * its answer leaves the button disabled. The test injects the not-wired state
 * through normaliseReading's `applyWired` option to prove that state stays
 * disabled without touching this constant.
 */
export const APPLY_BRIDGE_WIRED = true;
export const ASKED_WORDS =
  "Asked the PC. This one asks first - nothing changes until you answer the card.";
export const REFUSED_WORDS = "That did not work.";

function plain(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") return value.trim();
  if (typeof value === "number" || typeof value === "boolean") return String(value);
  if (Array.isArray(value)) {
    return value.map(plain).filter(Boolean).join(" ");
  }
  if (typeof value === "object") {
    for (const key of ["words", "text", "label", "name", "title", "why", "detail", "value"]) {
      const got = plain(value[key]);
      if (got) return got;
    }
  }
  return "";
}

function field(row, names) {
  for (const name of names) {
    const got = plain(row && row[name]);
    if (got) return got;
  }
  return "";
}

function numberText(value) {
  if (typeof value === "number" && Number.isFinite(value)) {
    return String(Math.round(value)).replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  }
  return plain(value);
}

function isFalse(value) {
  return value === false || value === "false" || value === 0 || value === "0";
}

function laneWords(row) {
  const lane = row && row.lane;
  if (typeof lane === "string") return lane.trim();
  if (!lane || typeof lane !== "object") return "";
  const card = field(lane, ["card", "name", "label"]);
  const words = field(lane, ["words", "detail", "why"]);
  return [card, words].filter(Boolean).join(" · ");
}

function contextWords(value) {
  const got = numberText(value);
  return got ? `${got} tokens` : "";
}

function presetStatus(row) {
  const pending = Boolean(row && (row.pending === true || row.preparing === true)) ||
    isFalse(row && row.ready) ||
    /preparing|pending|install|download|measuring|not ready/i.test(
      field(row, ["status", "state", "readiness"]),
    );
  const statusWords = field(row, ["status_words", "pending_words", "why", "note", "not_ready_words"]);
  // The PC's own cost sentence says what it is waiting for; keep it beside the
  // local state word rather than replacing the PC's explanation.
  const cost = field(row, ["cost", "cost_words", "costs"]);
  const pendingWords = [statusWords || BEING_PREPARED, cost].filter(Boolean).join(". ");
  return { ready: !pending, statusWords: pending ? pendingWords : "" };
}

function applySupport(row, applyWired = false) {
  const apply = row && row.apply && typeof row.apply === "object" ? row.apply : {};
  // The contract may advertise the route (or an explicit ready/available bit)
  // while this desktop still has no bridge command or Rust route for it. The
  // route is kept and reported, but `ready` needs the app-side flag too.
  const route = field(apply, ["apply_route", "route", "apply_path", "path"]) ||
    field(row, ["apply_route", "apply_path"]);
  const contractReady = Boolean(route) ||
    ((apply.enabled === true || apply.available === true || apply.ready === true) &&
      !isFalse(apply.enabled) && !isFalse(apply.available));
  return {
    // BOTH must hold: the PC advertises how to apply, AND this app is wired to
    // send it. Until the bridge/Rust route lands, the route is remembered but
    // the one action stays disabled with the honest waiting line.
    ready: applyWired === true && contractReady,
    contractReady,
    action: field(apply, ["action", "label", "words"]) || ACTION,
    why: field(apply, ["why", "note", "waiting_words", "disabled_words"]) || APPLY_WAITING,
    route,
    laneStart: apply.lane_start === true || apply.lane_start === "true",
    auto: apply.auto === true,
  };
}

function heavyWordsOf(row) {
  return field(row, ["heavy_words", "heavy_mode_words", "refusal_words"]) ||
    field(row, ["worse", "worse_at", "worse_words"]) ||
    field(row, ["cost", "cost_words", "costs"]) || HEAVY_WORDS;
}

function detailsOf(row) {
  const out = [];
  const model = field(row, ["model", "model_name"]);
  const lane = laneWords(row);
  const context = contextWords(row && row.context);
  const cost = field(row, ["cost", "cost_words", "costs"]);
  const worse = field(row, ["worse", "worse_at", "worseAt", "worse_words"]);
  const whyModel = field(row, ["why_model", "whyModel"]);
  if (model) out.push({ label: "Model", value: model });
  if (whyModel) out.push({ label: "Why this model", value: whyModel });
  if (lane) out.push({ label: "Lane", value: lane });
  if (context) out.push({ label: "Context", value: context });
  if (cost) out.push({ label: "Cost", value: cost });
  if (worse) out.push({ label: "Worse at", value: worse });
  // Heavy mode is a COST, not a blocker (2026-11-02): the PC has a pooled
  // both-card lane for it, so the row is offered and this is what choosing it
  // means - the other two models are paused while it runs.
  if (row && row.heavy_mode === true) {
    out.push({ label: "Heavy mode", value: heavyWordsOf(row) });
  }
  return out;
}

function normalisePreset(row, applyWired = false) {
  if (!row || typeof row !== "object") return null;
  const id = field(row, ["id", "preset_id", "slug"]);
  const name = field(row, ["title", "name", "label"]);
  if (!id || !name) return null;
  const status = presetStatus(row);
  const apply = applySupport(row, applyWired);
  return {
    id,
    name,
    focus: field(row, ["focus", "focus_words", "kicker"]),
    description: field(row, ["what", "description", "words", "detail", "summary"]),
    details: detailsOf(row),
    ready: status.ready,
    statusWords: status.statusWords,
    heavyMode: row.heavy_mode === true,
    heavyWords: heavyWordsOf(row),
    // A blocker is a reason the ONE action must not be offered: the PC is still
    // preparing the preset. Heavy mode is NOT one any more (2026-11-02): the
    // PC applies it through its pooled both-card lane, so what the owner reads
    // about its cost is in `details` beside the row, not in the way of it.
    blockerWords: status.ready ? "" : status.statusWords,
    applyReady: apply.ready,
    applyContractReady: apply.contractReady,
    applyRoute: apply.route,
    applyAction: apply.action,
    applyWhy: apply.why,
    selectedOnServer: Boolean(row.selected || row.current || row.chosen),
  };
}

function hardwareCard(row) {
  if (!row || typeof row !== "object") return null;
  const name = field(row, ["name", "model", "title"]);
  const vram = numberText(row.vram_gib ?? row.memory_gib ?? row.vram);
  return {
    name: name || "A graphics card",
    vram: vram ? `${vram} GB` : "",
  };
}

function normaliseHardware(raw, questionnaireRaw) {
  if (!raw || typeof raw !== "object") {
    return {
      available: false, count: 0, cards: [], source: "",
      focusChoices: [], priorityChoices: [], why: CONTRACT_SHAPE_UPDATE,
    };
  }
  // The contract shape is `hardware: {detected, questionnaire}` - the generated
  // fixture's shape, which the backend is aligning the live route to. If an
  // older route sends the detected object directly instead, say so plainly
  // rather than silently drawing an empty hardware block. No second shape is
  // read: a silent second shape would hide exactly this kind of drift.
  // PRIMARY: the fixture shape, hardware: {detected, questionnaire}, which the
  // live route is being aligned to. COMPATIBILITY: an older live route sent
  // the detected object directly and the questionnaire at the top level; read
  // that as a fallback rather than showing an empty block. If neither shape is
  // present, say the contract needs updating - never invent a card.
  const nested = raw.detected && typeof raw.detected === "object";
  const direct = raw.cards || raw.count !== undefined;
  if (!nested && !direct) {
    return {
      available: false, count: 0, cards: [], source: "",
      focusChoices: [], priorityChoices: [], why: CONTRACT_SHAPE_UPDATE,
    };
  }
  const detected = nested ? raw.detected : raw;
  const questionnaire = raw.questionnaire && typeof raw.questionnaire === "object"
    ? raw.questionnaire
    : (questionnaireRaw && typeof questionnaireRaw === "object" ? questionnaireRaw : {});
  const cards = Array.isArray(detected.cards)
    ? detected.cards.map(hardwareCard).filter(Boolean)
    : [];
  const count = Number.isInteger(detected.count) ? detected.count : cards.length;
  const focusChoices = Array.isArray(questionnaire.focus_choices)
    ? questionnaire.focus_choices.map((x) => plain(x)).filter(Boolean)
    : [];
  const priorityChoices = Array.isArray(questionnaire.priority_choices)
    ? questionnaire.priority_choices.map((x) => plain(x)).filter(Boolean)
    : [];
  return {
    available: true,
    count,
    cards,
    source: field(detected, ["source"]),
    focusChoices,
    priorityChoices,
    answers: questionnaire.answers,
    why: "",
  };
}

function emptyReading(why) {
  return {
    available: false,
    why,
    title: TITLE,
    kicker: KICKER,
    howTo: HOW_TO,
    chosenId: "",
    chosen: null,
    lane: { words: "", label: "", ready: false, why: "" },
    presets: [],
    hardware: normaliseHardware(null),
    applyAction: ACTION,
    applyReady: false,
    applyContractReady: false,
    applyRoute: "",
    applyWired: false,
    applyWhy: APPLY_WAITING,
  };
}

/**
 * The PC's answer, read. Never throws; a shape this desktop cannot read is an
 * honest `available: false` with the update line, not a made-up preset list.
 *
 * `raw` is whatever the bridge returned: the fixture/HTTP body unchanged, or a
 * Tauri error string. The fixture's real shape is in
 * `backend/fixtures/work_presets.json`; tests read that file itself so this
 * reading cannot drift from the contract.
 */
export function normaliseReading(raw, { applyWired = APPLY_BRIDGE_WIRED } = {}) {
  if (typeof raw === "string") return emptyReading(raw.trim() || BAD_ANSWER_WORDS);
  if (!raw || typeof raw !== "object") return emptyReading(BAD_ANSWER_WORDS);
  if (raw.ok === false) {
    return emptyReading(field(raw, ["why", "error", "message"]) || UNAVAILABLE_WORDS);
  }
  const body = raw.data && typeof raw.data === "object" ? raw.data : raw;
  if (body.available === false) {
    return emptyReading(field(body, ["why", "detail", "error"]) || UNAVAILABLE_WORDS);
  }
  const rows = body.presets;
  if (!Array.isArray(rows)) return emptyReading(field(body, ["why", "error"]) || BAD_ANSWER_WORDS);
  if (rows.length === 0) return emptyReading(NO_PRESETS_WORDS);

  const seen = new Set();
  const presets = [];
  for (const row of rows) {
    const preset = normalisePreset(row, applyWired);
    if (!preset || seen.has(preset.id)) return emptyReading(BAD_ANSWER_WORDS);
    seen.add(preset.id);
    presets.push(preset);
  }

  const chosenRaw = body.chosen !== undefined ? body.chosen
    : body.current !== undefined ? body.current
      : body.selected !== undefined ? body.selected : "";
  let chosenId = "";
  if (typeof chosenRaw === "string") chosenId = chosenRaw.trim();
  else if (chosenRaw && typeof chosenRaw === "object") {
    chosenId = field(chosenRaw, ["id", "preset_id", "slug"]);
  }
  if (!chosenId) {
    const selected = presets.find((p) => p.selectedOnServer);
    chosenId = selected ? selected.id : "";
  }
  // An unknown chosen id is not fatal: the PC may have removed it between reads.
  // It simply marks no row until the next read, rather than blanking the page.
  const chosen = presets.find((p) => p.id === chosenId) || null;
  if (!chosen) chosenId = "";

  const laneRaw = body.lane !== undefined ? body.lane
    : body.lane_status !== undefined ? body.lane_status
      : body.laneStatus !== undefined ? body.laneStatus
        : body.active_lane !== undefined ? body.active_lane : "";
  const laneObject = laneRaw && typeof laneRaw === "object" ? laneRaw : null;
  const lane = {
    words: plain(laneRaw),
    label: field(laneObject || {}, ["label", "name", "words", "key", "base_url"]),
    ready: laneObject ? !isFalse(laneObject.ready) : true,
    why: field(laneObject || {}, ["why", "detail", "note"]),
  };
  if (!lane.label) lane.label = lane.words;

  const apply = applySupport(rows[0], applyWired);
  const waiting = presets.find((p) => !p.applyReady);
  return {
    available: true,
    why: "",
    title: field(body, ["title", "heading"]) || TITLE,
    kicker: field(body, ["kicker", "question"]) || KICKER,
    howTo: field(body, ["how_to", "howTo", "explain"]) || HOW_TO,
    oneCard: field(body, ["one_card", "one_card_words", "approval_words"]) || ONE_CARD,
    note: field(body, ["note", "note_words", "second_note"]),
    chosenId: chosen ? chosen.id : "",
    chosen,
    lane,
    presets,
    hardware: normaliseHardware(body.hardware, body.questionnaire),
    oldIds: Array.isArray(body.old_ids_replaced)
      ? body.old_ids_replaced.map((x) => plain(x)).filter(Boolean)
      : [],
    applyAction: apply.action,
    applyReady: Boolean(applyWired) && presets.every((p) => p.applyReady),
    applyContractReady: apply.contractReady,
    applyRoute: apply.route,
    applyWired: Boolean(applyWired),
    applyWhy: presets.every((p) => p.applyReady) ? "" : (waiting || {}).applyWhy || APPLY_WAITING,
  };
}

/** The chip in the command bar: only the PC's own name for the chosen preset. */
export function chipView(reading, { stale = false, busy = false } = {}) {
  if (!reading || !reading.available) return { hidden: true };
  const name = reading.chosen ? reading.chosen.name : NO_CHOICE_WORDS;
  return {
    hidden: false,
    label: name,
    title: reading.chosen
      ? `Focus presets: ${name}. Click to choose another.`
      : `Focus presets: ${name}. Click to choose one.`,
    stale: Boolean(stale),
    disabled: Boolean(stale) || Boolean(busy),
    why: stale ? STALE_WORDS : "",
  };
}

/** One preset row, in the command-bar card and on Settings. */
export function presetView(preset, chosenId) {
  return {
    id: preset.id,
    name: preset.name,
    focus: preset.focus,
    description: preset.description,
    details: preset.details,
    current: preset.id === chosenId,
    ready: preset.ready,
    statusWords: preset.statusWords,
    heavyMode: Boolean(preset.heavyMode),
    blockerWords: preset.blockerWords || "",
  };
}

function applyState(reading, selectedId, { stale = false, busy = false } = {}) {
  if (stale) return { ok: false, why: STALE_WORDS };
  if (busy) return { ok: false, why: "Asking the PC..." };
  if (!reading || !reading.available) return { ok: false, why: reading ? reading.why : UNAVAILABLE_WORDS };
  if (!reading.applyReady) return { ok: false, why: reading.applyWhy || APPLY_WAITING };
  const preset = reading.presets.find((p) => p.id === selectedId);
  if (!preset) return { ok: false, why: PICK_FIRST };
  if (preset.id === reading.chosenId) return { ok: false, why: ALREADY_CHOSEN };
  if (!preset.ready) return { ok: false, why: preset.statusWords || BEING_PREPARED };
  // Heavy mode is offered like any other preset (2026-11-02). Its cost is in
  // the details and on the PC's own card; it is not a local refusal.
  if (!preset.applyReady) return { ok: false, why: preset.applyWhy || APPLY_WAITING };
  return { ok: true, why: "", id: preset.id };
}

/**
 * The command-bar card: every preset the PC listed, in the PC's order, with
 * exactly one apply action. `selectedId` starts as the current preset so the
 * action is disabled on arrival (a second click on a card opened from the chip
 * cannot apply without an explicit different choice).
 */
export function pickerView(reading, selectedId, { stale = false, busy = false, line = "" } = {}) {
  if (!reading || !reading.available) {
    return {
      available: false,
      heading: TITLE,
      kicker: KICKER,
      reason: reading ? reading.why : UNAVAILABLE_WORDS,
      items: [],
      action: { label: ACTION, disabled: true, why: reading ? reading.why : UNAVAILABLE_WORDS },
      line: String(line || ""),
    };
  }
  const selection = selectedId || "";
  const applied = applyState(reading, selection, { stale, busy });
  return {
    available: true,
    heading: reading.title,
    kicker: reading.kicker,
    howTo: reading.howTo,
    lane: reading.lane,
    hardware: reading.hardware,
    items: reading.presets.map((p) => ({
      ...presetView(p, reading.chosenId),
      selected: p.id === selection,
      selectable: true,
    })),
    action: {
      label: reading.applyAction,
      disabled: !applied.ok,
      why: applied.why,
    },
    line: String(line || ""),
  };
}

/**
 * The Settings page: the same list and the same one action, with the one-card
 * explanation and the contract's hardware block. Nothing here writes a
 * setting until the owner posts the action; and while the apply/lane patch is
 * absent the one action stays disabled with the PC's own waiting line.
 */
export function settingsView(reading, selectedId, { stale = false, busy = false, line = "" } = {}) {
  if (!reading || !reading.available) {
    return {
      available: false,
      heading: TITLE,
      kicker: KICKER,
      reason: reading ? reading.why : UNAVAILABLE_WORDS,
      oneCard: ONE_CARD,
      note: "",
      items: [],
      hardware: normaliseHardware(null),
      action: { label: ACTION, disabled: true, why: reading ? reading.why : UNAVAILABLE_WORDS },
      line: String(line || ""),
    };
  }
  const selection = selectedId || "";
  const applied = applyState(reading, selection, { stale, busy });
  return {
    available: true,
    heading: reading.title,
    kicker: reading.kicker,
    howTo: reading.howTo,
    oneCard: reading.oneCard || ONE_CARD,
    note: reading.note || "",
    lane: reading.lane,
    hardware: reading.hardware,
    items: reading.presets.map((p) => ({
      ...presetView(p, reading.chosenId),
      selected: p.id === selection,
      selectable: true,
    })),
    action: { label: reading.applyAction, disabled: !applied.ok, why: applied.why },
    line: String(line || ""),
  };
}

/** The words after the one action. Backend words win; fixed words are fallback. */
export function resultLine(raw) {
  if (typeof raw === "string") return raw.trim();
  if (!raw || typeof raw !== "object") return "";
  if (raw.ok === false) {
    return field(raw, ["why", "error", "message", "detail"]) || REFUSED_WORDS;
  }
  const said = field(raw, ["said", "message", "words", "answer", "line", "detail"]);
  if (said) return said;
  // A successful apply used to fall through to the waiting line: "nothing
  // changes until you answer the card" is false once the card WAS answered.
  if (raw.changed === true || (raw.ok === true && raw.pending !== true &&
    raw.card !== true && raw.approval !== true && raw.asked !== true)) {
    const preset = raw.preset && typeof raw.preset === "object"
      ? raw.preset : null;
    const title = preset ? field(preset, ["title", "name", "id"]) : field(raw, ["preset_title", "preset_name", "preset"]);
    if (title) return `${title} is now the chosen preset.`;
    return "The preset is now chosen.";
  }
  if (raw.pending || raw.card || raw.approval || raw.asked) return ASKED_WORDS;
  return ASKED_WORDS;
}

/**
 * The body the one action posts. The backend contract branch names this field;
 * keep it here alone so the fixture can change it in one place. The preset id
 * is the PC's own id, never a desktop-side id.
 */
export function applyArgs(id, fieldName = "preset") {
  return { [fieldName]: String(id || "") };
}

/** Is the one action even reachable on this link? */
export function pressable({ stale = false, busy = false } = {}) {
  return !stale && !busy;
}
