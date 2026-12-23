/**
 * The step view (the owner's "yes, build the step-by-step progress view in
 * both apps", 2026-12-23): a long task as plain-words steps, with the current
 * one marked, instead of a log of tools.
 *
 * Built only from what already reaches the apps: a `step` event's tool NAME
 * and whether it worked, a device step's number and fixed word, the waiting
 * card's title, and - when something has one - a plan's list of tools. No
 * argument, result, screen content or typed text ever gets here.
 *
 * The same rules as the phone's net/TaskSteps.kt; both run
 * tests/fixtures/task-steps-cases.json.
 *
 * Pure except `paintTaskSteps`.
 *
 * @module task-steps
 */
import { GITHUB, OTHER, WORDS } from "./step-plain.js";

/** At most this many finished rows; the rest are counted in one line. */
export const DONE_MOST = 4;

export const UNKNOWN_COUNT = "Number of steps not known yet";

export const GLYPHS = Object.freeze({ done: "✓", current: "●", waiting: "●", todo: "○" });

/** [finished, happening now, still to do] for a tool. Never its id. */
export function words(tool) {
  return WORDS[tool] || (String(tool || "").startsWith("github_") ? GITHUB : OTHER);
}

const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

/** "Plan changed: ..." when the list of steps is not what it was, else null. */
export function planChange(before, after) {
  if (!Array.isArray(before) || !Array.isArray(after) || before.join() === after.join()) return null;
  const minus = (a, b) => {
    const left = b.slice();
    return a.filter((x) => {
      const i = left.indexOf(x);
      if (i < 0) return true;
      left.splice(i, 1);
      return false;
    });
  };
  const list = (tools) => tools.map((t) => words(t)[2]).join(", ");
  const added = minus(after, before);
  const removed = minus(before, after);
  const parts = [];
  if (added.length) parts.push(`added: ${list(added)}`);
  if (removed.length) parts.push(`removed: ${list(removed)}`);
  return `Plan changed: ${parts.join("; ") || "the order is different"}`;
}

function foldLog(log) {
  const rows = [];
  const failed = new Map();
  const refused = new Map();
  const running = (tool) => {
    for (let i = rows.length - 1; i >= 0; i -= 1) {
      if (rows[i].tool === tool && rows[i].mark === "current") return i;
    }
    return -1;
  };
  for (const e of log) {
    if (!e || e.device || !e.tool) continue;
    const i = running(e.tool);
    if (e.phase === "tool_started") {
      rows.push({ tool: e.tool, mark: "current" });
    } else if (e.phase === "tool_finished") {
      if (e.ok === false) {
        if (i >= 0) rows.splice(i, 1);
        // A refused tool also reports "finished, not ok": one problem, not two.
        if (i >= 0 || !refused.has(e.tool)) failed.set(e.tool, (failed.get(e.tool) || 0) + 1);
      } else {
        if (i >= 0) rows[i].mark = "done";
        else rows.push({ tool: e.tool, mark: "done" });
        // It worked in the end, so it is no longer a problem.
        failed.delete(e.tool);
        refused.delete(e.tool);
      }
    } else if (e.phase === "tool_refused") {
      if (i >= 0) rows.splice(i, 1);
      refused.set(e.tool, (refused.get(e.tool) || 0) + 1);
    }
  }
  return { rows, failed, refused };
}

function problemLine(failed, refused) {
  const parts = [];
  for (const [tool, n] of failed) {
    parts.push(`couldn't ${words(tool)[2]}${n > 1 ? ` (tried ${n} times)` : ""}`);
  }
  for (const tool of refused.keys()) {
    if (!failed.has(tool)) parts.push(`not allowed to ${words(tool)[2]}`);
  }
  return parts.length ? `Problem: ${parts.join("; ")}` : null;
}

function titleFor(log, device) {
  const tools = log.map((e) => String((e && e.tool) || ""));
  if (tools.some((t) => t.startsWith("github_"))) return "GitHub work";
  if (tools.some((t) => ["web_search", "read_web", "read_web_page", "read_web_pages", "web_archive", "product_check"].includes(t))) return "Research";
  if (device) return device.where === "Phone" ? "Working on your phone" : "Working on your PC";
  return "Working on your request";
}

