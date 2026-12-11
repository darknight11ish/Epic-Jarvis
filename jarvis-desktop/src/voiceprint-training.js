/**
 * Settings -> How Jarvis talks -> "Write like me" -> the guided training.
 *
 * Drawn INSIDE the "Write like me" card by voiceprint-settings.js, which hands
 * this file one bounded `call(command, args)` (30 s, plain-words timeout). The
 * PC owns every fact (jarvis_voiceprint.py, JARVIS-API section 133, "Kinds of
 * writing, guided training and before/after"); this page only draws and sends
 * ONE change per tap.
 *
 * What it offers, in the order the owner asked for it (2026-12-10):
 *   1. pick a KIND of writing (text messages, emails, job applications, cover
 *      letters, ... and kinds he adds), because each kind has its own profile;
 *   2. write a few in his own words, from fixed prompts;
 *   3. optionally paste real ones he wrote;
 *   4. "Which sounds more like you?" - two drafts of one fixed task, plain and
 *      in his voice, in a random order; he picks, then sees which was which;
 *   5. fix a draft, and let Atlas learn from the change;
 *   6. the result: his own picks, early against late, his edits getting smaller,
 *      and Atlas's own score. Plus "Check my own writing".
 *
 * Safety rules this module keeps (tests/voiceprint-training.mjs checks them):
 * - every piece of text from the PC goes in as plain text, never as markup;
 * - the draft text is held in this page only and is never stored by it;
 * - every write is held while the event stream is stale (`isStale`; rule 4);
 * - nothing is auto-applied and no approval card is raised: a change happens
 *   only when the owner presses it, and nothing leaves the PC.
 *
 * The same words are on the phone (WriteLikeMe.kt); a change to one is a change
 * to both.
 *
 * @module voiceprint-training
 */

export const TRAINING_TITLE = "Teach Atlas your writing";
export const TRAINING_DETAIL =
  "About ten minutes. Pick a kind of writing, write a few in your own words, then say which " +
  "of two drafts sounds more like you. Everything stays on this PC.";
export const KIND_LABEL = "Kind of writing";
export const ADD_KIND_LABEL = "Add a kind of writing";
export const ADD_KIND_HINT = "For example: Newsletters, Grant applications, Poetry.";
export const ADD_KIND_BUTTON = "Add this kind";
export const REMOVE_KIND_LABEL = "Remove this kind";
export const NOTICED_TITLE = "What Atlas has noticed";
export const NOTICED_NONE = "Nothing yet. Write a few below and Atlas will start to notice.";
export const NOTICED_THIN =
  "Only a few samples of this kind so far, so Atlas also uses your writing in general.";
export const WRITE_TITLE = "1. Write a few in your own words";
export const WRITE_BUTTON = "Keep this one";
export const SKIP_BUTTON = "Skip";
export const PASTE_TITLE = "2. Add real ones (optional)";
export const PASTE_HINT =
  "Paste something you really wrote, in your own words only - not a message someone sent you. " +
  "Names, dates, amounts, links and numbers are removed before it is kept. What was kept is " +
  "listed below, and you can forget any of it.";
export const TEST_TITLE = "3. Which sounds more like you?";
export const TEST_BUTTON = "Write two versions";
export const TEST_NEEDS =
  "Write a few in your own words first (step 1). Atlas needs something to learn from.";
export const PICK_A = "A sounds more like me";
export const PICK_B = "B sounds more like me";
export const PICK_NEITHER = "Neither";
export const FIX_TITLE = "4. Fix one";
export const FIX_HINT =
  "Change the draft until it is how you would send it, then keep your change. Atlas keeps how " +
  "much you changed as a number and learns from your version.";
export const FIX_BUTTON = "Keep my change";
export const RESULT_TITLE = "5. How it is going";
export const CHECK_TITLE = "Check my own writing";
export const CHECK_BUTTON = "Score this";
export const NEEDS_SAMPLES_LINE = "needs a few samples of this kind first";

