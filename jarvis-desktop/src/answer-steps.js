/**
 * Steps under an answer in the Atlas bar (2026-12-19, one of the Claude
 * Duet ideas the owner chose): a short checklist of what Atlas did for this
 * answer - "✓ Used web_search", "✗ shell not allowed" - folded from the same
 * `step` events the bar already shows one at a time in its status line
 * (step-words.js). Off by default; shown only when a tool was used, so a
 * plain answer stays plain.
 *
 * The steps come from the event bus, and a step carries no turn id
 * (jarvis_agent.py `_step_event`: phase, tool, ok, round). So the bar keeps
 * the steps that arrive while ITS OWN answer is streaming. Another window's
 * turn running at the same moment could mix into the list - said in the
 * Settings note and in docs/JARVIS-API.md.
 *
 * Only the tool's NAME is shown, as step-words.js does: never an argument,
 * a result or the model's text.
 *
 * This computer's own choice, localStorage `jarvis.answerSteps`. By chat:
 * "turn on steps under answers" (`answer_steps`, app-settings-route.js).
 * The phone keeps its own (Look.answerSteps, net/AnswerSteps.kt) and folds
 * the same events the same way.
 */

export const STEPS_KEY = "jarvis.answerSteps";

/** At most this many rows; the rest are counted in one last row. */
export const STEPS_MOST = 8;

export const STEPS_WORDS = Object.freeze({
  label: "Steps under answers",
  title: "What Atlas did",
  more: (n) => `and ${n} more`,
  line: "Shows a short checklist of the tools Atlas used under an answer, when it used any.",
});

/** Whether steps are on. Unreadable storage is off. */
export function stepsOn(storage = globalThis.localStorage) {
  try {
    return Boolean(storage) && storage.getItem(STEPS_KEY) === "on";
  } catch {
    return false;
  }
}

/** Saves "on" or "off". Returns whether it saved. */
export function saveSteps(value, storage = globalThis.localStorage) {
  if (value !== "on" && value !== "off") return false;
  try {
    if (!storage) return false;
    storage.setItem(STEPS_KEY, value);
    return true;
  } catch {
    return false;
  }
}

function toolName(data) {
  const tool = typeof data.tool === "string" && data.tool ? data.tool : "a tool";
  return tool === "unknown" ? "a tool Atlas does not have" : tool;
}

/**
 * Folds one `step` event into the list (a new array; the old one is not
 * changed). A row is `{ tool, state }`, state "now" | "done" | "failed" |
 * "refused". Model rounds and "writing the answer" add no row: the list is
 * about tools, so a plain answer has none.
 */
export function addStep(list, data) {
  const rows = Array.isArray(list) ? list.slice() : [];
  if (!data || typeof data !== "object") return rows;
  const tool = toolName(data);
  switch (data.phase) {
    case "tool_started":
      rows.push({ tool, state: "now" });
      return rows;
    case "tool_finished": {
      const state = data.ok === false ? "failed" : "done";
      // The newest row for this tool that is still running.
      for (let i = rows.length - 1; i >= 0; i -= 1) {
        if (rows[i].tool === tool && rows[i].state === "now") {
          rows[i] = { tool, state };
          return rows;
        }
      }
      rows.push({ tool, state });
      return rows;
    }
    case "tool_refused":
      rows.push({ tool, state: "refused" });
      return rows;
    default:
      return rows;
  }
}

/** The answer ended: anything still running is shown as done. */
export function finishSteps(list) {
  return (Array.isArray(list) ? list : []).map((r) => (r.state === "now" ? { tool: r.tool, state: "done" } : r));
}

const MARKS = Object.freeze({ now: "✱", done: "✓", failed: "✗", refused: "✗" });

/** One row in words: "✓ Used web_search", "✗ shell failed". */
export function stepLine(row) {
  const mark = MARKS[row.state] || "✓";
  switch (row.state) {
    case "now":
      return `${mark} Using ${row.tool}`;
    case "failed":
      return `${mark} ${row.tool} failed`;
    case "refused":
      return `${mark} ${row.tool} not allowed`;
    default:
      return `${mark} Used ${row.tool}`;
  }
}

/** The rows to show, capped at STEPS_MOST with a count of the rest. */
export function stepLines(list) {
  const rows = Array.isArray(list) ? list : [];
  if (rows.length <= STEPS_MOST) return rows.map(stepLine);
  const shown = rows.slice(0, STEPS_MOST - 1).map(stepLine);
  shown.push(STEPS_WORDS.more(rows.length - (STEPS_MOST - 1)));
  return shown;
}

/**
 * Paints the list into `box` (a container with a title and a <ul>), or
 * hides it: off, or no tool used.
 */
export function paintSteps(box, list, on, doc = globalThis.document) {
  if (!box) return;
  const lines = on ? stepLines(list) : [];
  box.hidden = lines.length === 0;
  const ul = box.querySelector("ul");
  if (!ul) return;
  ul.replaceChildren();
  for (const text of lines) {
    const li = doc.createElement("li");
    li.textContent = text;
    ul.append(li);
  }
}
