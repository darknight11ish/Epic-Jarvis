/**
 * The welcome setup's calls to the PC - the only file that names the
 * desktop's bridge command or the verbs it sends (JARVIS-API section 275).
 *
 * ONE Tauri command, `welcome_setup` (src-tauri/src/welcome_setup.rs), with a
 * fixed list of verbs. `confirm: true` is sent only by `confirmed()`, which the
 * page calls from a button the owner pressed; every download, test and web
 * lookup then asks on the PC's OWN approval card. Nothing here approves,
 * retries or decides.
 *
 * @module welcome-bridge
 */
import { LATE_ACTION, READ_BUDGET_MS, withBudget } from "./invoke-budget.js";

/** The one Tauri command. */
export const COMMAND = "welcome_setup";

/** The verbs it takes. Nothing else reaches it. */
export const VERBS = [
  "read", "scan", "answers", "accept", "download", "test", "check", "lookup",
  "diagnose", "fix", "apply_job", "settings", "restart", "dismiss",
];

/** The verbs that carry the owner's confirm. */
export const CONFIRMED = ["accept", "download", "test", "lookup", "fix"];

/** A scan reads the registry; a lookup waits for its card and the search. */
export const BUDGETS = {
  read: READ_BUDGET_MS,
  scan: 75_000,
  lookup: 1_230_000,
};
const DEFAULT_BUDGET_MS = 45_000;

function invoke() {
  const tauri = globalThis.__TAURI__;
  if (!tauri || !tauri.core || !tauri.core.invoke) {
    throw new Error("This window cannot ask the PC.");
  }
  return tauri.core.invoke;
}

export function words(error) {
  if (typeof error === "string" && error.trim()) return error.trim();
  if (error && typeof error.message === "string" && error.message.trim()) {
    return error.message.trim();
  }
  return "";
}

function call(action, body, confirm) {
  if (!VERBS.includes(action)) {
    return Promise.reject(new Error(`The welcome setup cannot ${action}.`));
  }
  const args = { action };
  if (body && typeof body === "object") args.body = body;
  if (confirm === true) args.confirm = true;
  const ms = BUDGETS[action] || DEFAULT_BUDGET_MS;
  return withBudget(invoke()(COMMAND, args), { ms, late: LATE_ACTION });
}

/** `GET /api/welcome`. An old build or backend becomes `available: false`. */
export async function readWelcome() {
  try {
    const view = await call("read");
    if (view && typeof view === "object") return view;
    return { available: false, why: "This desktop build has no welcome setup bridge yet." };
  } catch (error) {
    return {
      available: false,
      why: words(error) || "This desktop build has no welcome setup bridge yet.",
    };
  }
}

/** A verb that changes nothing on its own, or needs no confirm. */
export function send(action, body) {
  if (CONFIRMED.includes(action)) {
    return Promise.reject(new Error("This step needs your confirm first."));
  }
  return call(action, body);
}

/** A verb the owner confirmed by pressing its button. */
export function confirmed(action, body) {
  if (!CONFIRMED.includes(action)) {
    return Promise.reject(new Error(`${action} does not take a confirm.`));
  }
  return call(action, body, true);
}
