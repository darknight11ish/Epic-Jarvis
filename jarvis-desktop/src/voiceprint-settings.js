/**
 * Settings -> How Jarvis talks -> "Write like me" (JARVIS-API section 133).
 *
 * Mounted into the empty `<section id="voiceprint">` in settings.html by ONE
 * call from manner-settings.js (the module that owns that card), so there is
 * one mount for this file on the page. The four Tauri commands it calls are in
 * src-tauri/src/voiceprint.rs, granted to the Settings window by
 * capabilities/settings.json's `voiceprint` set.
 *
 * The four Rust commands (src-tauri/src/voiceprint.rs): voiceprint_status,
 * voiceprint_add, voiceprint_forget, plus voiceprint_set_enabled. One tap is
 * one change. No card is raised anywhere - the switch and samples are local
 * settings, and the PC answers them on its loopback-only route.
 *
 * Safety rules this module keeps (tests/voiceprint-ui.mjs checks them):
 * - every invoke is bounded to 30 s and reports plain words on a timeout;
 * - every piece of text from the PC goes in with textContent, never innerHTML;
 * - Forget asks "are you sure?" first and sends `confirm: true` only after yes;
 * - a READ is never held, but the switch, "Keep this sample" and "Forget this
 *   sample" are held while the event stream is stale (the injected `isStale`;
 *   rule 4), here and again in Rust;
 * - nothing is auto-applied: a change happens only when the owner presses it.
 *
 * @module voiceprint-settings
 */

import { drawProgress, mountImport } from "./voiceprint-import.js";
import { mountTraining } from "./voiceprint-training.js";

export const TITLE = "Write like me";
export const DETAIL =
  "Teach Atlas how you write - sentence length, contractions, words you never use, " +
  "and examples of your own messages - so drafts sound like you, not a chatbot.";
export const SAMPLE_HINT =
  "Paste a message or email you wrote. Names, dates, amounts, links and numbers are " +
  "removed before it is kept.";
export const SWITCH_LABEL = "Write like me when drafting";
export const SWITCH_DETAIL =
  "Off by default. Adds a short style block to local drafts only; never to Incognito " +
  "or to an external chatbot.";
export const FORGET_LABEL = "Forget this sample";
export const EMPTY = "No samples yet. Paste one above to begin.";
export const FORGET_ALL_LABEL = "Delete all writing samples";
export const FORGET_ALL_ASK =
  "Delete all your writing samples?\n\nAtlas forgets every sample, the kinds you added and " +
  "your test results on this PC. Backups made earlier still hold them. This cannot be undone.";
export const BLOCKED =
  "Atlas Desktop could not reach the PC's style engine. Nothing was changed.";
/** The same words the rest of this card uses while the link catches up
 *  (manner-settings.js / thinking-settings.js). A READ is never held; every
 *  write here is (CLAUDE.md rule 4), in this file and in voiceprint.rs. */
export const STALE = "Waiting for the link to catch up. Nothing can be sent until it does.";
export const MAX_TEXT = 4000;
export const TIMEOUT_MS = 30_000;

/** One short line from the PC; never its raw error or JSON. */
export function problemWords(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|undefined|null/i.test(said) || said.length > 300) return BLOCKED;
  return said;
}

/** `GET /api/voiceprint` in the shape this page renders. Never throws.
 *
 * The PC answers `{"ok", "samples": [...], "count", "voiceprint", "status":
 * {"available", "enabled", "scrubber", ...}}` - measured against
 * `jarvis_voiceprint.handle_get` on 2026-10-20, not assumed. The switch,
 * `available` and `scrubber` live in `status`; the samples and their count are
 * at the top level. Reading the switch at the top level is not a type error,
 * so it would have shipped silently as a toggle that always renders OFF. */
