/**
 * The benchmark choices box (2026-12-16; the owner: "Add to the PR now").
 *
 * Brain, Model, Measured results lets the owner pick which benchmark suites to
 * run and at which sizes, and turns the picks into ONE chat sentence, such as
 * "run the speed suite at 48k with a 32k prompt and 5 repeats". The box puts
 * that sentence in the chat box for the owner to read and send: it sends
 * nothing and starts nothing itself. The PC reads the sentence with the same
 * door a typed one goes through (backend/jarvis_quick.py `bench_options`), so
 * every rule stays in one place: sizes are checked against this PC, one run at
 * a time, and no run while Atlas is answering.
 *
 * The choices and the sentences are pinned in contract/bench-choices.json,
 * which the phone (BenchChoices.kt) and the PC's own tests read too.
 */

export const SUITES = Object.freeze([
  { id: "speed", label: "Speed", word: "speed" },
  { id: "coding", label: "Coding", word: "coding" },
  { id: "general", label: "General", word: "general" },
  { id: "tool_calling", label: "Tool-calling", word: "tool-calling" },
  { id: "vision_ocr", label: "Vision / OCR", word: "vision" },
]);

/** 0 means "the lane's usual window". */
export const NUM_CTX = Object.freeze([0, 8192, 16384, 24576, 32768, 49152, 65536]);
export const PREFILL_TOKENS = Object.freeze([512, 2048, 8192, 16384, 32768, 49152]);
export const NUM_PREDICT = Object.freeze([64, 128, 256]);
export const REPEATS = Object.freeze([1, 2, 3, 4, 5, 6, 7, 8, 9]);

export const DEFAULTS = Object.freeze({
  suites: SUITES.map((s) => s.id),
  num_ctx: 0,
  prefill_tokens: 512,
  num_predict: 128,
  repeats: 3,
});

/** "32k" for whole thousands-of-1024, else "512-token". */
export function sizeWords(n) {
  return n >= 2048 && n % 1024 === 0 ? `${n / 1024}k` : `${n}-token`;
}

function listWords(words) {
  if (words.length <= 1) return words.join("");
  return `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}

/** A choice outside the fixed lists falls back to its default. */
function pick(list, value, fallback) {
  return list.includes(value) ? value : fallback;
}

/**
 * The chat sentence for `choices`, or "" when no suite is picked.
 * Prompt length, answer length and repeats only change the Speed suite, so
 * they are said only when Speed is picked.
 */
export function benchSentence(choices = {}) {
  const wanted = Array.isArray(choices.suites) ? choices.suites : DEFAULTS.suites;
  const picked = SUITES.filter((s) => wanted.includes(s.id));
  if (!picked.length) return "";
  let words = picked.length === SUITES.length
    ? "run the benchmark suites"
    : `run the ${listWords(picked.map((s) => s.word))} suite${picked.length === 1 ? "" : "s"}`;
  const ctx = pick(NUM_CTX, choices.num_ctx, DEFAULTS.num_ctx);
  if (ctx) words += ` at ${sizeWords(ctx)}`;
  const dials = [];
  if (picked.some((s) => s.id === "speed")) {
    const pre = pick(PREFILL_TOKENS, choices.prefill_tokens, DEFAULTS.prefill_tokens);
    const pred = pick(NUM_PREDICT, choices.num_predict, DEFAULTS.num_predict);
    const rep = pick(REPEATS, choices.repeats, DEFAULTS.repeats);
    if (pre !== DEFAULTS.prefill_tokens) dials.push(`a ${sizeWords(pre)} prompt`);
    if (pred !== DEFAULTS.num_predict) dials.push(`${pred}-token answers`);
    if (rep !== DEFAULTS.repeats) dials.push(`${rep} repeat${rep === 1 ? "" : "s"}`);
  }
  if (dials.length) words += ` with ${listWords(dials)}`;
  return words;
}

/** The label a size select shows. */
export function sizeLabel(n, what) {
  if (!n) return "Usual for the lane";
  return `${n.toLocaleString("en-US")} tokens${what ? ` ${what}` : ""}`;
}
