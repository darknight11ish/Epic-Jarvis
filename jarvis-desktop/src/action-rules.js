/**
 * "Allow, ask or block" - one choice per action, on one screen (the owner's
 * "Start all 5" of 2026-12-19, item 5; backend jarvis_asks_first.py
 * `rule_for`, `request_choice`; JARVIS-API.md section 32).
 *
 * Pure: no DOM and no bridge, so tests/action-rules.mjs runs it on plain Node
 * against the PC's real answers (tests/fixtures/asks-first-cases.json).
 *
 * It draws the SAME answer as "What asks first" (GET /api/asks_first): every
 * row there carries `rule` - {now, off, card} - and the page carries the
 * screen's words under `rules`. The PC decides everything; this file only
 * turns it into three choices per row:
 *
 *   - Run freely: open only where the PC says so (the short safe list), and it
 *     shows ONE approval card, so it is held on a stale link.
 *   - Ask first: at once - unless the row is blocked now, when unblocking is
 *     ONE card, held on a stale link the same way.
 *   - Never: at once and never held, because it only makes Atlas do less.
 *
 * A locked choice is drawn disabled with the PC's own reason under it.
 *
 * @module action-rules
 */

export const TITLE = "Allow, ask or block";
export const DETAIL =
  "For each kind of action, choose whether Atlas runs it freely, asks you first, or never does it. " +
  "Asking first and blocking happen at once. Running freely, or unblocking something, shows one " +
  "approval card first. A lock means that choice is not open here, and the line under it says why.";
export const CHOICES = ["allow", "ask", "block"];
export const LABELS = { allow: "Run freely", ask: "Ask first", block: "Never" };
export const MISSING =
  "Your PC's Atlas cannot show this screen yet - update Atlas on the PC, then open it again.";
export const STALE = "Waiting for the connection to come back before anything that shows a card.";
export const WAITING = "An approval card from this page is waiting - answer it first.";
export const CARD_WORDS = {
  allow: "Needs one approval card first.",
  ask: "Unblocking needs one approval card first.",
};
export const LOCKED = "Not open here.";

const text = (v) => (typeof v === "string" ? v : "");

/** The screen's words: the PC's own when it sends them, these otherwise. */
function readWords(w) {
  const a = w && typeof w === "object" ? w : {};
  const labels = { ...LABELS };
  for (const c of CHOICES) if (a.labels && text(a.labels[c])) labels[c] = a.labels[c];
  const why = a.why && typeof a.why === "object" ? a.why : {};
  const card = { ...CARD_WORDS };
  for (const c of ["allow", "ask"]) if (a.card && text(a.card[c])) card[c] = a.card[c];
  return { title: text(a.title) || TITLE, detail: text(a.detail) || DETAIL, labels, why, card };
}

function readRule(r) {
  if (!r || typeof r !== "object") return null;
  if (r.now === null || r.now === undefined) return { now: null, fixed: text(r.fixed) || "fixed" };
  if (!CHOICES.includes(r.now)) return null;
  const off = {};
  if (r.off && typeof r.off === "object") {
    for (const c of CHOICES) if (text(r.off[c])) off[c] = r.off[c];
  }
  const card = Array.isArray(r.card) ? r.card.filter((c) => c === "allow" || c === "ask") : [];
  return { now: r.now, off, card };
}

/**
 * The screen from GET /api/asks_first's answer:
 * {available, why, words, waiting, last, groups: [{title, rows: [{id, action, title, rule}]}]}.
 * An older PC sends rows with no `rule`: then the screen is not available,
 * rather than guessing what an older PC would do.
 */
export function readRules(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  if (a.available === false || !Array.isArray(a.groups)) {
    return { available: false, why: text(a.why) || MISSING, groups: [] };
  }
  const groups = a.groups
    .filter((g) => g && typeof g === "object" && Array.isArray(g.rows))
    .map((g) => ({
      title: text(g.title),
      rows: g.rows
        .filter((r) => r && typeof r === "object")
        .map((r) => ({ id: text(r.id), action: text(r.action), title: text(r.title),
          says: text(r.says), rule: readRule(r.rule) }))
        .filter((r) => r.rule),
    }))
    .filter((g) => g.rows.length);
  if (!a.rules || !groups.length) return { available: false, why: MISSING, groups: [] };
  const w = a.waiting && typeof a.waiting === "object" ? a.waiting : null;
  const last = a.last && typeof a.last === "object" ? a.last : null;
  return {
    available: true,
    why: "",
    words: readWords(a.rules),
    waiting: w ? { action: text(w.action), title: text(w.title) } : null,
    last: last ? { action: text(last.action), message: text(last.message) } : null,
    groups,
  };
}

/**
 * One row's three choices, in order:
 * [{choice, label, checked, disabled, line, card}].
 * `card` says the press shows an approval card - set_asks_first then sends
 * `ask: false`, which is what holds it on a stale link in Rust too.
 */
export function choicesView(row, screen, live) {
  const words = (screen && screen.words) || readWords(null);
  const rule = row && row.rule;
  const waiting = Boolean(screen && screen.waiting);
  return CHOICES.map((choice) => {
    const label = words.labels[choice];
    if (!rule || rule.now === null) {
      const why = words.why[(rule && rule.fixed) || "fixed"] || LOCKED;
      return { choice, label, checked: false, disabled: true, line: choice === "allow" ? why : "",
        card: false };
    }
    const checked = rule.now === choice;
    const locked = rule.off[choice];
    if (locked) {
      return { choice, label, checked, disabled: true, line: words.why[locked] || LOCKED,
        card: false };
    }
    const card = !checked && rule.card.includes(choice);
    let line = card ? words.card[choice] : "";
    let disabled = false;
    if (card && !live) {
      disabled = true;
      line = STALE;
    } else if (card && waiting) {
      disabled = true;
      line = WAITING;
    }
    return { choice, label, checked, disabled, line, card };
  });
}

/** What set_asks_first is sent for one press. */
export function pressBody(row, choice, card) {
  return { action: row.action, ask: !card, choice };
}