export function parseStatus(body) {
  const b = body && typeof body === "object" ? body : {};
  const s = b.status && typeof b.status === "object" ? b.status : b;
  const rows = Array.isArray(b.samples) ? b.samples : [];
  return {
    available: s.available !== false,
    enabled: s.enabled === true,
    samples: rows
      .filter((r) => r && typeof r === "object" && typeof r.id === "string")
      .map((r) => ({
        id: r.id,
        text: String(r.text || ""),
        kind: String(r.kind || "sample"),
        prompt: String(r.prompt || ""),
      })),
    count: Number.isFinite(b.count) ? b.count : rows.length,
    scrubber: s.scrubber !== false,
    lock: typeof b.lock === "string" ? b.lock : "",
    message: typeof b.message === "string" ? b.message : Object.keys(rows).length ? "" : EMPTY,
  };
}

/** The one-line Forget question, in the owner's words (tests pin it). */
export function forgetAsk(sample) {
  const words = String((sample && sample.text) || "").trim().slice(0, 60);
  return `Forget this sample?${words ? `\n\n"${words}"` : ""}\n\nIt asks first because it cannot be undone.`;
}

/** A 30 s bound around any invoke; the timeout is plain words, not a stack. */
export function boundedInvoke(invoke, command, args, ms = TIMEOUT_MS) {
  if (typeof invoke !== "function") return Promise.reject(new Error(BLOCKED));
  let timer = null;
  const timeout = new Promise((_resolve, reject) => {
    timer = setTimeout(() => reject(new Error(
      "The PC did not answer within 30 seconds, so nothing was saved. Try again."
    )), ms);
  });
  return Promise.race([Promise.resolve().then(() => invoke(command, args)), timeout])
    .finally(() => { if (timer) clearTimeout(timer); });
}

export function sampleProblem(text) {
  const t = String(text || "").trim();
  if (!t) return "Write or paste something first.";
  if (t.length > MAX_TEXT) return `That is too long - at most ${MAX_TEXT} characters.`;
  return "";
}

function node(doc, tag, className, text) {
  const n = doc.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined) n.textContent = text;
  return n;
}

/**
 * Build the section into `root`. `invoke` is the Tauri bridge, `confirm` the
 * browser's question function and `isStale` the event stream's own check -
 * all injected so this is testable and so the wiring file only has to call
 * this once with the real ones. A READ is never held; the switch, "Keep this
 * sample" and "Forget this sample" are held while the link catches up
 * (rule 4), here and again in Rust.
 */
