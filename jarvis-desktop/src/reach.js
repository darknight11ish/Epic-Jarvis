/**
 * "What Atlas can reach" (the Muse audit, 2026-09-25; JARVIS-API.md
 * section 24; backend jarvis_reach.py, reach.patch) - the words, and how to
 * read what the PC sends.
 *
 * Every way Atlas can reach something outside itself, whether each is on,
 * where it goes (a host name only), whether it asks first, and one plain
 * line. The PC writes every row from its own settings - the AI model never
 * does - and the page shows the PC's words as they are. The words below are
 * only the parts of the screen, and the same as the PC's and the phone's
 * (backend/test_reach.py checks all three).
 *
 * Read only: nothing here changes a setting, so it is not held on a stale
 * link. Used by Settings, "What Atlas can reach" (reach-settings.js;
 * src-tauri/src/reach.rs). The phone shows the same list on Mind
 * (ReachPlate.kt, net/Reach.kt).
 *
 * @module reach
 */

export const TITLE = "What Atlas can reach";
export const DETAIL =
  "Every way Atlas can reach something outside itself, and whether each one is " +
  "on right now. The PC writes this list from its own settings - the AI model does " +
  "not write it, so it cannot be talked into saying something else. Passwords, keys " +
  "and private links are never shown.";
export const MISSING =
  "Your PC's Atlas cannot list what it can reach yet - run apply-patches.ps1 on " +
  "the PC.";
export const TOOLS_TITLE = "Tools the AI model is offered";
export const TOOLS_NONE = "None: the AI model is offered no tools, so it can only write answers.";
export const EVERYTHING_ELSE =
  "These are the ways out Atlas knows of. Programs it starts, and web pages " +
  "you open, make their own connections.";
export const WHERE_LABEL = "Goes to";
export const ASKS_LABEL = "Asks you first";

const STATES = Object.freeze(["on", "off", "not_set_up", "blocked"]);

/** The gate's pair: "available" and "wired" are different questions. */
export const ENFORCEMENT_LABEL = "Approval enforcement";

function text(v) {
  return typeof v === "string" ? v : "";
}

/** One row, from the PC's answer - its words as they are. */
function row(r) {
  const state = STATES.includes(r.state) ? r.state : "off";
  return {
    id: text(r.id),
    name: text(r.name),
    state,
    on: r.on === true && state === "on",
    stateWords: text(r.state_words) || state,
    where: text(r.where),
    asks: text(r.asks),
    line: text(r.line),
  };
}

/**
 * GET /api/reach (through get_reach), read. `available: false` with `why`
 * for a PC without it.
 */
export function readReach(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  if (a.available === false) return { available: false, why: text(a.why) || MISSING };
  const rows = Array.isArray(a.rows)
    ? a.rows.filter((r) => r && typeof r === "object" && r.id && r.name).map(row)
    : [];
  if (!rows.length) return { available: false, why: MISSING };
  const tools = Array.isArray(a.tools)
    ? a.tools.filter((t) => t && t.id).map((t) => ({ id: text(t.id), name: text(t.name) || text(t.id) }))
    : [];
  return {
    available: true,
    title: text(a.title) || TITLE,
    detail: text(a.detail) || DETAIL,
    rows,
    tools,
    toolsTitle: text(a.tools_title) || TOOLS_TITLE,
    toolsNone: text(a.tools_none) || TOOLS_NONE,
    everythingElse: text(a.everything_else) || EVERYTHING_ELSE,
    whereLabel: text(a.where_label) || WHERE_LABEL,
    asksLabel: text(a.asks_label) || ASKS_LABEL,
    enforcement: (() => {
      const e = a.enforcement && typeof a.enforcement === "object" ? a.enforcement : {};
      return {
        available: e.available === true,
        wired: e.wired === true,
        line: text(e.line),
      };
    })(),
    on: rows.filter((r) => r.on).length,
    outbound: readOutbound(a.outbound),
  };
}

/** The order of the lines under each way out. */
const OUTBOUND_KEYS = Object.freeze(["to", "sends", "why", "asks", "offline", "lockdown"]);

/**
 * "What can go out": fixed text from the PC (jarvis_reach.outbound_view) -
 * what each way out sends and why, shown as it is. null for an older PC.
 */
export function readOutbound(o) {
  if (!o || typeof o !== "object" || !Array.isArray(o.groups)) return null;
  const labels = o.labels && typeof o.labels === "object" ? o.labels : {};
  const groups = o.groups
    .filter((g) => g && Array.isArray(g.rows))
    .map((g) => ({
      title: text(g.title),
      rows: g.rows
        .filter((r) => r && text(r.name))
        .map((r) => ({
          name: text(r.name),
          lines: OUTBOUND_KEYS.filter((k) => text(r[k]) && text(r[k]) !== "-")
            .map((k) => `${text(labels[k]) || k}: ${text(r[k])}`),
        })),
    }))
    .filter((g) => g.rows.length);
  if (!groups.length) return null;
  return {
    title: text(o.title),
    detail: text(o.detail),
    notes: (Array.isArray(o.notes) ? o.notes : []).map(text).filter(Boolean),
    groups,
  };
}

/** The one line about enforcement, or "" when the PC did not send one. */
export function enforcementLine(v) {
  return text(v && v.enforcement && v.enforcement.line);
}

/** The lines under a row's name: where it goes and whether it asks (only
 *  when it is on), then its plain line. */
export function rowLines(r, v) {
  const out = [];
  if (r.on && r.where) out.push(`${(v && v.whereLabel) || WHERE_LABEL}: ${r.where}`);
  if (r.on && r.asks && r.asks !== "-") out.push(`${(v && v.asksLabel) || ASKS_LABEL}: ${r.asks}`);
  if (r.line) out.push(r.line);
  return out;
}
