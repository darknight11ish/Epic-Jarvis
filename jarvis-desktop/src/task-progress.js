/**
 * The Jarvis bar's Tasks panel and its side questions (2026-12-15).
 *
 * The owner asked for "a better way to be able to see task progress,
 * completion eta, recent tasks and their eta and details if I click see more
 * on the recent tasks ... including asking atlas in chat without disrupting
 * the tasks being completed".
 *
 * WHAT IT SHOWS. The PC's own `now` list (what runs, its step and an estimate
 * of the time left) and its Recent list (what finished, how it ended, how long
 * it took), both from `GET /api/task`, read by `progress_box.rs` on its usual
 * beat and sent here as the `task-progress` event. This page asks the PC for
 * nothing itself. Every title and step line is a fixed phrase the PC chose
 * (backend `jarvis_task_control`), never chat, note or page text.
 *
 * "SEE MORE". Each Recent row is a <details>: opening it shows when it started
 * and ended, how far it got, and each step with how long that step took. The
 * entry already carries all of it, so opening one sends nothing.
 *
 * SIDE QUESTIONS. While an answer is running a task with several steps, a new
 * question in the bar used to have nowhere to go: the bar's one stream was
 * busy, and starting another on the same slot would have cancelled it - and
 * the PC stops a plan whose app went away mid-answer. A question typed then
 * now goes on its own stream (`side_chat` in hud_proxy.rs), with no earlier
 * turns, and its answer shows under the panel marked "Side question". It is
 * not added to the bar's conversation, so it is never re-sent with the task's
 * chat. Questions like "how far along are you?", "what's in your work queue?"
 * or "pause the task" are answered by the PC without the model, so they are
 * quick even while a task runs.
 *
 * SAVED IN HISTORY (the owner's pick, 2026-12-16: "Save in History"). Each
 * side question carries its own fresh `conversation_id`, so the PC's History
 * keeps it - question and answer - as its own short chat, beside the task's
 * chat rather than mixed into it or into the day's untagged bucket.
 */
import { newConversationId } from "./chat-history.js";
import { announce } from "./jarvis-link.js";

const TAURI = globalThis.__TAURI__;
const doc = globalThis.document;

/** The latest reading, kept so the bar can ask `planRunning()` at any time. */
let latest = { now: [], history: [] };
/** One side question at a time: the second waits for the first to answer. */
let sideBusy = false;
/** The running titles last read out, so a new beat does not repeat them. */
let announced = "";

/**
 * The side question's request: the question alone, answered in one piece,
 * and its own new conversation id so History keeps it as its own chat.
 */
export function sideBody(question, cid = newConversationId()) {
  return {
    messages: [{ role: "user", content: question }],
    stream: false,
    auto: true,
    conversation_id: cid,
  };
}

