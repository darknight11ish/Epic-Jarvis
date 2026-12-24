/**
 * The task board (2026-12-19, one of the Claude Duet ideas the owner chose):
 * four lanes over Brain → Work's background jobs - Needs you, Working,
 * Stopped, Done - each with its count, and a tap on one shows only that
 * lane's jobs. Approval cards that wait count under Needs you too (they open
 * from the bar or the floating card, as always). Off by default.
 *
 * A view only: the jobs, their states and every button on a job row are
 * unchanged; nothing here approves, cancels or starts anything.
 *
 * This computer's own choice, localStorage `jarvis.taskBoard`. By chat:
 * "turn on the task board" (`task_board`, app-settings-route.js). The phone
 * groups its Jobs screen the same way (net/TaskBoard.kt).
 */

export const BOARD_KEY = "jarvis.taskBoard";

export const LANES = Object.freeze(["needs", "working", "stopped", "done"]);

export const LANE_WORDS = Object.freeze({
  needs: "Needs you",
  working: "Working",
  stopped: "Stopped",
  done: "Done",
  all: "Show all",
});

/** Whether the board is on. Unreadable storage is off. */
export function boardOn(storage = globalThis.localStorage) {
  try {
    return Boolean(storage) && storage.getItem(BOARD_KEY) === "on";
  } catch {
    return false;
  }
}

/** Saves "on" or "off". Returns whether it saved. */
export function saveBoard(value, storage = globalThis.localStorage) {
  if (value !== "on" && value !== "off") return false;
  try {
    if (!storage) return false;
    storage.setItem(BOARD_KEY, value);
    return true;
  } catch {
    return false;
  }
}

/** The lane a job state belongs in (jarvis_jobs.STATES). Unknown reads as working. */
export function laneOf(state) {
  switch (String(state || "queued")) {
    case "waiting_approval":
      return "needs";
    case "failed":
    case "cancelled":
      return "stopped";
    case "done":
      return "done";
    default:
      return "working";
  }
}

/** Counts per lane; `cards` waiting approval cards add to Needs you. */
export function laneCounts(jobs, cards = 0) {
  const counts = { needs: 0, working: 0, stopped: 0, done: 0 };
  for (const j of Array.isArray(jobs) ? jobs : []) counts[laneOf(j && j.state)] += 1;
  counts.needs += Number.isInteger(cards) && cards > 0 ? cards : 0;
  return counts;
}

/** The jobs in one lane, or all of them for no lane. */
export function inLane(jobs, lane) {
  const list = Array.isArray(jobs) ? jobs : [];
  return LANES.includes(lane) ? list.filter((j) => laneOf(j && j.state) === lane) : list;
}

/**
 * The lanes row: one button per lane with its count, pressed when chosen, and
 * Show all while one is chosen. `onPick(lane | null)`.
 */
export function renderBoard(doc, counts, lane, onPick) {
  const row = doc.createElement("div");
  row.className = "board-lanes";
  row.setAttribute("role", "group");
  row.setAttribute("aria-label", "Task board");
  for (const key of LANES) {
    const b = doc.createElement("button");
    b.type = "button";
    b.className = `board-lane board-lane-${key}`;
    b.dataset.lane = key;
    b.setAttribute("aria-pressed", String(lane === key));
    b.textContent = `${LANE_WORDS[key]} ${counts[key] || 0}`;
    b.addEventListener("click", () => onPick(lane === key ? null : key));
    row.append(b);
  }
  if (LANES.includes(lane)) {
    const all = doc.createElement("button");
    all.type = "button";
    all.className = "text-button board-all";
    all.textContent = LANE_WORDS.all;
    all.addEventListener("click", () => onPick(null));
    row.append(all);
  }
  return row;
}