/**
 * The view, or null when there is nothing with steps to show (a plain chat
 * answer, or a card with no tool run behind it).
 *
 * `input`: { log, busy, paused, card, title, plan: {tools, at} | null, before }
 * `card` is the waiting card's title or null; `at` is the plan's current step,
 * from 0.
 */
export function taskSteps(input) {
  const { log = [], busy = false, paused = false, card = null, title = null, plan = null, before = null } = input || {};
  const devices = log.filter((e) => e && e.device).map((e) => e.device);
  const device = devices.length ? devices[devices.length - 1] : null;
  const live = busy || card !== null;
  const folded = foldLog(log);
  let rows = [];
  let count = live ? UNKNOWN_COUNT : "Finished";
  const doing = (tool) => (paused ? { mark: "current", text: `Paused: ${words(tool)[2]}` }
    : { mark: "current", text: words(tool)[1] });
  const waiting = (what) => ({ mark: "waiting", text: `Waiting for your OK: ${what}`, review: true });

  if (plan && plan.tools && plan.tools.length) {
    const n = plan.tools.length;
    const at = Math.max(0, Math.min(plan.at, n));
    count = at >= n ? "Finished" : `Step ${at + 1} of ${n}`;
    rows = plan.tools.map((tool, i) => {
      if (i < at) return { mark: "done", text: words(tool)[0] };
      if (i === at) return card !== null ? waiting(words(tool)[2]) : doing(tool);
      return { mark: "todo", text: cap(words(tool)[2]) };
    });
  } else if (device) {
    const where = (d) => (d.where ? ` · ${d.where}` : "");
    for (const d of devices.slice(0, -1)) rows.push({ mark: "done", text: `${cap(d.action)}${where(d)}` });
    count = `Step ${device.step} of ${device.of}`;
    if (card !== null) rows.push(waiting(device.action));
    else if (busy) rows.push({ mark: "current", text: `${paused ? "Paused: " : ""}${cap(device.action)}${where(device)}` });
    else rows.push({ mark: "done", text: `${cap(device.action)}${where(device)}` });
    const left = device.of - device.step;
    if (live && left > 0) rows.push({ mark: "todo", text: left === 1 ? "1 more step" : `${left} more steps` });
  } else {
    if (!folded.rows.length && !folded.failed.size && !folded.refused.size) return null;
    // The same thing done several times in a row is one line.
    const done = [];
    for (const r of folded.rows.filter((x) => x.mark === "done")) {
      const last = done[done.length - 1];
      if (last && last.tool === r.tool) last.times += 1;
      else done.push({ tool: r.tool, times: 1 });
    }
    rows = done.map((d) => ({ mark: "done", text: words(d.tool)[0] + (d.times > 1 ? ` (${d.times} times)` : "") }));
    const current = folded.rows.filter((x) => x.mark === "current").pop();
    if (card !== null) rows.push(waiting(current ? words(current.tool)[2] : card));
    else if (busy && current) rows.push(doing(current.tool));
    else if (busy) rows.push({ mark: "current", text: paused ? "Paused" : "Working out the next step" });
  }

  const doneRows = rows.filter((r) => r.mark === "done").length;
  const earlier = Math.max(0, doneRows - DONE_MOST);
  if (earlier) {
    let drop = earlier;
    rows = rows.filter((r) => !(r.mark === "done" && drop-- > 0));
  }
  return {
    title: title || titleFor(log, device),
    count,
    earlier,
    rows: rows.map((r) => ({ mark: r.mark, text: r.text, review: Boolean(r.review) })),
    problem: problemLine(folded.failed, folded.refused),
    changed: plan ? planChange(before, plan.tools) : null,
  };
}

/** One `step` event as a log entry, or null when it names no tool. */
export function logEntry(data) {
  if (!data || typeof data.tool !== "string" || !data.tool) return null;
  if (!["tool_started", "tool_finished", "tool_refused"].includes(data.phase)) return null;
  return { phase: data.phase, tool: data.tool, ok: data.ok !== false };
}