/** The one sentence after a pick, in the owner's words. */
export function revealLine(result) {
  const r = result && typeof result === "object" ? result : {};
  const side = r.voice_is === "a" ? "A" : "B";
  if (r.picked_voice === true) return `Good. ${side} was written in your voice.`;
  if (r.picked_voice === false) return `${side} was written in your voice, the other was plain.`;
  return `${side} was written in your voice, the other was plain.`;
}

/** `GET /api/voiceprint/training` in the shape this page renders. Never throws. */
export function parsePlan(body) {
  const b = body && typeof body === "object" ? body : {};
  const arr = (v) => (Array.isArray(v) ? v : []);
  const prompts = arr(b.prompts)
    .filter((p) => p && typeof p.prompt === "string")
    .map((p) => ({ index: Number.isFinite(p.index) ? p.index : 0, prompt: String(p.prompt) }));
  const tasks = arr(b.tasks)
    .filter((t) => t && typeof t.task === "string")
    .map((t) => ({ index: Number.isFinite(t.index) ? t.index : 0, task: String(t.task) }));
  const types = arr(b.types)
    .filter((t) => t && typeof t.slug === "string")
    .map((t) => ({
      slug: t.slug,
      label: String(t.label || t.slug),
      builtin: t.builtin !== false,
      samples: Number.isFinite(t.samples) ? t.samples : 0,
    }));
  return {
    type: String(b.type || ""),
    label: String(b.label || ""),
    samplesOfType: Number.isFinite(b.samples_of_type) ? b.samples_of_type : 0,
    enough: b.enough === true,
    minSamples: Number.isFinite(b.min_samples) ? b.min_samples : 3,
    prompts,
    tasks,
    types,
    summary: b.summary && typeof b.summary === "object" ? b.summary : {},
  };
}

/** What a kind option reads: its name and how many samples it has. */
export function kindOptionText(t) {
  const n = Number(t && t.samples) || 0;
  return n ? `${t.label} (${n})` : `${t.label}`;
}

/** The result lines, from `summary` in the plan. Plain words, nothing invented. */
export function summaryLines(summary) {
  const s = summary && typeof summary === "object" ? summary : {};
  const out = [];
  if (typeof s.line === "string" && s.line) out.push(s.line);
  const e = s.edits && typeof s.edits === "object" ? s.edits : {};
  if (Number.isFinite(e.first_avg_change_pct) && Number.isFinite(e.latest_avg_change_pct)) {
    out.push(
      `You changed about ${Math.round(e.first_avg_change_pct)}% of Atlas's drafts at first, ` +
        `and about ${Math.round(e.latest_avg_change_pct)}% lately.`,
    );
  } else if (Number.isFinite(e.count) && e.count > 0) {
    out.push(`Atlas has learned from ${e.count} change${e.count === 1 ? "" : "s"} you made.`);
  }
  if (Number.isFinite(s.avg_voice_score) && Number.isFinite(s.avg_plain_score)) {
    out.push(
      `Atlas's own score: voice drafts ${s.avg_voice_score.toFixed(2)}, plain drafts ` +
        `${s.avg_plain_score.toFixed(2)} (1 is a perfect match).`,
    );
  }
  if (Number.isFinite(s.avg_voice_similarity) && Number.isFinite(s.avg_plain_similarity)) {
    out.push(
      `Style model: voice drafts ${s.avg_voice_similarity.toFixed(2)}, plain drafts ` +
        `${s.avg_plain_similarity.toFixed(2)} (1 is the same style).`,
    );
  }
  return out;
}

/** The score route's answer as one or two sentences. */
export function scoreLines(result) {
  const r = result && typeof result === "object" ? result : {};
  if (r.score === null || r.score === undefined) {
    return [typeof r.note === "string" && r.note ? r.note : `Atlas ${NEEDS_SAMPLES_LINE}.`];
  }
  const out = [`Atlas scores this ${Number(r.score).toFixed(2)} out of 1 against your writing.`];
  const off = Array.isArray(r.off) ? r.off : [];
  if (r.leaked_placeholder) out.push("It has a [name] or [number] left in it.");
  else if (off.length) out.push(`Furthest from you: ${String(off[0].measure || "").replaceAll("_", " ")}.`);
  else out.push("It reads close to you on every measure.");
  if (Number.isFinite(r.style_similarity)) {
    out.push(`The style model puts it at ${r.style_similarity.toFixed(2)} (1 is the same style).`);
  }
  return out;
}