export function span(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0));
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min`;
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  return m ? `${h} h ${m} min` : `${h} h`;
}

/** True while a plan task (kind "task") is in the PC's `now` list. */
export function taskRunning(now) {
  return Array.isArray(now) && now.some((item) => item && item.kind === "task");
}

export function planRunning() {
  return taskRunning(latest.now);
}

/**
 * Whether a typed question goes on the side. Only while the bar's own answer
 * is still running, a plan task is running, and no other side question is
 * out - otherwise the bar behaves exactly as before.
 */
export function shouldAskOnTheSide(inFlight, running, busy) {
  return Boolean(inFlight) && Boolean(running) && !busy;
}

/** "Computer control · step 2 of 4 · about 30 s left (estimate)". */
export function nowLine(item) {
  const parts = [String(item.title || "Working")];
  if (item.step) parts.push(item.of ? `step ${item.step} of ${item.of}` : `step ${item.step}`);
  if (Number.isFinite(item.seconds_left) && item.seconds_left >= 1) {
    parts.push(`about ${span(item.seconds_left)} left${item.estimated ? " (estimate)" : ""}`);
  } else if (Number.isFinite(item.seconds)) {
    parts.push(`${span(item.seconds)} so far`);
  }
  return parts.join(" · ");
}

/** Where an estimate came from, in plain words, or "". */
export function basisWords(item) {
  if (item.basis === "steps") return "Worked out from how long its steps have taken.";
  if (item.basis === "last_time") return "Worked out from how long this took last time.";
  return "";
}

export const OUTCOME_WORDS = {
  done: "Finished",
  failed: "Did not finish",
  stopped: "Stopped",
  paused: "Paused",
  ended: "Ended",
};

/** "Finished · took 2 min · 5 min ago". `nowSeconds` is unix seconds. */
export function recentLine(entry, nowSeconds) {
  const parts = [OUTCOME_WORDS[entry.outcome] || "Ended"];
  if (Number.isFinite(entry.seconds)) parts.push(`took ${span(entry.seconds)}`);
  if (Number.isFinite(entry.finished) && Number.isFinite(nowSeconds)) {
    parts.push(`${span(Math.max(0, nowSeconds - entry.finished))} ago`);
  }
  return parts.join(" · ");
}

function clock(unixSeconds) {
  if (!Number.isFinite(unixSeconds)) return "";
  return new Date(unixSeconds * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

/** The lines "See more" opens, as plain strings. */
export function seeMoreLines(entry) {
  const out = [];
  const started = clock(entry.started);
  const finished = clock(entry.finished);
  if (started && finished) out.push(`Started ${started}, ended ${finished}.`);
  if (entry.of) {
    const word = (OUTCOME_WORDS[entry.outcome] || "Ended").toLowerCase();
    out.push(`${word[0].toUpperCase()}${word.slice(1)} at step ${entry.step || 0} of ${entry.of}.`);
  }
  for (const step of Array.isArray(entry.lines) ? entry.lines : []) {
    const words = step.words || `Step ${step.step}`;
    out.push(Number.isFinite(step.seconds) ? `${words} (${span(step.seconds)})` : words);
  }
  if (!out.length) out.push("No more detail was kept for this one.");
  return out;
}

function el(tag, className, text) {
  const node = doc.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function render(panel) {
  const { now, history } = latest;
  const working = (Array.isArray(now) ? now : []).filter((i) => i && i.kind !== "answer");
  const done = Array.isArray(history) ? history : [];
  panel.hidden = !working.length && !done.length && !panel.querySelector(".side-q");
  const nowList = panel.querySelector("#task-now");
  const recentList = panel.querySelector("#task-recent");
  if (!nowList || !recentList) return;
  // Read out through the shared region, not an `aria-live` here: this panel
  // sits in the answer card, which may be hidden (nothing would be heard),
  // and the time left changes on every beat.
  const titles = working.map((item) => String(item.title || "Working")).join(", ");
  if (titles && titles !== announced) announce(`Working on: ${titles}`);
  announced = titles;
  nowList.replaceChildren(
    ...working.map((item) => {
      const li = el("li", "task-row", nowLine(item));
      if (Number.isFinite(item.percent)) {
        const bar = el("progress");
        bar.max = 100;
        bar.value = item.percent;
        li.append(bar);
      }
      const basis = basisWords(item);
      if (basis) li.append(el("span", "task-basis", basis));
      if (item.note) li.append(el("span", item.stuck ? "task-basis stuck" : "task-basis", String(item.note)));
      return li;
    }),
  );
  const nowSeconds = Date.now() / 1000;
  recentList.replaceChildren(
    ...done.slice(0, 8).map((entry) => {
      const li = el("li", "task-row");
      const more = el("details");
      const summary = el("summary");
      summary.append(el("span", "task-title", String(entry.title || "A task")),
        el("span", "task-basis", ` ${recentLine(entry, nowSeconds)}`),
        el("span", "task-more", " See more"));
      more.append(summary);
      const steps = el("ul", "task-steps");
      steps.replaceChildren(...seeMoreLines(entry).map((line) => el("li", "", line)));
      more.append(steps);
      li.append(more);
      return li;
    }),
  );
  panel.querySelector("#task-recent-head").hidden = !done.length;
  panel.querySelector("#task-now-head").hidden = !working.length;
}

/** Reads the answer text out of a `stream: false` body, or throws its error. */
export function answerFrom(body) {
  let parsed;
  try {
    parsed = JSON.parse(body);
  } catch {
    return String(body || "").trim();
  }
  if (parsed && parsed.error) {
    throw new Error(typeof parsed.error === "string" ? parsed.error : String(parsed.error.message || "The PC could not answer."));
  }
  const choice = parsed && Array.isArray(parsed.choices) ? parsed.choices[0] : null;
  return String((choice && choice.message && choice.message.content) || "").trim();
}

/**
 * Sends one side question and shows it, with its answer, in the panel.
 * Returns false (and sends nothing) when one is already out.
 */
export async function askOnTheSide(question, panel) {
  if (sideBusy || !TAURI || !TAURI.core || !panel) return false;
  sideBusy = true;
  const box = el("div", "side-q");
  box.append(el("span", "side-label", "Side question"), el("p", "side-ask", question));
  const answer = el("p", "side-answer", "Asking while the task keeps going…");
  const close = el("button", "side-close", "Dismiss");
  close.type = "button";
  close.addEventListener("click", () => {
    box.remove();
    render(panel);
  });
  box.append(answer, close);
  panel.querySelector("#side-questions").append(box);
  panel.hidden = false;
  let body = "";
  try {
    const channel = new TAURI.core.Channel();
    // Each message is one piece of hud_proxy's own reply (`head`, `data`,
    // `end`, see ChatFrame in hud_proxy.rs), not an event-bus frame, so it is
    // named `piece` to keep it apart from the bus frames that
    // tools/check_event_names.py reads.
    channel.onmessage = (raw) => {
      try {
        const piece = JSON.parse(raw);
        if (piece.kind === "data") body += String(piece.text || "");
      } catch {
        /* a frame we cannot read carries nothing to show */
      }
    };
    await TAURI.core.invoke("side_chat", {
      body: sideBody(question),
      onEvent: channel,
    });
    answer.textContent = answerFrom(body) || "Atlas sent back an empty answer.";
  } catch (err) {
    answer.textContent = `That side question did not get an answer: ${String((err && err.message) || err)}`;
    answer.classList.add("stuck");
  } finally {
    sideBusy = false;
  }
  return true;
}

export function sideQuestionBusy() {
  return sideBusy;
}

const panel = doc ? doc.getElementById("task-panel") : null;
if (panel && TAURI && TAURI.event && TAURI.event.listen) {
  TAURI.event.listen("task-progress", (event) => {
    const p = event.payload || {};
    latest = { now: Array.isArray(p.now) ? p.now : [], history: Array.isArray(p.history) ? p.history : [] };
    render(panel);
  });
}
