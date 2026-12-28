/**
 * The Tasks page's two new cards (2026-12-27): "Running now" and "History".
 *
 * The owner asked for one place for running tasks, scheduled ones, what
 * happened and what he approved. Scheduled (Coming up), Background jobs and
 * past approvals are the cards that already existed; these two are new.
 *
 * Nothing here reads anything by itself. brain.js passes in what it already
 * reads: `/api/task` (what runs, and the finished list, which the PC keeps
 * across a restart), `/api/jobs` (a finished job's own result) and the
 * schedule (a scheduled job's words and newest answer, which Rust blanks while
 * the private lists are hidden). Stop, Pause and Resume are the Atlas bar's own
 * three controls, nothing new: Stop and Pause are never held, Resume only asks
 * (one approval card), and it is held on a stale link.
 */
import { nowLine, basisWords, recentLine, seeMoreLines } from "./task-progress.js";

export const NOTHING_RUNNING = "Nothing is running.";
export const NOTHING_FINISHED = "Nothing has finished yet.";
export const NO_DETAIL = "No more detail was kept for this one.";

/** `now` items worth a row: the chat answer being written is the chat itself. */
export function runningItems(task) {
  const now = task && Array.isArray(task.now) ? task.now : [];
  return now.filter((i) => i && i.kind !== "answer");
}

/** The paused task, or null. */
export function pausedTask(task) {
  const p = task && task.paused;
  return p && typeof p === "object" ? p : null;
}

export function pausedLine(paused) {
  const left = Number(paused.steps_left) || 0;
  const steps = left === 1 ? "1 step" : `${left} steps`;
  return paused.resume_waiting_for_approval
    ? `Paused with ${steps} left. Waiting for your yes on the approval card.`
    : `Paused with ${steps} left. Continuing asks you first.`;
}

/** Every schedule job by id: waiting ones and the ones that went off lately. */
export function jobsById(view) {
  const out = new Map();
  for (const job of [...((view && view.jobs) || []), ...((view && view.wentOff) || [])]) {
    if (job && job.id) out.set(String(job.id), job);
  }
  return out;
}

/** The row's name. A scheduled run is named from the schedule, or plainly. */
export function historyTitle(entry, schedule) {
  if (entry && entry.kind === "scheduled") {
    const job = schedule.get(String(entry.job || ""));
    const words = job && job.text ? String(job.text) : "";
    return words ? `Scheduled: ${words}` : "A scheduled job";
  }
  return String((entry && entry.title) || "A task");
}

/**
 * The plain report under one row: how it went, step by step, then what it
 * said. A background job's own result, or a scheduled job's newest answer.
 */
export function reportLines(entry, schedule, jobs) {
  const lines = seeMoreLines(entry).filter((line) => line !== NO_DETAIL);
  if (entry.kind === "scheduled") {
    const job = schedule.get(String(entry.job || ""));
    if (job && job.note) lines.push(`Newest answer: ${job.note}`);
  } else if (entry.kind === "job") {
    const row = (Array.isArray(jobs) ? jobs : []).find((j) => `job_${j && j.id}` === entry.id);
    const said = row && (row.result_summary || row.error);
    if (said) lines.push(String(said));
  }
  return lines.length ? lines : [NO_DETAIL];
}

/** Which report rows are open, so a redraw does not shut them. */
const open = new Set();

function node(doc, tag, className, text) {
  const n = doc.createElement(tag);
  if (className) n.className = className;
  if (text !== undefined) n.textContent = text;
  return n;
}

/**
 * Draws "Running now". `button(label, onClick, options)` is brain.js's own;
 * `act(name)` runs "stop_task", "pause_task" or "resume_task".
 */
export function renderRunning(box, task, { button, act }) {
  const doc = box.ownerDocument;
  const items = runningItems(task);
  const paused = pausedTask(task);
  const running = task && Array.isArray(task.running) ? task.running : [];
  // A redraw must not take the keyboard off a button it was on.
  const held = box.contains(doc.activeElement) ? doc.activeElement.textContent : "";
  box.replaceChildren();
  if (!items.length && !paused) {
    box.append(node(doc, "p", "empty", NOTHING_RUNNING));
    return;
  }
  const list = node(doc, "ul", "task-list");
  for (const item of items) {
    const li = node(doc, "li", "task-row", nowLine(item));
    if (Number.isFinite(item.percent)) {
      const bar = node(doc, "progress");
      bar.max = 100;
      bar.value = item.percent;
      li.append(bar);
    }
    const basis = basisWords(item);
    if (basis) li.append(node(doc, "span", "task-basis", basis));
    if (item.note) li.append(node(doc, "span", item.stuck ? "task-basis stuck" : "task-basis", String(item.note)));
    list.append(li);
  }
  if (items.length) box.append(list);
  if (paused) box.append(node(doc, "p", "task-paused", pausedLine(paused)));
  const actions = node(doc, "div", "row-actions task-controls-page");
  if (running.length && !paused) {
    actions.append(button("Pause", () => act("pause_task"),
      { title: "Stops before the next step and keeps what is left." }));
  }
  if (paused && !paused.resume_waiting_for_approval) {
    actions.append(button("Continue", () => act("resume_task"),
      { live: true, title: "Raises one approval card listing the steps left." }));
  }
  if (running.length || paused) {
    actions.append(button("Stop", () => act("stop_task"), { danger: true,
      title: "Stops before the next step. Steps already done stay done." }));
  }
  if (actions.children.length) box.append(actions);
  if (held) [...actions.children].find((b) => b.textContent === held)?.focus();
}

/** Draws "History": one row per finished run, each with its plain report. */
export function renderHistory(box, task, { schedule, jobs, nowSeconds }) {
  const doc = box.ownerDocument;
  const done = task && Array.isArray(task.history) ? task.history : [];
  // Redrawn only when something it shows changed, or once a minute for the
  // "ago" words, so reading a report is not interrupted.
  const sig = JSON.stringify([done, Math.floor((nowSeconds || 0) / 60),
    [...jobsById(schedule).values()].map((j) => [j.id, j.text, j.note]),
    (Array.isArray(jobs) ? jobs : []).map((j) => [j.id, j.result_summary, j.error])]);
  if (box.dataset.sig === sig && box.children.length) return;
  box.dataset.sig = sig;
  const held = box.contains(doc.activeElement) ? doc.activeElement.dataset.taskId : "";
  box.replaceChildren();
  if (!done.length) {
    box.append(node(doc, "p", "empty", NOTHING_FINISHED));
    return;
  }
  const byId = jobsById(schedule);
  const list = node(doc, "ul", "task-list");
  for (const entry of done) {
    if (!entry || !entry.id) continue;
    const li = node(doc, "li", "task-row");
    const more = node(doc, "details");
    more.open = open.has(entry.id);
    more.addEventListener("toggle", () => {
      if (more.open) open.add(entry.id);
      else open.delete(entry.id);
    });
    const summary = node(doc, "summary");
    summary.dataset.taskId = entry.id;
    summary.append(node(doc, "span", "task-title", historyTitle(entry, byId)),
      node(doc, "span", "task-basis", ` ${recentLine(entry, nowSeconds)}`));
    more.append(summary);
    const report = node(doc, "ul", "task-steps");
    for (const line of reportLines(entry, byId, jobs)) report.append(node(doc, "li", "", line));
    more.append(report);
    li.append(more);
    list.append(li);
  }
  box.append(list);
  if (held) [...box.querySelectorAll("summary")].find((s) => s.dataset.taskId === held)?.focus();
}