function node(doc, tag, className, text) {
  const n = doc.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined) n.textContent = text;
  return n;
}

/**
 * Build the guided training into `root`. `call(command, args)` is the card's
 * bounded invoke, `confirm` the browser's question, `isStale` the event stream's
 * check, and `onChanged` is called after anything that changes the card's own
 * list (a sample kept), so the list above refreshes.
 */
export function mountTraining(root, {
  call, confirm, isStale = () => false, onChanged = () => {}, problemWords = (e) => String(e && e.message || e),
  document: doc = globalThis.document,
} = {}) {
  if (!root || !doc || typeof call !== "function") return null;
  root.textContent = "";
  const live = () => { try { return !isStale(); } catch { return false; } };
  const STALE = "Waiting for the link to catch up. Nothing can be sent until it does.";

  let plan = parsePlan({});
  let kind = "";
  let promptAt = 0;
  let taskAt = 0; // which fixed task is next; kept across reloads so rounds differ
  let trial = null; // { id, a, b, task } - this page only, never stored
  let picked = null;

  const said = node(doc, "p", "vp-said", "");
  const select = node(doc, "select");
  select.id = "vpt-kind";
  const kindRow = node(doc, "label", "toggle");
  kindRow.append(node(doc, "span", "", KIND_LABEL), select);
  const removeKind = node(doc, "button", "btn small", REMOVE_KIND_LABEL);
  const newKind = node(doc, "input");
  newKind.type = "text";
  newKind.maxLength = 40;
  newKind.placeholder = ADD_KIND_HINT;
  const addKind = node(doc, "button", "btn small", ADD_KIND_BUTTON);
  const noticed = node(doc, "ul", "vp-list");
  const noticedHead = node(doc, "h4", "", NOTICED_TITLE);
  const noticedNote = node(doc, "p", "quiet", "");

  const promptText = node(doc, "p", "", "");
  const promptArea = node(doc, "textarea");
  promptArea.rows = 3;
  promptArea.maxLength = 4000;
  const keepPrompt = node(doc, "button", "btn", WRITE_BUTTON);
  const skipPrompt = node(doc, "button", "btn small", SKIP_BUTTON);

  const pasteArea = node(doc, "textarea");
  pasteArea.rows = 4;
  pasteArea.maxLength = 4000;
  pasteArea.placeholder = PASTE_HINT;
  const keepPaste = node(doc, "button", "btn", WRITE_BUTTON);

  const taskText = node(doc, "p", "", "");
  const makeTrial = node(doc, "button", "btn", TEST_BUTTON);
  const boxA = node(doc, "pre", "vp-draft", "");
  const boxB = node(doc, "pre", "vp-draft", "");
  const pickA = node(doc, "button", "btn small", PICK_A);
  const pickB = node(doc, "button", "btn small", PICK_B);
  const pickNeither = node(doc, "button", "btn small", PICK_NEITHER);
  const pickRow = node(doc, "div", "vp-row");
  pickRow.append(pickA, pickB, pickNeither);
  const reveal = node(doc, "p", "vp-said", "");

  const fixArea = node(doc, "textarea");
  fixArea.rows = 5;
  fixArea.maxLength = 4000;
  const keepFix = node(doc, "button", "btn", FIX_BUTTON);

  const results = node(doc, "ul", "vp-list");
  const checkArea = node(doc, "textarea");
  checkArea.rows = 3;
  checkArea.maxLength = 4000;
  const checkBtn = node(doc, "button", "btn small", CHECK_BUTTON);
  const checkOut = node(doc, "p", "quiet", "");

  const sync = () => {
    const on = live();
    const writes = [removeKind, addKind, keepPrompt, keepPaste, makeTrial, pickA, pickB,
      pickNeither, keepFix, checkBtn];
    for (const b of writes) { b.disabled = !on; b.title = on ? "" : STALE; }
    const custom = plan.types.find((t) => t.slug === kind);
    removeKind.hidden = !(custom && !custom.builtin);
    const haveTrial = Boolean(trial) && !picked;
    for (const b of [pickA, pickB, pickNeither]) { b.disabled = !on || !haveTrial; }
    pickRow.hidden = !trial;
    boxA.hidden = boxB.hidden = !trial;
    fixArea.parentElement.hidden = !picked;
    if (!on) said.textContent = STALE;
    else if (said.textContent === STALE) said.textContent = "";
  };

  const drawPrompt = () => {
    const p = plan.prompts[promptAt];
    promptText.textContent = p ? p.prompt : "That is all the prompts for now. Add real ones below, or try step 3.";
    promptArea.hidden = keepPrompt.hidden = skipPrompt.hidden = !p;
    promptArea.value = "";
  };
  const drawTask = () => {
    const t = plan.tasks.length ? plan.tasks[taskAt % plan.tasks.length] : null;
    taskText.textContent = t ? t.task : "";
  };

  const load = async (wanted) => {
    try {
      const body = await call("voiceprint_training", { kind: wanted === undefined ? kind : wanted });
      plan = parsePlan(body);
      kind = plan.type;
      select.textContent = "";
      for (const t of plan.types) {
        const o = node(doc, "option", "", kindOptionText(t));
        o.value = t.slug;
        if (t.slug === kind) o.selected = true;
        select.append(o);
      }
      promptAt = 0;
      drawPrompt();
      drawTask();
      results.textContent = "";
      for (const line of summaryLines(plan.summary)) results.append(node(doc, "li", "", line));
      if (!results.children.length) results.append(node(doc, "li", "quiet", "No side-by-side tests yet."));
      noticedNote.textContent = plan.samplesOfType && !plan.enough ? NOTICED_THIN : "";
    } catch (e) { said.textContent = problemWords(e); }
    sync();
  };

  const loadNoticed = async () => {
    try {
      const body = await call("voiceprint_status");
      const prof = (body && Array.isArray(body.profiles) ? body.profiles : [])
        .find((p) => p && p.slug === kind);
      const lines = prof && Array.isArray(prof.lines) ? prof.lines
        : (body && Array.isArray(body.lines) ? body.lines : []);
      noticed.textContent = "";
      for (const l of lines) noticed.append(node(doc, "li", "", String(l)));
      if (!lines.length) noticed.append(node(doc, "li", "quiet", NOTICED_NONE));
    } catch { /* the list above already says if the PC is unreachable */ }
  };

  const refreshAll = async () => { await load(kind); await loadNoticed(); onChanged(); };

  const run = async (fn) => {
    if (!live()) { said.textContent = STALE; return; }
    try { await fn(); } catch (e) { said.textContent = problemWords(e); }
    sync();
  };

  select.addEventListener("change", () => { kind = select.value; taskAt = 0; trial = null; picked = null; reveal.textContent = ""; load(kind).then(loadNoticed); });
  addKind.addEventListener("click", () => run(async () => {
    const label = newKind.value.trim();
    if (!label) { said.textContent = "Give the kind of writing a name first."; return; }
    const out = await call("voiceprint_action", { action: "add_type", body: { label } });
    newKind.value = "";
    said.textContent = `Added "${out.label || label}".`;
    kind = out.slug || kind;
    await refreshAll();
  }));
  removeKind.addEventListener("click", () => run(async () => {
    if (typeof confirm === "function" && !confirm(
      "Remove this kind of writing?\n\nThe samples you wrote under it are kept under Anything else.")) return;
    const out = await call("voiceprint_action", { action: "remove_type", body: { slug: kind, confirm: true } });
    said.textContent = out.message || "Removed.";
    kind = "";
    await refreshAll();
  }));
  const keepText = (area, prompt) => run(async () => {
    const text = area.value.trim();
    if (!text) { said.textContent = "Write or paste something first."; return; }
    await call("voiceprint_add", { text, prompt: prompt || "", register: kind });
    area.value = "";
    said.textContent = "Kept on this PC, with names and numbers removed.";
    await refreshAll();
  });
  keepPrompt.addEventListener("click", async () => {
    const p = plan.prompts[promptAt];
    await keepText(promptArea, p ? p.prompt : "");
    promptAt += 1;
    drawPrompt();
  });
  skipPrompt.addEventListener("click", () => { promptAt += 1; drawPrompt(); });
  keepPaste.addEventListener("click", () => keepText(pasteArea, ""));

  makeTrial.addEventListener("click", () => run(async () => {
    if (!plan.samplesOfType && !plan.types.some((t) => t.samples)) { said.textContent = TEST_NEEDS; return; }
    reveal.textContent = "";
    picked = null;
    const t = plan.tasks.length ? plan.tasks[taskAt % plan.tasks.length] : null;
    if (!t) return;
    said.textContent = "Atlas is writing two versions...";
    const out = await call("voiceprint_action", { action: "draft", body: { type: kind, task: t.index } });
    trial = { id: out.trial, a: String(out.a || ""), b: String(out.b || ""), task: t.task, type: kind };
    boxA.textContent = `A\n${trial.a}`;
    boxB.textContent = `B\n${trial.b}`;
    // The next round uses the next fixed task, so the tests differ.
    taskAt += 1;
    drawTask();
    said.textContent = "";
  }));
  const pick = (which) => run(async () => {
    if (!trial) return;
    const out = await call("voiceprint_action", { action: "pick", body: { trial: trial.id, pick: which } });
    picked = { which, voiceIs: out.voice_is };
    reveal.textContent = revealLine(out);
    // Offer the voice draft to fix, whichever he chose.
    fixArea.value = out.voice_is === "a" ? trial.a : trial.b;
    await load(kind);
  });
  pickA.addEventListener("click", () => pick("a"));
  pickB.addEventListener("click", () => pick("b"));
  pickNeither.addEventListener("click", () => pick("neither"));
  keepFix.addEventListener("click", () => run(async () => {
    const after = fixArea.value.trim();
    const before = picked && trial ? (picked.voiceIs === "a" ? trial.a : trial.b) : "";
    if (!after) { said.textContent = "Write or paste something first."; return; }
    const out = await call("voiceprint_action", { action: "edit", body: { before, after, register: kind } });
    said.textContent = out.learned === false ? "Nothing changed, so there was nothing to learn." :
      "Kept. Atlas learned from your change.";
    trial = null; picked = null;
    await refreshAll();
  }));
  checkBtn.addEventListener("click", () => run(async () => {
    const text = checkArea.value.trim();
    if (!text) { said.textContent = "Write or paste something first."; return; }
    const out = await call("voiceprint_action", { action: "score", body: { text, type: kind } });
    checkOut.textContent = scoreLines(out).join(" ");
  }));

  const section = (title, ...kids) => {
    const d = node(doc, "details", "vp-step");
    d.open = true;
    d.append(node(doc, "summary", "", title), ...kids);
    return d;
  };
  const fixBox = node(doc, "div", "");
  fixBox.append(node(doc, "p", "quiet", FIX_HINT), fixArea, keepFix);

  root.append(
    node(doc, "h4", "", TRAINING_TITLE),
    node(doc, "p", "quiet", TRAINING_DETAIL),
    kindRow, removeKind,
    node(doc, "label", "", ADD_KIND_LABEL), newKind, addKind,
    noticedHead, noticed, noticedNote,
    section(WRITE_TITLE, promptText, promptArea, keepPrompt, skipPrompt),
    section(PASTE_TITLE, node(doc, "p", "quiet", PASTE_HINT), pasteArea, keepPaste),
    section(TEST_TITLE, taskText, makeTrial, boxA, boxB, pickRow, reveal),
    section(FIX_TITLE, fixBox),
    section(RESULT_TITLE, results),
    section(CHECK_TITLE, checkArea, checkBtn, checkOut),
    said,
  );
  load("").then(loadNoticed);
  return { refresh: refreshAll, syncLive: sync, kind: () => kind };
}