export function mount(root, {
  invoke, confirm, isStale = () => false, document: doc = globalThis.document,
} = {}) {
  if (!root || !doc) return null;
  root.textContent = "";
  const status = node(doc, "p", "vp-status", "Reading your style...");
  const toggle = node(doc, "input");
  toggle.type = "checkbox";
  toggle.id = "vp-enabled";
  const switchLine = node(doc, "label", "toggle");
  switchLine.append(node(doc, "span", "", SWITCH_LABEL), toggle);
  const detail = node(doc, "p", "quiet", SWITCH_DETAIL);
  const area = node(doc, "textarea");
  area.rows = 4;
  area.maxLength = MAX_TEXT;
  area.placeholder = SAMPLE_HINT;
  const add = node(doc, "button", "btn", "Keep this sample");
  const hint = node(doc, "p", "quiet", SAMPLE_HINT);
  const list = node(doc, "div", "vp-list");
  const lockLine = node(doc, "p", "quiet", "");
  const wipe = node(doc, "button", "btn small", FORGET_ALL_LABEL);
  const said = node(doc, "p", "vp-said", "");
  const trainRoot = node(doc, "div", "vp-training");
  const progressRoot = node(doc, "div", "vp-meter");
  const importRoot = node(doc, "div", "vp-import");
  let training = null;
  let importing = null;

  const live = () => {
    try { return !isStale(); } catch { return false; }
  };
  /** Grey the three writes while the link catches up. Typing stays possible:
   *  only sending is held. Called after every draw and by the wiring file's
   *  onLink, so a link that goes stale mid-read greys them without a reload. */
  const syncLive = () => {
    const on = live();
    for (const control of [toggle, add, wipe]) {
      control.disabled = !on;
      control.title = on ? "" : STALE;
    }
    for (const button of list.querySelectorAll("button")) {
      button.disabled = !on;
      button.title = on ? "" : STALE;
    }
    if (!on) said.textContent = STALE;
    else if (said.textContent === STALE) said.textContent = "";
    if (training) training.syncLive();
    if (importing) importing.syncLive();
  };

  let samples = [];
  const refresh = async () => {
    try {
      const body = await boundedInvoke(invoke, "voiceprint_status");
      const view = parseStatus(body);
      samples = view.samples;
      toggle.checked = view.enabled;
      drawProgress(progressRoot, body, doc);
      lockLine.textContent = view.lock;
      list.textContent = "";
      if (!samples.length) list.append(node(doc, "p", "quiet", EMPTY));
      for (const s of samples) {
        const row = node(doc, "div", "vp-row");
        row.append(node(doc, "p", "", s.text));
        const forget = node(doc, "button", "btn small", FORGET_LABEL);
        forget.addEventListener("click", async () => {
          if (!live()) { said.textContent = STALE; return; }
          if (typeof confirm === "function" && !confirm(forgetAsk(s))) return;
          try {
            await boundedInvoke(invoke, "voiceprint_forget", { id: s.id, confirm: true });
            said.textContent = "That sample is gone.";
            await refresh();
          } catch (e) { said.textContent = problemWords(e); }
        });
        row.append(forget);
        list.append(row);
      }
      status.textContent = view.message || `${view.count} sample(s) kept on this PC.`;
    } catch (e) { status.textContent = problemWords(e); }
    syncLive();
  };

  toggle.addEventListener("change", async () => {
    const want = toggle.checked;
    if (!live()) { toggle.checked = !want; said.textContent = STALE; return; }
    try {
      // The Rust command's own argument is `on` (voiceprint.rs), the same name
      // set_humor takes - not the HTTP body's `enabled`.
      await boundedInvoke(invoke, "voiceprint_set_enabled", { on: want });
      said.textContent = want ? "Write like me is on." : "Write like me is off.";
    } catch (e) {
      toggle.checked = !want;
      said.textContent = problemWords(e);
    }
  });
  wipe.addEventListener("click", async () => {
    if (!live()) { said.textContent = STALE; return; }
    if (typeof confirm !== "function" || !confirm(FORGET_ALL_ASK)) return;
    try {
      const out = await boundedInvoke(invoke, "voiceprint_action",
                                      { action: "forget_all", body: { confirm: true } });
      said.textContent = (out && out.message) || "All your writing samples are deleted.";
      await refresh();
      if (importing) await importing.refresh({ quiet: true });
    } catch (e) { said.textContent = problemWords(e); }
  });
  add.addEventListener("click", async () => {
    if (!live()) { said.textContent = STALE; return; }
    const problem = sampleProblem(area.value);
    if (problem) { said.textContent = problem; return; }
    try {
      await boundedInvoke(invoke, "voiceprint_add", { text: area.value });
      area.value = "";
      said.textContent = "Kept on this PC, with names and numbers removed.";
      await refresh();
    } catch (e) { said.textContent = problemWords(e); }
  });

  root.append(node(doc, "h3", "", TITLE), node(doc, "p", "quiet", DETAIL),
              switchLine, detail, progressRoot, trainRoot, area, add, hint, importRoot,
              status, lockLine, said, list, wipe);
  training = mountTraining(trainRoot, {
    call: (command, args) => boundedInvoke(invoke, command, args),
    confirm, isStale, problemWords, document: doc,
    onChanged: () => { refresh(); },
  });
  importing = mountImport(importRoot, {
    invoke, call: (command, args) => boundedInvoke(invoke, command, args),
    isStale, problemWords, document: doc, onChanged: () => { refresh(); },
  });
  refresh();
  return { refresh, samples: () => samples, syncLive, training, importing };
}