/**
 * Draws `view` into `root` (the #task-steps section). `details` are the old
 * tool-log lines, folded under "Details". `onReview` opens the waiting card.
 */
export function paintTaskSteps(root, view, details = [], onReview = () => {}) {
  if (!root) return;
  root.hidden = !view;
  if (!view) return;
  const doc = root.ownerDocument;
  const q = (s) => root.querySelector(s);
  const el = (tag, className, text) => {
    const node = doc.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  };
  q(".steps-title").textContent = view.title;
  q(".steps-count").textContent = view.count;
  const items = [];
  if (view.earlier) items.push(el("li", "steps-earlier", `${view.earlier} earlier ${view.earlier === 1 ? "step" : "steps"}`));
  for (const row of view.rows) {
    const li = el("li", `steps-row steps-${row.mark}`);
    if (row.mark === "current" || row.mark === "waiting") li.setAttribute("aria-current", "step");
    const mark = el("span", "steps-mark", GLYPHS[row.mark]);
    mark.setAttribute("aria-hidden", "true");
    li.append(mark, el("span", "steps-text", row.text));
    if (row.review) {
      const review = el("button", "text-button steps-review", "Review");
      review.type = "button";
      review.addEventListener("click", onReview);
      li.append(review);
    }
    items.push(li);
  }
  q(".steps-rows").replaceChildren(...items);
  for (const [name, text] of [[".steps-changed", view.changed], [".steps-problem", view.problem]]) {
    q(name).hidden = !text;
    q(name).textContent = text || "";
  }
  q(".steps-details").hidden = !details.length;
  q(".steps-details ul").replaceChildren(...details.map((line) => el("li", "", line)));
}

const BUSY = ["thinking", "working", "speaking", "paused"];
const DEVICE = /^Step (\d+)\s*\/\s*(\d+):\s*(.*?)\.?$/;
const PLACES = [[" in another program's window", "PC"], [" in the browser", "PC browser"], [" on the phone", "Phone"]];

/** "Step 2/5: a click on the phone" from the activity line, or null. */
export function deviceStep(detail) {
  const m = DEVICE.exec(String(detail || "").trim());
  if (!m || +m[2] < 1 || +m[1] < 1) return null;
  let action = m[3].trim();
  let where = null;
  for (const [ending, place] of PLACES) {
    if (action.endsWith(ending)) {
      action = action.slice(0, -ending.length).trim();
      where = place;
      break;
    }
  }
  return { step: Math.min(+m[1], +m[2]), of: +m[2], action: action || "a step", where };
}

/** How long a finished run's steps stay. */
export const DONE_FOR_MS = 60_000;

/** One run's steps: from when the PC gets busy until it goes quiet. */
export function createStepRun(now = () => Date.now()) {
  let log = [];
  let lines = [];
  let busy = false;
  let paused = false;
  let endedAt = null;
  const push = (entry) => {
    log = [...log, entry].slice(-60);
  };
  return {
    /** The PC's state word and activity line, as `link` has them. */
    link(activity, detail) {
      const next = BUSY.includes(activity);
      if (next && !busy) {
        // A card answered mid-task keeps the same run going.
        if (endedAt === null || now() - endedAt > 5_000) {
          log = [];
          lines = [];
        }
        endedAt = null;
      } else if (!next && busy) {
        endedAt = now();
      }
      busy = next;
      paused = activity === "paused";
      const device = busy ? deviceStep(detail) : null;
      const last = [...log].reverse().find((e) => e.device);
      if (device && JSON.stringify(last && last.device) !== JSON.stringify(device)) push({ device });
    },
    /** One `step` event, and its plain line for "Details". */
    step(data, line) {
      const entry = logEntry(data);
      if (!entry) return;
      push(entry);
      lines = [...lines, line].slice(-8);
    },
    view(card) {
      if (!busy && card === null && (endedAt === null || now() - endedAt > DONE_FOR_MS)) return null;
      return taskSteps({ log, busy, paused, card });
    },
    details: () => lines,
  };
}
