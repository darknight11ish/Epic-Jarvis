/**
 * Atlas desktop widget.
 *
 * A 320px pane that lives on the desktop. Two states — a 44px mini-pill and an
 * expanded card — plus three jobs:
 *
 *   • render telemetry pushed from Rust on a timer;
 *   • surface pending autonomy gates and resolve them in one click;
 *   • capture a note without summoning the spotlight.
 *
 * Everything privileged goes through app-defined commands, so this file holds
 * no secrets and needs no plugin capability of its own.
 */

/* ==========================================================================
   Tauri bridge
   ========================================================================== */

import {
  announce,
  amend as amendOnBackend,
  currentLink,
  currentQueue,
  decide as decideOnBackend,
  injectTaskNote,
  onEvent,
  onLink,
  onQueue,
  pauseTask,
  resumeTask,
  riskLine,
  expiryWords,
  goneWords,
  cardHasExpired,
  stopTask,
  followTheme,
  followZoom,
  linkWords,
  faceSignal,
  onSerious,
  start as startLink,
} from "./jarvis-link.js";
import { TARGETS, fileNote, loadTargets, noTargetsLine, targetName } from "./note-capture.js";
// The wrong-card fix: a decision names the card the buttons were PRESSED on,
// looked up in the live queue - never whichever card a queue re-read has since
// repainted in its place (docs/DEEP-AUDITS-2026-10-05.md §5, finding 1).
import { ApprovalTarget, GONE_DETAIL, GONE_LINE } from "./approval-target.js";
import { EMAIL_APPROVE, emailDetail, isEmailCard } from "./email-sending.js";
import { CARD_KICKER, CARD_TIMED_OUT, cardTitle } from "./card-words.js";
import { detailWords } from "./card-body-words.js";
import { needsFullCard } from "./heavy-approve.js";
import { SHAPES, ratingLine } from "./card-risk.js";
import { faceWords } from "./face-words.js";
// The PC answering while its own model is not: one rule, two windows
// (`laneWarning`'s sentences, `paintLaneWarning`'s DOM half). The HUD window
// imports the same file, so the two cannot come to different wording for one
// fact - and the phone's copy is read out of it by ModelWordsTest.
import { laneWarning, paintLaneWarning, startHealthBeat } from "./lane-warning.js";
// ... and the ONE action the owner decided that line should offer: start the
// model lane that is down, by running HIS OWN Windows logon task on the PC
// (`lane-start.js`). Kept in its own file so `lane-warning.js` still holds no
// verb for starting anything - `tests/lane-warning.mjs` checks exactly that,
// and it is the check that notices if acting creeps back into the words.
import {
  paintStartButton,
  refusalWords,
  startButton,
  startUntilSettled,
} from "./lane-start.js";
// ... and what JARVIS did about it by itself (`lane-auto.js`, the owner's
// decision of 2026-10-14). The backend restarts a dead lane on its own thread
// and writes the sentence; this draws it, with the one press that tells an
// automatic restart apart from a deliberate stop.
import { paintAutoNotice } from "./lane-auto.js";
import {
  isoDay,
  readHabits,
  WIDGET_HABIT_ALL_DONE,
  widgetHabitCount,
  widgetHabitRows,
} from "./life-log.js";
import { relayFaceVoice } from "./face-voice.js";
import { relayFaceMoments } from "./face-moments.js";
import { relayFaceMusic } from "./face-music.js";
import { startSkyFeed } from "./sky-feed.js";
import {
  actionsOf as focusActionsOf,
  clock as focusClock,
  HELD_WHEN_STALE as FOCUS_HELD,
  LABELS as FOCUS_LABELS,
  leftNow as focusLeftNow,
  LOCK_TITLE as FOCUS_LOCK_TITLE,
  readFocus,
  toneOf as focusToneOf,
} from "./focus.js";
import {
  APPEARED_WORDS as SCREEN_APPEARED,
  POLL_MS as SCREEN_POLL_MS,
  STOP_TITLE as SCREEN_STOP_TITLE,
  nextScreenWork,
  secondsRunning,
} from "./screen-work.js";
import {
  FACE_OPTION as BOARD_FACE_OPTION,
  LOCKED_OPENS_BAR as BOARD_LOCKED_OPENS_BAR,
  hideView as boardHideView,
  NEVER_HELD as BOARD_NEVER_HELD,
  paint as paintBoardBlocks,
  viewOf as boardViewOf,
} from "./widget-board.js";
// The approval clock's own second-level ticker (2026-10-08 cohesion audit,
// finding 2: this file's `setInterval(..., 1000)` and main.js's).
import { clockTimer, IDLE_MS } from "./clock-timer.js";

const TAURI = globalThis.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);

/** Calls a Rust command, resolving to null when the backend is absent. */
async function invoke(command, args = {}) {
  if (!IS_TAURI) {
    console.info(`[widget] invoke("${command}") skipped - no Tauri backend`);
    return null;
  }
  try {
    return await TAURI.core.invoke(command, args);
  } catch (error) {
    console.error(`[widget] invoke("${command}") failed:`, error);
    return null;
  }
}

/** Like `invoke`, but surfaces the failure to the caller. */
async function invokeStrict(command, args = {}) {
  if (!IS_TAURI) throw new Error("no Tauri backend");
  return TAURI.core.invoke(command, args);
}

/** Subscribes to a backend event. No-ops outside Tauri. */
async function listen(event, handler) {
  if (!TAURI || !TAURI.event || !TAURI.event.listen) return () => {};
  try {
    return await TAURI.event.listen(event, handler);
  } catch (error) {
    console.error(`[widget] listen("${event}") failed:`, error);
    return () => {};
  }
}

/* ==========================================================================
   DOM
   ========================================================================== */

const $ = (id) => document.getElementById(id);

const dom = {
  root: document.documentElement,
  shell: $("widget-shell"),
  tray: $("widget-tray"),
  faceWrap: $("face-wrap"),
  faceStatus: $("face-status"),
  faceFrame: $("face-frame"),
  board: $("board"),
  boardPick: $("board-pick"),
  boardBlocks: $("board-blocks"),

  focusStrip: $("focus-strip"),
  focusClock: $("focus-clock"),
  focusWord: $("focus-word"),
  focusPause: $("focus-pause"),
  focusLock: $("focus-lock"),
  focusStop: $("focus-stop"),

  habitStrip: $("habit-strip"),
  habitCount: $("habit-strip-count"),
  habitRows: $("habit-strip-rows"),

  screenStrip: $("screen-strip"),
  screenClock: $("screen-clock"),
  screenStop: $("screen-stop"),

  netDot: $("net-dot"),
  offline: $("widget-offline"),
  offlineText: $("widget-offline-text"),
  offlineRetry: $("widget-offline-retry"),
  model: $("widget-model"),
  modelText: $("widget-model-text"),
  modelFix: $("widget-model-fix"),
  modelStart: $("widget-model-start"),
  modelStartNote: $("widget-model-start-note"),
  modelAuto: $("widget-auto"),
  modelAutoText: $("widget-auto-text"),
  modelAutoSwitch: $("widget-auto-switch"),
  gpuTemp: $("gpu-temp-compact"),
  routePill: $("route-pill"),

  btnToggle: $("btn-toggle-expand"),
  btnPin: $("btn-pin"),
  btnSettings: $("btn-settings"),
  btnLog: $("btn-quick-log"),
  btnJoplin: $("btn-quick-joplin"),
  btnObs: $("btn-quick-obs"),

  meterVram: $("meter-vram"),
  meterCpu: $("meter-cpu"),
  meterGpu: $("meter-gpu"),
  vramVal: $("vram-val"),
  vramBar: $("vram-bar"),
  cpuVal: $("cpu-val"),
  cpuBar: $("cpu-bar"),
  gpuVal: $("gpu-val"),
  gpuBar: $("gpu-bar"),
  gpuCards: $("gpu-cards"),

  apprCard: $("approval-card"),
  apprRisk: $("appr-risk"),
  apprRaised: $("appr-raised"),
  apprRaisedChip: $("appr-raised-chip"),
  apprRaisedQuote: $("appr-raised-quote"),
  apprAction: $("appr-action"),
  apprDetail: $("appr-detail"),
  apprOptions: $("appr-options"),
  apprOptionsWhy: $("appr-options-why"),
  apprWhy: $("appr-why"),
  apprCount: $("appr-count"),
  apprNoteInput: $("appr-note"),
  btnApprNoteSend: $("btn-appr-note-send"),
  btnApprYes: $("btn-appr-yes"),
  btnApprNo: $("btn-appr-no"),

  widgetProgress: $("widget-progress"),
  taskControls: $("task-controls"),
  btnTaskPause: $("btn-task-pause"),
  btnTaskResume: $("btn-task-resume"),
  btnTaskStop: $("btn-task-stop"),
  taskNoteInput: $("task-note"),
  btnTaskNoteSend: $("btn-task-note-send"),

  captureTarget: $("capture-target"),
  captureRow: $("capture-row"),
  noteTargetsLine: $("note-targets-line"),
  captureInput: $("capture-input"),
  btnCaptureSend: $("btn-capture-send"),
  flash: $("widget-flash"),
};

/* ==========================================================================
   State
   ========================================================================== */

const state = {
  expanded: false,
  alwaysOnTop: true,
  /** Id of the gate awaiting a decision, or null. */
  approval: null,
  /** Which card a decision belongs to (approval-target.js): the one this
   *  window painted and the owner pressed, looked up in the queue that is live
   *  when the click lands. `state.approval` alone was not enough: a queue
   *  re-read replaces it under the owner's finger, and the click then decided
   *  whatever had slid into slot 0. */
  cards: new ApprovalTarget(),
  /** `"logseq"`, `"joplin"` or `"obsidian"` — which store the capture field
   *  files to. Only ever one the PC says is set up. */
  captureTarget: "logseq",
  /** Which note apps the PC is set up for (note-capture.js `readTargets`).
   *  Unknown until the PC answers - and unknown shows none, never all. */
  noteTargets: { known: false, why: "not checked yet" },
  /** A note is being filed. Separate from `deciding`: they are unrelated, and
   *  one shared flag meant each silently disabled the other. */
  busy: false,
  /** A decision is in flight. */
  deciding: false,
  /** The id already answered from this window, so a second click cannot send
   *  a contradictory decision before the resolution broadcast lands. */
  decided: null,
  /** Whether the card on screen is past its deadline (2026-10-28), so the
   *  one-second clock calls `syncApprovalButtons` once - at the moment the two
   *  buttons go - rather than on every tick after it. */
  expiredCard: false,
  /** A note is being sent for the current approval. Its own flag, on
   *  purpose - `busy` (the Logseq/Joplin capture) and `deciding` already
   *  learned this lesson once: one shared flag makes two unrelated actions
   *  silently no-op each other. */
  noteBusy: false,
  /** A pause/resume/stop request for the running task is in flight - its
   *  own flag for the same reason as `noteBusy` above. */
  taskActionBusy: false,
  /** A note for the running task is being sent. */
  taskNoteBusy: false,
  /** `link.activity` as last reported by the server - "working", "paused",
   *  or "idle". This, and ONLY this, decides whether Resume or Pause is
   *  shown: clicking Pause does not flip it, because a click only proves a
   *  request was SENT, never that the task actually paused. Read the
   *  comment on `sendTaskAction` before changing that - it is the one
   *  honesty rule this whole feature exists to hold. */
  taskActivity: "idle",
  /** App lock is on (Settings, Security). While it is, an approval card
   *  here shows the notice's title only, and Approve opens the Atlas bar -
   *  behind the lock - instead of approving. See `applyAppLock`. */
  appLock: false,
};

/**
 * Saturation thresholds for VRAM, where running out is a real failure.
 *
 * CPU and GPU *utilisation* are deliberately not coloured this way: a GPU at
 * 95% during inference is the machine working, not the machine in trouble, and
 * an amber bar there would train the eye to ignore the colour that matters.
 */
const WARN_AT = 80;
const CRITICAL_AT = 92;

/** GPU temperature, in °C — this is the GPU number worth a warning colour. */
const TEMP_WARN = 78;
const TEMP_CRITICAL = 87;

/**
 * How often the widget asks whether the PC's own model is running. The number
 * itself lives in `lane-warning.js` (`HEALTH_BEAT_MS`), shared with the Atlas
 * bar - they are watching one fact between them.
 *
 * Nothing on the event bus reports a lane dying, so a probe is the only way to
 * hear it - and the incident this exists for (2026-10-13: both of the owner's
 * lanes dead for about five hours) is exactly what boot-only probing produced.
 */

/** One health probe at a time: a slow PC must not stack them up. */
let healthBusy = false;

/* ==========================================================================
   The model lane's row - the ONE action, and what Atlas did by itself

   TWO owner decisions, on one read of one route.

   "Start the local model" (2026-10-13): the standing row above used to do
   nothing; it now offers the one action, which asks the PC to run ITS OWN
   Windows logon task for the lane the chat uses, and then watches that lane
   until it answers. Nothing here builds a command line, and nothing here
   decides which lane: the backend looks the task up on the PC, by the half of
   its name a rename does not touch.

   Starting is not arriving. `start_model_lane` returns as soon as the PC has
   launched the task, so the press does NOT clear the row: `startUntilSettled`
   keeps reading `/api/model-lanes` until the lane answers or the PC says it did
   not come up, and only a real "up" clears anything. When it does not come up,
   the PC's own sentence is shown and the row stays standing.

   And "Also restart the lane automatically when it dies" (2026-10-14): the
   BACKEND does that now, on its own thread, and writes the sentence - one
   sentence, in one place. `lane-auto.js` draws it, with the one press that
   tells an automatic restart apart from a deliberate stop, and this window
   composes none of those words itself.
   ========================================================================== */

/** The last read of the lane, as both halves of the row are drawn from it. */
let laneState = null;
/** True while a press is being watched, so the button cannot be pressed twice. */
let laneStarting = false;
/** True while the switch's own press is in flight. */
let laneAutoBusy = false;
/** The PC's own refusal, or this app's plain sentence, for that switch. */
let laneAutoFailure = "";

/** Redraws both halves of the row from the last read. */
function paintLane() {
  // Each half guards on its OWN element, not on the other's: a window that has
  // the automatic line but not the button must still draw the line (the audit
  // of 2026-10-14 found this gated on `dom.modelStart`, which would have hidden
  // "Atlas restarted it" in any window whose button markup went missing).
  if (dom.modelStart) {
    if (laneStarting) {
      // While a start is in flight the last read is shown as "starting", so a
      // slow press cannot look like a stalled one.
      paintStartButton(document, { ...(laneState || {}), state: "starting" },
        startTheLane);
    } else {
      paintStartButton(document, laneState, startTheLane);
    }
  }
  paintAutoNotice(document, laneState, setLaneAuto, laneAutoFailure);
}

/** Reads the lane's state and draws the row from it. Never throws. */
let laneAsking = false;

async function refreshLane() {
  // One lane read at a time: the health beat can outlast a slow answer, and
  // stacked reads are how a widget starts costing more than it looks.
  if (laneAsking) return laneState;
  laneAsking = true;
  try {
    // `invokeStrict`, because a refusal from the PC carries the sentence the
    // owner is meant to read, and swallowing it would leave the row saying
    // nothing about why.
    laneState = await invokeStrict("read_model_lane");
  } catch (err) {
    // No answer is not a lane that is down: keep what was last known. (An
    // older backend has no route, so there is simply no row to draw.)
    if (!laneState) {
      if (dom.modelStart) dom.modelStart.hidden = true;
      if (dom.modelStartNote) dom.modelStartNote.hidden = true;
      paintAutoNotice(document, null, null);
      return null;
    }
  } finally {
    laneAsking = false;
  }
  paintLane();
  return laneState;
}

/** The owner's press on the switch: off at once, on at once, no card. */
async function setLaneAuto(on) {
  if (laneAutoBusy) return;
  laneAutoBusy = true;
  laneAutoFailure = "";
  paintLane();
  try {
    // The PC's own answer is the new reading, so the row is drawn from what
    // really happened rather than from what was asked for.
    const reply = await invokeStrict("set_model_lane_auto", { on: Boolean(on) });
    if (reply) laneState = reply;
  } catch (err) {
    // Refused, or the PC did not answer. Said plainly, and the switch is left
    // exactly as it was - never a change this window claims but did not make.
    laneAutoFailure = String((err && err.message) || err || "").trim()
      || "The PC did not answer, so nothing changed.";
  } finally {
    laneAutoBusy = false;
  }
  await refreshLane();
}

/** The press: ask the PC, then watch until the lane answers or the PC gives up. */
async function startTheLane() {
  if (laneStarting) return;
  laneStarting = true;
  paintLane();
  const outcome = await startUntilSettled(
    () => invokeStrict("start_model_lane"),
    () => invokeStrict("read_model_lane"),
  );
  laneStarting = false;
  if (outcome && outcome.lane) laneState = outcome.lane;
  await refreshLane();
  if (outcome && !outcome.ok && dom.modelStartNote) {
    // Did not come up, or the PC refused it. Said in the PC's own words (or
    // this app's plain sentence when the press never landed), and the warning
    // is left standing - which is the whole point.
    dom.modelStartNote.textContent = outcome.words || refusalWords(null);
    dom.modelStartNote.hidden = false;
  } else if (outcome && outcome.ok && dom.modelStartNote) {
    dom.modelStartNote.textContent = "";
    dom.modelStartNote.hidden = true;
  }
  if (outcome && outcome.ok) {
    // The lane really answered: ask again so the row clears from the PC's own
    // verdict rather than from this window's opinion.
    refreshHealth();
  }
}

/* ==========================================================================
   Native window sizing
   ========================================================================== */

let lastHeight = 0;
let sizeTimer = null;

/**
 * Asks the backend to match the window to the shell.
 *
 * Coalesced for the same reason the spotlight coalesces: each resize is a
 * `SetWindowPos` on an Acrylic-backed transparent window, and DWM recomposites
 * the blur every time.
 */
function syncSize() {
  if (sizeTimer !== null) return;
  sizeTimer = setTimeout(() => {
    sizeTimer = null;
    const height = Math.ceil(dom.shell.getBoundingClientRect().height);
    if (!height || Math.abs(height - lastHeight) < 2) return;
    lastHeight = height;
    invoke("resize_desktop_widget", { expanded: state.expanded, height });
  }, 60);
}

if (typeof ResizeObserver !== "undefined") {
  new ResizeObserver(syncSize).observe(dom.shell);
}

/* ==========================================================================
   Focus session (focus.js; JARVIS-API.md section 31)

   A countdown under the bar while a session runs, tinted when the owner is
   off target, with Pause / Resume, Lock on and Stop - ONE thing per tap, no
   card. Resume and Lock on wait while the link is stale (Rust refuses them
   too); Pause and Stop do not. Never what was in front: the PC sends only
   booleans and counts, and says the distraction out loud through the Atlas
   bar (focus.rs play_callout), not here.
   ========================================================================== */

const focus = { view: null, readAt: 0, triedAt: 0, timer: null, loading: false, again: false,
  readOnce: false };
const FOCUS_WORDS = { drift: "off target", paused: "paused", settling: "settling in",
  on: "on target" };

async function loadFocus() {
  if (!IS_TAURI) return;
  if (focus.loading) {
    focus.again = true;
    return;
  }
  focus.loading = true;
  focus.triedAt = Date.now();
  try {
    const got = await invoke("focus_status");
    if (got) {
      focus.view = readFocus(got);
      focus.readAt = Date.now();
      focus.readOnce = true;
    }
  } finally {
    focus.loading = false;
  }
  if (focus.again) {
    focus.again = false;
    await loadFocus();
    return;
  }
  paintFocus();
}

function focusTickOnce() {
  const v = focus.view;
  if (!v || !v.on) return;
  const left = focusLeftNow(v, Date.now() - focus.readAt);
  dom.focusClock.textContent = focusClock(left);
  // At zero, ask the PC whether it has ended - every 2 s at most, like the
  // Brain, not every second (bug audit 2026-09-26, "possible" list).
  if (left <= 0 && !focus.loading && Date.now() - focus.triedAt > 2000) loadFocus();
}

function syncFocusButtons() {
  if (!dom.focusStrip) return;
  const canAct = linkWords(currentLink()).canAct;
  for (const b of [dom.focusPause, dom.focusLock, dom.focusStop]) {
    const held = FOCUS_HELD.has(b.dataset.action) && !canAct;
    b.disabled = held || b.dataset.busy === "true";
  }
}

function paintFocus() {
  if (!dom.focusStrip) return;
  const v = focus.view;
  const on = Boolean(v && v.available && v.on);
  dom.focusStrip.hidden = !on;
  if (on) {
    const tone = focusToneOf(v);
    dom.focusStrip.dataset.tone = tone;
    dom.focusWord.textContent = v.excused && v.drifting ? "research" : FOCUS_WORDS[tone] || "";
    dom.focusClock.textContent = focusClock(focusLeftNow(v, Date.now() - focus.readAt));
    const [first] = focusActionsOf(v, "widget");
    dom.focusPause.textContent = FOCUS_LABELS[first];
    dom.focusPause.dataset.action = first;
    dom.focusLock.dataset.action = "lock";
    dom.focusLock.title = FOCUS_LOCK_TITLE;
    dom.focusStop.dataset.action = "stop";
    syncFocusButtons();
  }
  const ticking = on && !v.paused;
  if (ticking && !focus.timer) focus.timer = setInterval(focusTickOnce, 1000);
  if (!ticking && focus.timer) {
    clearInterval(focus.timer);
    focus.timer = null;
  }
  syncSize();
}

async function focusAct(button) {
  const action = button.dataset.action;
  if (!action) return;
  button.dataset.busy = "true";
  syncFocusButtons();
  try {
    const out = await invokeStrict("focus_act", { action, minutes: null });
    announce(String((out && out.said) || "Done."));
  } catch (error) {
    announce(String(error && error.message ? error.message : error));
  } finally {
    button.dataset.busy = "false";
  }
  await loadFocus();
}

for (const b of [dom.focusPause, dom.focusLock, dom.focusStop]) {
  if (b) b.addEventListener("click", () => focusAct(b));
}

/* ==========================================================================
   Habits to do today (life-log.js widgetHabitRows; Streak step 2)

   The habits not yet ticked, at most three, each with ONE Done button, under
   the bar. Read when the link comes up and every minute; shown only when
   there is something to tick and the private lists are not hidden. Done is
   the same tick the Brain's card sends - no card - and is held while the link
   is stale (Rust refuses it too).
   ========================================================================== */

const habitStrip = { view: null, loading: false, again: false, at: 0 };

async function loadHabitStrip() {
  if (!IS_TAURI) return;
  if (habitStrip.loading) {
    habitStrip.again = true;
    return;
  }
  habitStrip.loading = true;
  try {
    const got = await invoke("widget_habits");
    habitStrip.view = got ? readHabits(got) : null;
    habitStrip.at = Date.now();
  } finally {
    habitStrip.loading = false;
  }
  if (habitStrip.again) {
    habitStrip.again = false;
    await loadHabitStrip();
    return;
  }
  paintHabitStrip();
}

function paintHabitStrip() {
  if (!dom.habitStrip) return;
  const shown = widgetHabitRows(habitStrip.view, isoDay(new Date()));
  dom.habitStrip.hidden = !shown.show;
  if (!shown.show) {
    dom.habitRows.replaceChildren();
    syncSize();
    return;
  }
  dom.habitCount.textContent = widgetHabitCount(shown.done, shown.total);
  const canAct = linkWords(currentLink()).canAct;
  const rows = shown.rows.map((r) => {
    const row = document.createElement("div");
    row.className = "habit-strip-row";
    row.dataset.habit = r.id;
    const name = document.createElement("span");
    name.className = "habit-strip-name";
    name.textContent = r.text;
    const done = document.createElement("button");
    done.type = "button";
    done.className = "btn btn-quiet";
    done.textContent = "Done";
    done.disabled = !canAct;
    done.title = canAct ? "Ticks this habit for today. No approval card." : "Held while the link is catching up.";
    done.addEventListener("click", () => tickHabitFromStrip(r.id, done));
    row.append(name, done);
    return row;
  });
  if (!rows.length) {
    const all = document.createElement("div");
    all.className = "habit-strip-all";
    all.textContent = WIDGET_HABIT_ALL_DONE;
    rows.push(all);
  }
  dom.habitRows.replaceChildren(...rows);
  syncSize();
}

async function tickHabitFromStrip(id, button) {
  button.disabled = true;
  try {
    const out = await invokeStrict("widget_habit_done", { id });
    announce(out && out.ok === false ? String(out.error || "Refused.") : "Ticked.");
  } catch (error) {
    announce(String(error && error.message ? error.message : error));
  }
  await loadHabitStrip();
}

/* ==========================================================================
   "Atlas is working on your screen, 0:42 - Stop" (screen-work.js)

   Asked of the PC every two seconds, and only while the event stream says
   Atlas is working - an idle Atlas costs no requests. Rust answers from
   GET /api/task's running list (screen_work.rs), so the line shows only
   while a screen-control plan really runs. When the stream stops saying
   "working" the PC is asked once more, and a failed last ask hides the line
   rather than leaving a stale clock running. Stop is Stop everything,
   never held: not by a stale link, not by App lock.
   ========================================================================== */

const screenWork = { view: null, poll: null, tick: null, loading: false, again: false };

async function loadScreenWork({ hideOnError = false } = {}) {
  if (!IS_TAURI) return;
  if (screenWork.loading) {
    // Asked again while an ask is out: once more afterwards, and a "last
    // ask" (hide on failure) is never downgraded by an ordinary poll.
    screenWork.again = { hideOnError: hideOnError || Boolean(screenWork.again && screenWork.again.hideOnError) };
    return;
  }
  screenWork.loading = true;
  try {
    const got = await invokeStrict("screen_work");
    paintScreenWork(nextScreenWork(screenWork.view, got, Date.now()));
  } catch (error) {
    // Nothing new is known. Keep the line while Atlas still reports it is
    // working; drop it once it does not.
    if (hideOnError) paintScreenWork(null);
  } finally {
    screenWork.loading = false;
  }
  if (screenWork.again) {
    const next = screenWork.again;
    screenWork.again = false;
    await loadScreenWork(next);
  }
}

function screenTickOnce() {
  if (!screenWork.view || !dom.screenClock) return;
  dom.screenClock.textContent = focusClock(secondsRunning(screenWork.view, Date.now()));
}

function paintScreenWork(view) {
  if (!dom.screenStrip) return;
  const appeared = Boolean(view) && !screenWork.view;
  screenWork.view = view;
  dom.screenStrip.hidden = !view;
  if (view) {
    screenTickOnce();
    if (!screenWork.tick) screenWork.tick = setInterval(screenTickOnce, 1000);
    // Once, when it appears - never the clock every second.
    if (appeared) announce(SCREEN_APPEARED);
  } else if (screenWork.tick) {
    clearInterval(screenWork.tick);
    screenWork.tick = null;
  }
  syncSize();
}

/** Called on every link report: ask while working, stop asking after. */
function syncScreenPolling(link) {
  const working = Boolean(link && link.connected && link.activity === "working");
  if (working && !screenWork.poll) {
    loadScreenWork();
    screenWork.poll = setInterval(() => loadScreenWork(), SCREEN_POLL_MS);
  } else if (!working && screenWork.poll) {
    clearInterval(screenWork.poll);
    screenWork.poll = null;
    loadScreenWork({ hideOnError: true });
  } else if (!working && screenWork.view) {
    loadScreenWork({ hideOnError: true });
  }
}

async function screenStop() {
  const b = dom.screenStop;
  if (!b || b.disabled) return;
  b.disabled = true;
  try {
    await invokeStrict("stop_everything");
    // The notification says what was stopped; this says it was sent.
    flash("Stop sent.", "ok",
      "Stop everything sent. Atlas stops before its next step; steps already done stay done. A notification says what was stopped.");
  } catch (error) {
    flash(String((error && error.message) || error), "bad");
  } finally {
    b.disabled = false;
  }
  // The line goes when the PC says the plan has ended, not on this click.
  setTimeout(() => loadScreenWork(), 800);
}

if (dom.screenStop) {
  dom.screenStop.title = SCREEN_STOP_TITLE;
  dom.screenStop.addEventListener("click", screenStop);
}

/* ==========================================================================
   Expand / collapse / pin
   ========================================================================== */

/**
 * Shows or hides the live face preview and starts or stops its animation.
 *
 * The face is a live canvas animating every frame. `hidden` on its wrapper
 * stops it being SEEN but not being DRAWN — an iframe's rAF loop keeps
 * running under `display:none`, so clearing `src` is what actually stops
 * the work rather than just hiding its output. Re-set on every show rather
 * than only the first time, so a face or colour the owner changed while
 * hidden shows up on the next open without this window needing its own
 * copy of the appearance-changed listener.
 *
 * Hidden while collapsed (nothing to see), and ALSO hidden whenever an
 * approval card is open — the single biggest, most purely decorative thing
 * in the tray, freeing the height an urgent, long approval needs to keep
 * Approve on screen rather than clipped past `WIDGET_MAX_HEIGHT`
 * (`src-tauri/src/windows.rs`, 400px — a real, hard ceiling the window
 * cannot grow past, not a soft target).
 *
 * Known, harmless race: prefs (expanded or not) and the pending-approval
 * queue resolve independently at boot. A widget that starts already
 * expanded WITH an approval already waiting briefly starts loading the
 * face before the queue read lands, then cancels that load here a moment
 * later — a real aborted request a strict test harness can flag, with no
 * user-visible effect (nothing was ever painted). Not worth serialising
 * boot on the queue read to close a gap nobody can see.
 */
function applyFaceVisibility() {
  const drawn = Boolean(board.id && board.view);
  // "Your widget" takes the face's place while one is chosen and drawn.
  const show = state.expanded && !state.approval && !drawn;
  // BOARD MODE (2026-11-14): while a described widget is DRAWN, the window's
  // own coloured backdrop gives way (widget.css `.widget-shell.board-mode`),
  // so the widget's own shade is what the owner sees over his desktop. Without
  // it "See-through" is a setting that looks applied and is not: the card's
  // 50% sits on this shell's 86%, which composites to 93%. Only while the tray
  // is open - collapsed, the widget is not on screen and the pill keeps its
  // backdrop - and it is a class, so every other state is untouched.
  if (dom.shell) {
    dom.shell.classList.toggle("board-mode", state.expanded && drawn && !state.approval);
    // A card is up: the meters, habits and your widget make way,
    // so Approve and Deny stay inside the window's 400px ceiling (widget.css
    // `.approval-mode`).
    dom.shell.classList.toggle("approval-mode", Boolean(state.approval));
  }
  if (dom.faceWrap) dom.faceWrap.hidden = !show;
  // `feed=parent`: this window tells the face what to wear and what state to
  // show, the way the HUD does. The frame used to ask for the owner's face
  // itself and was refused - the widget's capability had no appearance
  // permission at all - so the widget always wore the default face in the
  // default colours. And an event sent to this window is delivered to its
  // top-level page, never to a frame inside it, so the frame could not have
  // followed a change anyway. See `postFace`.
  // Only when it changes: setting the same address again restarts the load
  // (and "Your widget" repaints call this after every read).
  // Loaded once and then only hidden. Emptying the address on every fold made
  // each unfold load the face page again: its words showed for a moment and the
  // 3D drawing was built again from nothing (field test, 2026-12-28). A hidden
  // face draws nothing (faces.html drawingAsleep).
  const frame = dom.faceFrame;
  if (show && frame && !frame.getAttribute("src")) {
    // Not shown until the page is in its picture-only shape.
    frame.style.visibility = "hidden";
    frame.addEventListener("load", () => requestAnimationFrame(() => { frame.style.visibility = ""; }),
      { once: true });
    frame.src = "faces.html?mode=display&feed=parent&clip=circle";
  }
}

/* ==========================================================================
   "Your widget" (widget-board.js; JARVIS-API.md section 86)

   One of the widgets the owner described in the Brain, drawn in place of
   the face. Which one is a per-window convenience kept in this window's
   own storage (never the widget's contents). Read when the tray opens,
   when the choice changes, on a schedule or focus event, and once a minute
   while it is on screen. Rust (brain/widgets.rs widget_board) takes the
   private words out while App lock is on or the lists are hidden; the
   buttons go through ONE command with a closed list of five.
   ========================================================================== */

const BOARD_KEY = "jarvis.widgetBoard";
const BOARD_READ_MS = 60000;
const board = { id: "", names: [], view: null, loading: false, again: false, timer: null };

function boardChoice() {
  try {
    return localStorage.getItem(BOARD_KEY) || "";
  } catch (error) {
    return "";
  }
}

function saveBoardChoice(id) {
  try {
    if (id) localStorage.setItem(BOARD_KEY, id);
    else localStorage.removeItem(BOARD_KEY);
  } catch (error) {
    /* private mode: the choice lasts until the window closes */
  }
}

async function loadBoard() {
  if (!IS_TAURI || !dom.board) return;
  if (board.loading) {
    board.again = true;
    return;
  }
  board.loading = true;
  try {
    const got = await invokeStrict("widget_board", { id: board.id || null });
    if (got && got.available !== false) {
      board.names = Array.isArray(got.widgets) ? got.widgets : [];
      if (board.id && !board.names.some((w) => w && w.id === board.id)) {
        board.id = "";
        saveBoardChoice("");
      }
      const view = got.shown ? boardViewOf(got.shown) : null;
      board.view = view && got.hidden ? boardHideView(view) : view;
    } else {
      board.names = [];
      board.view = null;
    }
  } catch (error) {
    // Not read: keep what is on screen; the offline row already says why.
    console.warn("[widget] could not read the widget:", error);
  } finally {
    board.loading = false;
  }
  if (board.again) {
    board.again = false;
    await loadBoard();
    return;
  }
  paintBoard();
}

function boardCanPress(action) {
  return BOARD_NEVER_HELD.includes(action) || linkWords(currentLink()).canAct;
}

/** Under App lock the tiles that act open the locked Atlas bar instead
 *  (the owner, 2026-09-28) - like the approval's Approve. Stop everything
 *  and Brief me (which opens the Brain behind the lock) are unchanged. */
function boardOpensBar(action) {
  return state.appLock && !BOARD_NEVER_HELD.includes(action);
}

async function pressBoard(action, btn) {
  if (boardOpensBar(action)) {
    flash(BOARD_LOCKED_OPENS_BAR);
    try {
      // Rust refuses to act under App lock too: it only opens the bar.
      await invokeStrict("widget_board_action", { action });
    } catch (error) {
      flash(String((error && error.message) || error), "bad");
    }
    return;
  }
  if (!boardCanPress(action)) return;
  btn.disabled = true;
  try {
    const said = await invokeStrict("widget_board_action", { action });
    flash(String(said || "Done."));
  } catch (error) {
    flash(String((error && error.message) || error), "bad");
  } finally {
    btn.disabled = !boardCanPress(action);
  }
  setTimeout(loadBoard, 1500);
}

function paintBoard() {
  if (!dom.board) return;
  dom.board.hidden = !board.names.length;
  if (dom.boardPick) {
    const options = [new Option(BOARD_FACE_OPTION, "")];
    board.names.forEach((w, i) => {
      options.push(new Option(w.name || `Widget ${i + 1}`, w.id));
    });
    dom.boardPick.replaceChildren(...options);
    dom.boardPick.value = board.id;
  }
  const view = board.id ? board.view : null;
  dom.boardBlocks.hidden = !view;
  paintBoardBlocks(dom.boardBlocks, view, { canPress: boardCanPress, onPress: pressBoard });
  applyFaceVisibility();
  syncBoardTimer();
  syncSize();
}

/** Greys the buttons again when the link changes, without a read. */
function syncBoardButtons() {
  if (!dom.boardBlocks) return;
  for (const b of dom.boardBlocks.querySelectorAll("button[data-action]")) {
    b.disabled = !boardCanPress(b.dataset.action);
  }
}

function syncBoardTimer() {
  const want = state.expanded && Boolean(board.id);
  if (want && !board.timer) board.timer = setInterval(loadBoard, BOARD_READ_MS);
  if (!want && board.timer) {
    clearInterval(board.timer);
    board.timer = null;
  }
}

if (dom.boardPick) {
  dom.boardPick.addEventListener("change", () => {
    board.id = dom.boardPick.value || "";
    board.view = null;
    saveBoardChoice(board.id);
    paintBoard();
    loadBoard();
  });
}

/** The owner's appearance document, as this window last read it. */
let faceAppearance = null;

/** Hands the face frame the state to show and the face to wear. */
function postFace() {
  const frame = dom.faceFrame;
  if (!frame || !frame.contentWindow || !frame.getAttribute("src")) return;
  // state, plus `offline` (the "not connected" ring), `waiting` (banked's
  // notches) and `serious` (a crisis answer's calm, plain pose, section
  // 38.1) - jarvis-link.js faceSignal. The widget's own offline row says it
  // in words.
  const signal = faceSignal(currentLink());
  const message = { type: "jarvis-hud-face", ...signal };
  // What the face shows, in words, for a screen reader: the frame is hidden
  // from it (aria-hidden), so this live region says it, in the phone's
  // sentences (face-words.js). Only while the face is on screen.
  if (dom.faceStatus) {
    const words = faceWords(signal);
    if (dom.faceStatus.textContent !== words) dom.faceStatus.textContent = words;
  }
  if (faceAppearance) message.appearance = faceAppearance;
  try {
    frame.contentWindow.postMessage(message, location.origin);
  } catch (error) {
    /* the frame is mid-navigation; its load event posts again */
  }
}

/**
 * Reads the owner's face. `fromServer` once at boot - `get_appearance` asks
 * Atlas, so a face or colour changed on the phone arrives - and from memory
 * (`appearance_snapshot`) after that. Never `get_appearance` from inside the
 * `appearance-changed` listener: that command broadcasts the same event, and
 * listening to your own echo is a loop.
 */
async function readFaceAppearance(fromServer) {
  if (!IS_TAURI) return;
  try {
    const doc = await TAURI.core.invoke(fromServer ? "get_appearance" : "appearance_snapshot");
    if (doc && typeof doc === "object") faceAppearance = { face: doc.face || null, bindings: doc.bindings || {} };
  } catch (error) {
    if (fromServer) return readFaceAppearance(false);
  }
  postFace();
}

function applyExpanded(expanded) {
  state.expanded = expanded;
  dom.root.dataset.state = expanded ? "expanded" : "collapsed";
  dom.tray.hidden = !expanded;
  const action = expanded ? "Collapse" : "Expand";
  dom.btnToggle.title = `${action} (E)`;
  // The button's accessible NAME has to follow the state too, not just its
  // tooltip: the widget boots expanded, so the static "Expand widget" in
  // widget.html told a screen reader the opposite of what the click does
  // (click audit, 2026-10-08). The visible-to-a-reader span IS the name.
  const name = dom.btnToggle.querySelector(".sr-only");
  if (name) name.textContent = `${action} widget`;
  applyFaceVisibility();
  syncBoardTimer();
  if (expanded) loadBoard();
  syncSize();
}

async function toggleExpand() {
  // Folding up fades the tray out first, so it does not simply vanish.
  if (state.expanded && dom.shell && !window.matchMedia("(prefers-reduced-motion: reduce)").matches
      && document.documentElement.dataset.motion !== "still") {
    dom.shell.classList.add("folding");
    await new Promise((done) => setTimeout(done, 220));
    dom.shell.classList.remove("folding");
  }
  applyExpanded(!state.expanded);
  // Send the state change immediately; syncSize follows with the measurement.
  await invoke("resize_desktop_widget", { expanded: state.expanded });
}

async function setPinned(alwaysOnTop) {
  state.alwaysOnTop = alwaysOnTop;
  dom.btnPin.setAttribute("aria-pressed", String(alwaysOnTop));
  dom.btnPin.title = alwaysOnTop
    ? "Floating above other windows"
    : "Pinned to the desktop — active windows cover it";
  await invoke("set_widget_always_on_top", { alwaysOnTop });
}

/* ==========================================================================
   Telemetry rendering
   ========================================================================== */

/** Classifies a 0-100 reading for the meter colour. */
function levelFor(percent) {
  if (percent >= CRITICAL_AT) return "critical";
  if (percent >= WARN_AT) return "warn";
  return "ok";
}

/**
 * Paints one meter. `level` decides the colour and is passed in separately from
 * the width, because the bar's length and its severity are not always the same
 * measurement — the GPU bar shows load but warns on heat.
 */
function paintMeter(meter, bar, percent, available, level = "ok") {
  meter.dataset.available = String(Boolean(available));
  if (!available) {
    bar.style.transform = "scaleX(0)";
    meter.dataset.level = "ok";
    return;
  }
  const clamped = Math.max(0, Math.min(100, percent));
  // scaleX rather than width: see the comment on `.meter-track i`. This runs
  // every three seconds for as long as the widget is open.
  bar.style.transform = `scaleX(${clamped / 100})`;
  meter.dataset.level = level;
}

/** Severity for a GPU temperature reading. */
function tempLevel(celsius) {
  if (!Number.isFinite(celsius)) return "ok";
  if (celsius >= TEMP_CRITICAL) return "critical";
  if (celsius >= TEMP_WARN) return "warn";
  return "ok";
}

function applyTelemetry(data) {
  if (!data) return;

  // CPU is always available.
  const cpu = Number(data.cpuPercent) || 0;
  dom.cpuVal.textContent = `${cpu.toFixed(0)}%`;
  // Neutral colour: a busy CPU is not a fault.
  paintMeter(dom.meterCpu, dom.cpuBar, cpu, true, "ok");

  // GPU and VRAM only exist when nvidia-smi answered.
  const hasVram = Number.isFinite(data.vramUsedMb) && Number.isFinite(data.vramTotalMb) && data.vramTotalMb > 0;
  if (hasVram) {
    const used = data.vramUsedMb / 1024;
    const total = data.vramTotalMb / 1024;
    dom.vramVal.textContent = `${used.toFixed(1)} / ${total.toFixed(1)} GB`;
    const vramPercent = (data.vramUsedMb / data.vramTotalMb) * 100;
    paintMeter(dom.meterVram, dom.vramBar, vramPercent, true, levelFor(vramPercent));
  } else {
    dom.vramVal.textContent = "n/a";
    paintMeter(dom.meterVram, dom.vramBar, 0, false);
  }

  const hasGpu = Number.isFinite(data.gpuUtilPercent) || Number.isFinite(data.gpuTempC);
  if (hasGpu) {
    const util = Number.isFinite(data.gpuUtilPercent) ? data.gpuUtilPercent : 0;
    const temp = Number.isFinite(data.gpuTempC) ? `${data.gpuTempC}°` : "--°";
    dom.gpuVal.textContent = `${util}% · ${temp}`;
    // Length is load; colour is heat.
    paintMeter(dom.meterGpu, dom.gpuBar, util, true, tempLevel(data.gpuTempC));
  } else {
    dom.gpuVal.textContent = "n/a";
    paintMeter(dom.meterGpu, dom.gpuBar, 0, false);
  }

  // Every card, one line each, once there are two (I12, 2026-09-26): the
  // meters above are the first card's, so a second card was never shown.
  const cards = gpuCards(data);
  paintGpuCards(cards);

  // Compact readout: temperature is the one number worth a glance when the
  // widget is collapsed - the HOTTEST card's, so a hot second card shows.
  const hottest = cards.reduce((t, c) => (Number.isFinite(c.tempC) && c.tempC > t ? c.tempC : t),
    Number.isFinite(data.gpuTempC) ? data.gpuTempC : -Infinity);
  if (Number.isFinite(hottest)) {
    dom.gpuTemp.textContent = `${hottest}°`;
    dom.gpuTemp.title = cards.length > 1 ? "The hottest graphics card's temperature" : "GPU temperature";
    dom.gpuTemp.classList.toggle("hot", hottest >= TEMP_WARN);
    dom.gpuTemp.classList.toggle("critical", hottest >= TEMP_CRITICAL);
  } else {
    dom.gpuTemp.textContent = `${Math.round(cpu)}%`;
    dom.gpuTemp.title = "CPU load (no NVIDIA GPU detected)";
  }

  if (data.routeLane) applyLane(data.routeLane);
}

/** The telemetry's `gpus`, read: numbers only where they are numbers. */
function gpuCards(data) {
  const list = Array.isArray(data.gpus) ? data.gpus : [];
  const num = (v) => (Number.isFinite(v) ? v : null);
  return list.filter((g) => g && typeof g === "object").map((g, i) => ({
    name: typeof g.name === "string" && g.name.trim() ? g.name.trim() : `Card ${i + 1}`,
    tempC: num(g.tempC),
    util: num(g.utilPercent),
    usedMb: num(g.vramUsedMb),
    totalMb: num(g.vramTotalMb),
    powerW: num(g.powerW),
  }));
}

/** "RTX 2060 · 38° · 0.3 / 12.0 GB · 10 W" - one card's line. */
function gpuCardLine(c) {
  const short = c.name.replace(/^NVIDIA\s+/i, "").replace(/^GeForce\s+/i, "");
  const bits = [short];
  if (c.tempC !== null) bits.push(`${c.tempC}°`);
  if (c.util !== null) bits.push(`${c.util}%`);
  if (c.usedMb !== null && c.totalMb) bits.push(`${(c.usedMb / 1024).toFixed(1)} / ${(c.totalMb / 1024).toFixed(1)} GB`);
  if (c.powerW !== null) bits.push(`${c.powerW} W`);
  return bits.join(" · ");
}

function paintGpuCards(cards) {
  if (!dom.gpuCards) return;
  if (cards.length < 2) {
    dom.gpuCards.hidden = true;
    dom.gpuCards.replaceChildren();
    return;
  }
  dom.gpuCards.replaceChildren(...cards.map((c) => {
    const li = document.createElement("li");
    li.textContent = gpuCardLine(c);
    li.classList.toggle("hot", c.tempC !== null && c.tempC >= TEMP_WARN);
    li.classList.toggle("critical", c.tempC !== null && c.tempC >= TEMP_CRITICAL);
    return li;
  }));
  dom.gpuCards.hidden = false;
}

/** Paints the route pill. */
function applyLane(lane) {
  const value = String(lane).toLowerCase();
  const cloud = /cloud|remote|escalat/.test(value);
  const offline = value === "offline";
  dom.routePill.dataset.lane = offline ? "offline" : cloud ? "cloud" : "local";
  dom.routePill.textContent = String(lane).toUpperCase();
}

/** Paints the connection dot from a health report. */
function applyHealth(report) {
  if (!report || !Array.isArray(report.services)) return;
  // An optional service (the cloud escalation lane) counts only when it
  // answers - not running is normal with no cloud model set up. Same rule as
  // commands.rs summarise_health.
  const counted = report.services.filter((s) => s.online || !s.optional);
  const online = counted.filter((s) => s.online).length;
  dom.netDot.classList.toggle("online", online === counted.length);
  dom.netDot.classList.toggle("partial", online > 0 && online < counted.length);
  dom.netDot.title = report.summary || "Core connection";
  // The shape and the hue are for the eye. This is the same fact in words.
  const word = online === counted.length
    ? "all local services answered"
    : online > 0
      ? "some local services answered"
      : "no local service answered";
  dom.netDot.setAttribute("role", "img");
  dom.netDot.setAttribute("aria-label", `Connection: ${word}`);

  // The model row. `check_server_health` builds the Ollama entry from the
  // BACKEND's own /api/status `ollama` field, which is the reachability check
  // of the address the chat itself uses - so a lane on another port (the
  // owner's is 11436) is judged where it really is, and this row cannot
  // disagree with the answer the owner would get by asking.
  //
  // A report that never arrived leaves the row as it was: no report is not
  // evidence about the model, and this window has no business guessing.
  const ollama = report.services.find((s) => s.id === "ollama");
  if (ollama) {
    // `online` here is already the backend's field, so the rule for drawing
    // is the same one the HUD uses: only the PC saying "not running" draws it.
    const warn = laneWarning(ollama.online === false ? false : true);
    if (dom.model) dom.model.hidden = !warn.down;
    if (dom.modelText) dom.modelText.textContent = warn.words;
    if (dom.modelFix) dom.modelFix.textContent = warn.fix;
    dom.modelText?.setAttribute(
      "aria-label",
      warn.down ? `${warn.words} ${warn.fix}` : "",
    );
    // The lane row's two halves - the one action the owner decided it should
    // offer (2026-10-13) and what Atlas did about it by itself (2026-10-14)
    // - are drawn from ONE read of the PC's own `/api/model-lanes`, so this
    // window never invents a lane and a press it cannot honour is not drawn at
    // all. Read whether or not the row is down: "the model went down and
    // Atlas started it again" belongs to a lane that is UP, which is exactly
    // when this row has cleared.
    refreshLane();
  }

  const core = report.services.find((s) => s.id === "jarvis");
  if (core && !core.online) applyLane("offline");
}

/* ==========================================================================
   Approval gates
   ========================================================================== */

/**
 * One line describing what the agent wants to do.
 *
 * `detail` reaches here already parsed by the link module — an object when the
 * gate's JSON survived its 4000-character truncation, the raw string when it
 * did not.
 */
function approvalDetail(approval) {
  const detail = approval.detail;
  if (typeof detail === "string" && detail.trim()) {
    const words = detailWords(detail);
    if (words) return words.split("\n").join("; ").slice(0, 200);
    return detail.trim().split("\n")[0].slice(0, 200);
  }
  if (detail && typeof detail === "object") {
    for (const key of ["preview", "summary", "content", "command", "diff", "text"]) {
      const value = detail[key];
      if (typeof value === "string" && value.trim()) {
        return value.trim().split("\n")[0].slice(0, 200);
      }
    }
    return (detailWords(detail).split("\n").join("; ") || JSON.stringify(detail)).slice(0, 200);
  }
  if (approval.prompt.trim()) return approval.prompt.trim().split("\n")[0].slice(0, 200);
  return "No detail supplied.";
}

/* App lock and this window (apps security audit M3; the owner's decision,
 * 2026-09-25). The widget sits on the desktop outside the lock, where anyone
 * at the PC can read it. So while App lock is on its approval card shows only
 * the notice's short title - never `detail`, `prompt`, the rush quote or the
 * options, which can quote an email or a file - and its Approve opens the
 * Atlas bar, which asks Windows Hello before it shows, to approve there.
 * Deny stays here, as on the phone's widget: refusing never needs the lock.
 * Rust holds the same rule in `decide_approval`, so this is the courtesy and
 * that is the gate. */
const LOCKED_TITLE = "Atlas is waiting for your approval";
const LOCKED_DETAIL = "App lock is on, so what this is for is shown in the Atlas bar, not here.";
const LOCKED_APPROVE = "Approve in the Atlas bar";

/** Feasibility I110, "Slower Approve on risky cards": this widget clamps its
 * detail to two lines on purpose ("the full diff belongs in the spotlight,
 * this is a decision surface, not a reading one" - widget.css, `.appr-detail`).
 * A card whose reach or reversibility matters cannot honestly satisfy "the
 * whole card's text has been in view" on a surface that never shows the whole
 * text, so - like `locked` and `email` above - its Approve opens the Atlas
 * bar instead, where the full card and the actual delay-and-scroll gate live
 * (main.js, heavy-approve.js). The detail text itself is UNCHANGED here
 * (unlike `locked`, this is not about hiding anything) - only the button.
 *
 * `needsFullCard` (heavy-approve.js) decides which cards those are: anything
 * that leaves this PC, anything that cannot simply be undone, and anything the
 * backend did not classify at all (docs/DEEP-AUDITS-2026-10-05.md finding D1).
 * `isHeavy` alone missed the unclassified card - it keys on `notice.weight`,
 * which reads as `"normal"` when there is no notice, so a 320x44 strip could
 * approve a card nobody had read. The widget's own Approve label for this is
 * the locked one, because it is the same sentence: approve it in the bar. */
const SPOTLIGHT_APPROVE_TITLE =
  "This cannot be undone, leaves this PC, or was pushed up by outside text - " +
  "read it in full and approve it in the Atlas bar.";

/** The one line shown about a card while App lock is on. */
function lockedTitle(approval) {
  const title = approval && approval.notice && typeof approval.notice.title === "string"
    ? approval.notice.title.trim()
    : "";
  return title ? clip(title, 80) : LOCKED_TITLE;
}

/** App lock turned on or off (read at start, then `security-changed`). */
function applyAppLock(on) {
  const next = Boolean(on);
  if (next === state.appLock) return;
  state.appLock = next;
  // Repaint the card on screen under the new rule. Same id, so nothing is
  // announced again and a half-typed note is kept.
  if (state.approval) openApproval(state.approval);
  syncTaskControls();
}

/** Whether App lock is on. Fails closed: a read that fails is treated as on,
 *  which only means Approve opens the Atlas bar. */
async function readAppLock() {
  try {
    return (await invokeStrict("get_app_lock")) !== false;
  } catch (error) {
    console.error("[widget] could not read whether App lock is on:", error);
    return true;
  }
}

/** Approve while App lock is on, or on an email/tidy/heavy card: open the card
 *  in the Atlas bar. That surface is deliberate - the bar is where
 *  `heavy-approve.js`'s delay-and-scroll gate lives, so this redirect must not
 *  be pointed at a window that approves at once. No target is sent, and the
 *  command treats that as the bar (see `commands::card_open_target`). (The
 *  function keeps its old name; `open_approval_in_quickbar` does too - the
 *  command name is what `permissions/surfaces.toml` grants.) */
async function approveInBar() {
  flash("Opening the Atlas bar - approve it there.");
  try {
    await invokeStrict("open_approval_in_quickbar");
  } catch (error) {
    flash(`${String((error && error.message) || error)} - nothing was decided.`, "bad");
  }
}

/**
 * Renders the gate.
 *
 * Driven by the queue the backend read, never by anything this window worked
 * out for itself: one list, one moment, three surfaces showing the same thing.
 */
function openApproval(approval) {
  // A different gate releases the "already answered" latch. Deliberately not
  // released in `closeApproval`: `decide_approval` does not re-read the queue,
  // so between answering and the server's next event the same card can be
  // reopened, and clearing on close would disarm the latch exactly then.
  if (state.decided && state.decided !== approval.id) state.decided = null;
  // The gate no longer claims `alertdialog`, so it announces itself — with the
  // risk line, which is the part that changes the decision.
  const locked = state.appLock;
  if (!state.approval || state.approval.id !== approval.id) {
    announce(
      `${CARD_KICKER}: ${locked ? lockedTitle(approval) : cardTitle(approval)}. ${widgetRiskWords(approval, locked)}.`,
      "assertive"
    );
  }
  const fresh = !state.approval || state.approval.id !== approval.id;
  state.approval = approval;
  // The card's own deadline state at the paint, so the clock only has to
  // notice the moment it CHANGES (2026-10-28).
  state.expiredCard = cardHasExpired(approval.expiresAt);
  // This is the paint: the card a press on Approve or Deny now belongs to.
  // Recorded here, not read back at click time, so a swap under the owner's
  // finger cannot move the decision to a card they never saw.
  state.cards.paint(approval.id);
  // An email is approved in the Atlas bar, lock or not: this card shows
  // one line, and an email's card is its recipients, subject and every word
  // (the owner's decision of 2026-09-25). Rust refuses an email's Approve
  // from this window too (commands.rs, `waiting_email`).
  const email = isEmailCard(approval);
  // Feasibility I110 + DEEP-AUDITS finding D1: see SPOTLIGHT_APPROVE_TITLE's
  // own comment above for why a card whose reach or reversibility matters
  // redirects rather than trying to gate on scroll in a 2-line-clamped view.
  // `locked` and `email` already redirect for their own reasons, and take
  // priority when more than one applies (App lock hides the words a full card
  // would otherwise still show).
  const needsFull = !locked && !email && needsFullCard(approval);
  // The PC's own words for it (card-words.js), never the code name.
  dom.apprAction.textContent = locked ? lockedTitle(approval) : cardTitle(approval);
  // textContent, never innerHTML: this string comes from a model.
  dom.apprDetail.textContent = locked ? LOCKED_DETAIL
    : email ? emailDetail(approval) : approvalDetail(approval);
  dom.btnApprYes.textContent = locked || needsFull ? LOCKED_APPROVE : email ? EMAIL_APPROVE : "Approve";
  dom.btnApprYes.title = locked
    ? "App lock is on: opens the Atlas bar, which asks Windows Hello, to approve there"
    : email ? "Opens the Atlas bar on this email, to read all of it and approve there"
    : needsFull ? SPOTLIGHT_APPROVE_TITLE : "";
  // A note changes the plan, so it waits for the unlocked Atlas bar too.
  const noteRow = dom.apprNoteInput.closest(".appr-note-row");
  if (noteRow) noteRow.hidden = locked;
  dom.apprRisk.textContent = widgetRiskWords(approval, locked);
  dom.apprRisk.dataset.reversible = approval.risk ? approval.risk.reversible : "no";
  dom.apprRisk.dataset.level = approval.rating ? approval.rating.level : "";

  // Why this is being asked at all. `text` already carries its own "(4th time
  // today)" when the source has tripped this repeatedly; nothing here counts.
  // Both strings are hostile text by definition and go in as textContent.
  // Not while App lock is on: the quote is outside text, word for word.
  const raised = locked ? null : approval.raised;
  dom.apprRaised.hidden = !raised;
  dom.apprRaisedChip.textContent = raised ? raised.text : "";
  dom.apprRaisedQuote.textContent = raised && raised.quote ? `“${raised.quote}”` : "";
  dom.apprRaisedQuote.hidden = !(raised && raised.quote);
  renderOptions(approval);
  // ONLY on a different card - `fresh` is already computed above. The old
  // comment here said this was "safe unconditionally" and it was not:
  // openApproval() runs again for the SAME gate on every queue re-read, and
  // each one deleted whatever was half-typed in the note, with no undo. A
  // genuinely new card arrives with the field already empty - closeApproval()
  // clears it.
  if (fresh) dom.apprNoteInput.value = "";
  dom.apprCard.hidden = false;
  applyFaceVisibility();
  syncApprovalButtons();
  // A gate is the one thing worth opening the widget for on its own — but only
  // when it is a new one, or re-reading the queue would keep re-expanding a
  // widget the user had just collapsed.
  if (fresh && !state.expanded) toggleExpand();
  else syncSize();
}

/**
 * Renders a plan's options — docs/AUTONOMY-PROPOSALS.md §3a.
 *
 * Zero or one option: `.appr-options` stays empty and hidden, and the
 * static Approve button (below) is the only way to approve — the exact
 * behaviour this card had before options existed at all. Two or more:
 * the static Approve button is hidden (Deny is not — denying never needs
 * to say which option) and one button per option appears instead.
 *
 * Those per-option buttons are rendered **disabled**, for the same reason
 * and the same way `main.js`'s copy of this function is - see its comment.
 * Short version: `decide_approval` in Rust never receives `option_id` at
 * all (docs/JARVIS-API.md §8), so before this fix every option button sent
 * the identical `/api/approve` request with nothing saying which plan was
 * meant. jarvis-client's `needsChoice` (`ApiModels.kt`) took the same way
 * out first.
 */
function renderOptions(approval) {
  // No options while App lock is on: their labels are the plan's own words,
  // and the one button then opens the Atlas bar, which shows them.
  const options = !state.appLock && Array.isArray(approval.options) ? approval.options : [];
  dom.apprOptions.replaceChildren();
  const multiple = options.length > 1;
  dom.apprOptions.hidden = !multiple;
  dom.btnApprYes.hidden = multiple;
  dom.apprOptionsWhy.hidden = !multiple;
  dom.apprOptionsWhy.textContent = multiple
    ? `Atlas offered ${options.length} ways to do this. The desktop can't yet tell it which one you picked, so approving is off here. Deny still works.`
    : "";
  if (!multiple) return;
  for (const option of options) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "appr-option";
    btn.dataset.optionId = option.id;
    btn.disabled = true;
    btn.title = "Approving one option is not possible from the desktop yet. Deny still works.";
    const label = document.createElement("span");
    label.className = "opt-label";
    label.textContent = option.label; // textContent: model-authored text.
    btn.append(label);
    if (option.summary) {
      const summary = document.createElement("span");
      summary.className = "opt-summary";
      summary.textContent = option.summary;
      btn.append(summary);
    }
    dom.apprOptions.append(btn);
  }
}

function closeApproval() {
  state.approval = null;
  // No card on screen: nothing a press could be about, and a pin left behind
  // here would be spent by the next card's buttons.
  state.cards.clear();
  dom.apprCard.hidden = true;
  dom.apprOptions.replaceChildren();
  dom.apprOptions.hidden = true;
  dom.apprOptionsWhy.hidden = true;
  dom.apprCount.hidden = true;
  dom.btnApprYes.hidden = false;
  // Both buttons come back for the NEXT card, however the last one ended (see
  // main.js's twin): an expired card hides them, and that must not carry over.
  dom.btnApprNo.hidden = false;
  dom.apprNoteInput.value = "";
  applyFaceVisibility();
  syncSize();
}

/**
 * Enables the buttons from the link state.
 *
 * Rule 4 blocks ACTING on a stale stream, and answering a queue that cannot be
 * confirmed is how the same thing gets approved twice from two surfaces - so a
 * stale stream greys Approve. It never greys Deny (2026-10-17), the same fix
 * as the bar's: "refusing is never held, approving can be". App lock is
 * untouched: under it Deny opens the locked app, which is deliberate.
 */
function syncApprovalButtons() {
  // `deciding`, not `busy`: `busy` is the capture box's flag (see its own
  // note), so the old `stale || busy` left Approve and Deny live-looking while
  // a decision was on its way - a second click silently swallowed by the
  // latch - and greyed them for no reason while a note was being filed. The
  // quickbar has always used `stale || deciding`.
  const link = currentLink();
  const blocked = link.stale || state.deciding;
  // AN EXPIRED CARD SHOWS NO BUTTONS (2026-10-28) - the same rule as the
  // quickbar's, and the one the phone has followed since DEF-010: the gate has
  // refused the card by itself at the deadline, so a live Approve (or Deny)
  // offers a decision nothing will take. See `main.js`'s twin for the full
  // reasoning; the rule itself is `cardHasExpired` in jarvis-link.js, so the
  // two windows cannot answer it differently.
  const expiredCard = Boolean(state.approval && cardHasExpired(state.approval.expiresAt));
  const multiple = Boolean(
    !state.appLock && state.approval && Array.isArray(state.approval.options)
      && state.approval.options.length > 1
  );
  dom.btnApprYes.hidden = multiple || expiredCard;
  dom.btnApprNo.hidden = expiredCard;
  // A cut-off request cannot be approved - see the quickbar's twin.
  dom.btnApprYes.disabled = blocked || Boolean(state.approval && state.approval.cutOff);
  // Deny is held by one thing only: a decision already on its way. Never by
  // the stale stream.
  dom.btnApprNo.disabled = state.deciding;
  paintApprovalClock();
  // And say why, on the card. Two grey buttons and nothing else was all the
  // widget showed while the queue could not be confirmed. Deny stays live, so
  // the line names the direction that is waiting.
  const why = link.stale
    ? `${linkWords(link).short} — the approval queue cannot be confirmed, so approving waits until it reconnects. Deny still works.`
    : state.deciding
      ? "That decision is on its way."
      : "";
  dom.apprWhy.hidden = !why;
  dom.apprWhy.textContent = why;
  dom.apprWhy.dataset.tone = link.stale ? "bad" : "";
  // Not `= blocked`: `renderOptions` leaves these permanently disabled (see
  // its own comment), and `= blocked` would re-enable them once the stream
  // stopped being stale.
  if (blocked) for (const opt of dom.apprOptions.children) opt.disabled = true;
  // The note is a separate action from deciding (see `state.noteBusy`'s own
  // comment) but it still needs the stream live to mean anything, and it
  // still needs to stop once a decision on THIS card is in flight or has
  // already landed — sending a note for a plan already being decided would
  // arrive after the fact.
  const noteBlocked = blocked || state.noteBusy || state.deciding || expiredCard
    || (state.approval && state.decided === state.approval.id);
  dom.apprNoteInput.disabled = noteBlocked;
  dom.btnApprNoteSend.disabled = noteBlocked;
  // A card opened, closed or was replaced: the risk line is about to change,
  // so wake its clock now instead of waiting out a slow beat.
  nudgeApprovalClock();
}

/** The widget's one risk line: the PC's rating, else the risk sentence.
 *  Under App lock only the level, since the reasons can tell what it says. */
function widgetRiskWords(approval, locked) {
  const rating = approval.rating;
  if (!rating) return riskLine(approval.risk);
  if (locked) return `${SHAPES[rating.level]} ${rating.label}`;
  return `${SHAPES[rating.level]} ${ratingLine(rating, null)}`;
}

/**
 * The risk line, plus how long the card has left or why Approve is off for a
 * request that was cut off. Re-painted by the ticker below, and only this line.
 */
function paintApprovalClock() {
  const approval = state.approval;
  if (!approval) return;
  const parts = [widgetRiskWords(approval, state.appLock)];
  if (approval.cutOff) {
    parts.push("Cut off before it reached this card, so it cannot be approved here - deny it and ask Atlas for a shorter plan.");
  }
  const clock = expiryWords(approval.expiresAt);
  if (clock) parts.push(clock);
  const text = parts.join(" · ");
  if (dom.apprRisk.textContent !== text) dom.apprRisk.textContent = text;
}

/**
 * What the shown line is worth waiting for, in ms (2026-10-08 cohesion audit,
 * finding 2).
 *
 * This used to be a flat `setInterval(..., 1000)`: 3,600 wake-ups an hour for
 * a widget that is usually showing a face with no card at all, whether or not
 * its window was on screen. Measured at 61 runs a simulated minute by
 * `tests/timers.mjs`.
 *
 * The widget's line only has the shared countdown words ("14m 59s left", the
 * 2026-10-30 wording every desktop surface prints) - no heavy-approve
 * countdown here - the widget cannot approve a heavy card at all, see
 * `decide`), so the wait is a second exactly while that clock is on screen and
 * a minute when it is not. `clock-timer.js` adds the align step.
 */
function clockWaitMs() {
  if (!state.approval || dom.apprCard.hidden) return IDLE_MS;
  return state.approval.expiresAt ? 1000 : IDLE_MS;
}

const approvalClock = clockTimer(() => {
  if (!state.approval || dom.apprCard.hidden) return;
  // ONE state change, at the deadline: the two buttons go and the risk line
  // starts saying the shared "Timed out" sentence (2026-10-28).
  const expiredNow = cardHasExpired(state.approval.expiresAt);
  if (expiredNow !== state.expiredCard) {
    state.expiredCard = expiredNow;
    syncApprovalButtons();
    return;
  }
  paintApprovalClock();
}, { delay: clockWaitMs, name: "widget" });
approvalClock.wake();

/**
 * The card opened, closed or was replaced: the risk line is about to change,
 * so the clock re-arms now rather than on its next wake - which may be the
 * idle minute away (2026-10-08 cohesion audit, finding 2). Called from
 * `syncApprovalButtons`, the one place this window repaints a card from.
 */
function nudgeApprovalClock() {
  approvalClock.wake();
}

async function decide(approved, optionId = null) {
  if (state.deciding) return;
  // Which card this decision is for: the one that was ON SCREEN when the
  // buttons were pressed, looked up in the queue that is live now
  // (approval-target.js). Reading `state.approval` here is how the widget
  // approved the wrong card - between the press and the click, a queue re-read
  // repaints whatever slid into slot 0, and the click decided that instead
  // (docs/DEEP-AUDITS-2026-10-05.md §5, finding 1). `syncApprovalButtons` is
  // no help: it greys Approve for a stale stream (Deny stays live since
  // 2026-10-17) and both buttons for a decision already in flight, which is a
  // different thing from a swapped card.
  const target = state.cards.resolve(currentQueue());
  // The pin is spent either way: a refused decision must not leave it behind
  // for the next click to use.
  state.cards.forgetPress();
  if (!target.card) {
    // Refuse, with a sentence - never silently send it for the card that
    // replaced the one the owner pressed. A click on a widget with nothing
    // waiting stays quiet: there was no card to lose.
    if (target.gone) flash(GONE_LINE, "bad", GONE_DETAIL);
    return;
  }
  const approval = target.card;
  // An expired card is not decidable any more - neither direction (2026-10-28,
  // the rule the phone has had since DEF-010). The gate has refused the card by
  // itself, so a press here could only earn a 409. The buttons are already
  // hidden for it (`syncApprovalButtons`); this is the same rule at the click,
  // because a hidden button is not a guarantee and the card can expire between
  // the paint and the press.
  if (cardHasExpired(target.card.expiresAt)) {
    flash(CARD_TIMED_OUT, "bad");
    return;
  }
  // App lock on: this window approves nothing (see `applyAppLock`). Nor,
  // lock or not, an email: all of it is read in the Atlas bar first. Nor a
  // card whose reach or reversibility matters, or that the backend never
  // classified (heavy-approve.js `needsFullCard`, DEEP-AUDITS finding D1):
  // the whole card cannot honestly be said to have been "in view" on a surface
  // that clamps it to two lines. The card on screen says the same thing - its
  // label is LOCKED_APPROVE and its title SPOTLIGHT_APPROVE_TITLE.
  if (approved && (state.appLock || isEmailCard(approval) || needsFullCard(approval))) {
    await approveInBar();
    return;
  }
  // The id latch the spotlight has and this window did not. `deciding` is
  // released in `finally`, but the card only closes when the backend
  // broadcasts the resolution — so between those two moments a second click
  // sent a SECOND, contradictory decision for the same action. Only the
  // server's 409 stood between that and a real double-decide.
  if (state.decided === approval.id) return;
  state.decided = approval.id;
  // `deciding`, not the shared `busy`. One flag served both this and the note
  // field, so filing a note — which runs a whole chat turn and takes seconds —
  // made Approve and Deny into live-looking no-ops with no feedback, and an
  // in-flight decision silently swallowed Enter in the capture field.
  state.deciding = true;
  syncApprovalButtons();
  // The same words the quickbar uses, so the grey buttons have a reason.
  flash(approved ? "Approving…" : "Denying…");

  try {
    await decideOnBackend(approval.id, approved, optionId);
    // The backend broadcasts approval-resolved, which closes the card.
    flash(approved ? "Approved." : "Denied.", approved ? "ok" : null);
  } catch (error) {
    const message = String((error && error.message) || error);
    // 409 means the id is unknown, already decided, or - since cards stopped
    // expiring (2026-10-28) - the request that raised it has finished waiting.
    // Someone answered it, or the asker is gone; neither is an error to shout
    // about, and "Already handled elsewhere" was untrue for the second.
    const said = goneWords(message);
    const handled = said ? said.gone : /409|already/i.test(message);
    // Release the latch ONLY here, and only when the decision genuinely did
    // not land. A 409 means it was answered somewhere else, so the latch
    // stays. Releasing in `finally` instead would release it on SUCCESS too,
    // which is the whole thing the latch exists to prevent.
    if (!handled) state.decided = null;
    flash(said ? said.words : handled ? "That card is not waiting any more — it was answered, or the request that asked has finished."
      : /^Nothing was approved\./.test(message) ? message : `${message} — nothing was decided.`,
          handled ? null : "bad");
  } finally {
    state.deciding = false;
    syncApprovalButtons();
  }
}

/* ==========================================================================
   Quick capture
   ========================================================================== */

function setCaptureTarget(target) {
  state.captureTarget = target;
  dom.captureTarget.dataset.target = target;
  dom.captureTarget.textContent = (TARGETS[target] || TARGETS.logseq).name;
  const where = {
    logseq: "the Logseq journal",
    joplin: "Joplin",
    obsidian: "today's Obsidian daily note",
  }[target] || targetName(target);
  const more = readyTargets().length > 1;
  dom.captureTarget.title = `Filing to ${where}${more ? " — click to switch" : ""}`;
  dom.captureTarget.setAttribute("aria-label",
    `Capture target: ${where}.${more ? " Activate to switch to the next note app." : ""}`);
}

/** The note apps the PC said are set up - empty while that is not known. */
function readyTargets() {
  return state.noteTargets.known ? state.noteTargets.targets : [];
}

/**
 * Shows a button and a capture target only for a note app the PC is set up
 * for. None set up, or the PC could not be asked: no capture field, and one
 * line saying which.
 */
function syncNoteTargets() {
  const ready = readyTargets();
  dom.btnLog.hidden = !ready.includes("logseq");
  dom.btnJoplin.hidden = !ready.includes("joplin");
  dom.btnObs.hidden = !ready.includes("obsidian");
  dom.captureRow.hidden = ready.length === 0;
  dom.noteTargetsLine.hidden = ready.length > 0;
  if (!ready.length) dom.noteTargetsLine.textContent = noTargetsLine(state.noteTargets);
  if (ready.length) {
    setCaptureTarget(ready.includes(state.captureTarget) ? state.captureTarget : ready[0]);
  }
}

async function refreshNoteTargets() {
  state.noteTargets = await loadTargets(invokeStrict);
  syncNoteTargets();
}

let flashTimer = null;

/** Shortens a sentence for a 320px window without cutting mid-word. */
function clip(text, max) {
  const t = String(text).trim();
  if (t.length <= max) return t;
  const cut = t.slice(0, max);
  const space = cut.lastIndexOf(" ");
  return `${(space > max * 0.6 ? cut.slice(0, space) : cut).trimEnd()}…`;
}

/**
 * Shows a transient one-line status under the capture field.
 *
 * `title` is for the sentence that does not fit in 320px but that the reader
 * needs when the short version could be misread — "sent" versus "filed", for
 * one.
 */
function flash(message, tone, title) {
  // `#widget-flash` is hidden when it is written and revealed afterwards,
  // which is the pattern that reliably says nothing. The shared region is
  // always present, so this is the half that actually speaks.
  announce(message);
  dom.flash.textContent = message;
  if (title) dom.flash.title = title;
  else dom.flash.removeAttribute("title");
  if (tone) dom.flash.dataset.tone = tone;
  else delete dom.flash.dataset.tone;
  dom.flash.hidden = false;
  syncSize();

  if (flashTimer !== null) clearTimeout(flashTimer);
  flashTimer = setTimeout(() => {
    dom.flash.hidden = true;
    flashTimer = null;
    syncSize();
  }, 2600);
}

async function sendCapture() {
  const text = dom.captureInput.value.trim();
  if (!text || state.busy) return;

  state.busy = true;
  dom.captureInput.disabled = true;
  dom.btnCaptureSend.disabled = true;
  flash("Filing…");

  try {
    // The PC's own answer, not a model's account (note-capture.js): "Filed"
    // only once the backend has written the note and read it back. This used
    // to ask a model to call a tool that did not exist and could only say
    // "Sent". While an approval card waits, the field is free again - the
    // result arrives in the flash when the card is answered.
    const target = state.captureTarget;
    let first = true;
    await fileNote(invokeStrict, target, text, (said) => {
      if (first) {
        dom.captureInput.value = "";
        first = false;
        state.busy = false;
        dom.captureInput.disabled = false;
        dom.btnCaptureSend.disabled = false;
      }
      flash(clip(said.text, 90), said.tone, said.text);
    });
  } catch (error) {
    flash(String((error && error.message) || error), "bad");
  } finally {
    state.busy = false;
    dom.captureInput.disabled = false;
    dom.btnCaptureSend.disabled = false;
    dom.captureInput.focus();
  }
}

/**
 * Sends a note before the first decision on the open card —
 * docs/AUTONOMY-PROPOSALS.md §3b. Approves nothing: the expected result is
 * a NEW proposal for the same id, arriving the normal way through the
 * queue, which `onQueue` below already repaints from — this function does
 * not apply anything itself, only sends the text and reports whether it
 * landed.
 */
async function sendNote() {
  const note = dom.apprNoteInput.value.trim();
  if (!note || !state.approval || state.noteBusy) return;
  const id = state.approval.id;

  state.noteBusy = true;
  syncApprovalButtons();
  flash("Sending your note…");

  try {
    await amendOnBackend(id, note);
    dom.apprNoteInput.value = "";
    // task-control.patch keeps the note WITH the card; it does not re-plan
    // on its own. The model reads it together with the owner's answer.
    flash("Note kept with this card.", "ok", "Nothing was approved or denied, and the card is unchanged. Atlas reads your note together with your answer - to have it plan differently, deny the card.");
  } catch (error) {
    flash(String((error && error.message) || error), "bad");
  } finally {
    state.noteBusy = false;
    syncApprovalButtons();
  }
}

/* ==========================================================================
   Task controls - pause, stop, and inject-while-running
   docs/AUTONOMY-PROPOSALS.md §3d
   ========================================================================== */

/**
 * Enables/disables the buttons and picks Pause vs. Resume.
 *
 * The swap answers only to `state.taskActivity`, which is set in exactly one
 * place — the `onLink` handler below, reading the server's own broadcast —
 * never by a click here. A click can fail silently, reach a backend that
 * has not implemented pausing at all, or race a resolution that already
 * happened; the one thing this window can trust is what the server itself
 * last said it was doing, the same rule `approval-resolved` already uses to
 * decide when a gate is actually closed rather than just answered.
 */
function syncTaskControls() {
  const paused = state.taskActivity === "paused";
  dom.btnTaskPause.hidden = paused;
  dom.btnTaskResume.hidden = !paused;
  dom.btnTaskPause.disabled = state.taskActionBusy;
  dom.btnTaskResume.disabled = state.taskActionBusy;
  dom.btnTaskStop.disabled = state.taskActionBusy;
  dom.taskNoteInput.disabled = state.taskNoteBusy;
  dom.btnTaskNoteSend.disabled = state.taskNoteBusy;
  // App lock covers task notes too (the owner's decision of 2026-09-26),
  // like the card's note: a note steers what Atlas does next, so it waits
  // for the unlocked Atlas bar. Rust refuses it from this window as well.
  const taskNoteRow = dom.taskNoteInput.closest(".task-note-row");
  if (taskNoteRow) taskNoteRow.hidden = state.appLock;
}

/**
 * Sends a pause, resume, or stop request for whatever Atlas is running
 * right now, through `backend/task-control.patch`'s routes. A rejected
 * invoke (no route on this backend, nothing running, a stale link for
 * Resume) surfaces its real error rather than pretending the task's state
 * changed.
 *
 * Deliberately does not touch `state.taskActivity` on success. An invoke
 * that resolves only means the IPC round trip completed, not that Atlas
 * paused, resumed, or stopped anything - the button swap has to wait for
 * the server's own next `activity` report, or it is a guess wearing the
 * shape of a fact.
 */
async function sendTaskAction(kind) {
  if (state.taskActionBusy) return;
  state.taskActionBusy = true;
  syncTaskControls();

  try {
    if (kind === "pause") {
      await pauseTask();
      flash("Pause requested — sent.", "ok",
        "Atlas was asked to pause. This button will only say Resume once " +
          "Atlas itself reports it has actually paused.");
    } else if (kind === "resume") {
      await resumeTask();
      // Resume only ASKS (task-control.patch): the server raises an
      // approval card listing the steps left, and nothing runs until that
      // card is approved. Saying "resumed" here would be untrue.
      flash("Resume asks first — see the card.", "ok",
        "Resume sent. Nothing runs yet: Atlas shows an approval card listing the steps that are left, and continues only if you approve it.");
    } else {
      await stopTask();
      flash("Stop sent.", "ok",
        "Stop sent. Atlas stops before its next step; steps already done stay done. The buttons change when Atlas reports it has stopped.");
    }
  } catch (error) {
    flash(String((error && error.message) || error), "bad");
  } finally {
    state.taskActionBusy = false;
    syncTaskControls();
  }
}

/**
 * Sends a note that applies to what the running task does next - it never
 * touches whatever step is already in flight, same rule as `sendNote()`
 * above for an approval that has not been decided yet.
 */
async function sendTaskNote() {
  const note = dom.taskNoteInput.value.trim();
  if (!note || state.taskNoteBusy || state.appLock) return;

  state.taskNoteBusy = true;
  syncTaskControls();
  flash("Sending your note…");

  try {
    await injectTaskNote(note);
    dom.taskNoteInput.value = "";
    flash(
      "Sent — applies to what Atlas does next.",
      "ok",
      "Atlas reads it when the current step finishes. It changes no step " +
        "you already approved."
    );
  } catch (error) {
    flash(String((error && error.message) || error), "bad");
  } finally {
    state.taskNoteBusy = false;
    syncTaskControls();
  }
}

/* ==========================================================================
   Events
   ========================================================================== */

dom.btnToggle.addEventListener("click", toggleExpand);
dom.btnPin.addEventListener("click", () => setPinned(!state.alwaysOnTop));

// The gear on the bar: the same navigation-only door to the Settings window
// the offline card's fix buttons use (plain_errors.rs `open_fix_place`). The
// widget was granted `open-fix-place` at the same time this button was added
// (2026-10-10) - before that, this window's calls to that command were refused
// at the ACL, so its offline card's buttons did nothing.
if (dom.btnSettings) {
  dom.btnSettings.addEventListener("click", () => {
    invoke("open_fix_place", { place: "settings" });
  });
}

dom.btnLog.addEventListener("click", () => invoke("prefill_quickbar", { target: "logseq" }));
dom.btnJoplin.addEventListener("click", () => invoke("prefill_quickbar", { target: "joplin" }));
dom.btnObs.addEventListener("click", () => invoke("prefill_quickbar", { target: "obsidian" }));

dom.btnApprYes.addEventListener("click", () => decide(true));
dom.btnApprNo.addEventListener("click", () => decide(false));
for (const btn of [dom.btnApprYes, dom.btnApprNo]) {
  // The press is where a decision's card is fixed. A queue re-read between the
  // press and the click used to repaint the card under the owner's finger, and
  // the click approved whatever had slid into slot 0 - a card they had never
  // read. Capturing the painted id HERE, before any of that can happen, is what
  // keeps the decision on the card that was on screen.
  btn.addEventListener("pointerdown", () => state.cards.press());
  // Enter and Space press the focused button and fire a click, exactly as a
  // pointer does - and the keyboard press is made on the card on screen too.
  btn.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") state.cards.press();
  });
  // A press that is cancelled, or dragged off into something else, never
  // becomes a click: the pin must not survive to be spent by the next one.
  btn.addEventListener("pointercancel", () => state.cards.forgetPress());
}
dom.btnApprNoteSend.addEventListener("click", sendNote);
dom.apprNoteInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    sendNote();
  }
});

dom.btnTaskPause.addEventListener("click", () => sendTaskAction("pause"));
dom.btnTaskResume.addEventListener("click", () => sendTaskAction("resume"));
dom.btnTaskStop.addEventListener("click", () => sendTaskAction("stop"));
dom.btnTaskNoteSend.addEventListener("click", sendTaskNote);
dom.taskNoteInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    sendTaskNote();
  }
});

dom.captureTarget.addEventListener("click", () => {
  // The next note app that is set up, round and round.
  const ready = readyTargets();
  if (ready.length < 2) return;
  setCaptureTarget(ready[(ready.indexOf(state.captureTarget) + 1) % ready.length]);
});
dom.btnCaptureSend.addEventListener("click", sendCapture);
dom.offlineRetry.addEventListener("click", async () => {
  dom.offlineText.textContent = "Reconnecting…";
  await invoke("refresh_link");
});
dom.captureInput.addEventListener("keydown", (event) => {
  if (event.key === "Enter") {
    event.preventDefault();
    sendCapture();
  } else if (event.key === "Escape") {
    event.preventDefault();
    dom.captureInput.value = "";
    dom.captureInput.blur();
  }
});

/**
 * The keyboard's way in and out.
 *
 * The widget is `focus: false` and `skipTaskbar: true`: it is not in the
 * Alt+Tab order and nothing used to give it the keyboard, so every control in
 * it — including an approval gate — was mouse-only. `toggle_widget` now focuses
 * it on show, which makes Alt+Shift+W the way in; this is the way out, and the
 * two shortcuts for the things that are otherwise a hunt through eight
 * unlabelled icon buttons.
 */
function isTextEntry(el) {
  return Boolean(el && el.closest && el.closest("input, textarea, select, [contenteditable]"));
}

window.addEventListener("keydown", (event) => {
  // The capture field owns its own Escape (clear, then blur), so a person
  // mid-note is not thrown out of the window by the key that means "undo the
  // last thing I typed".
  if (event.target === dom.captureInput) return;
  if (event.altKey || event.ctrlKey || event.metaKey) return;
  // Typing in a note box, or choosing in a list, is typing: "e" and "n" are
  // letters there, not shortcuts. Escape leaves the box and keeps the widget,
  // so a half-typed note is never lost with the window.
  if (isTextEntry(event.target)) {
    if (event.key === "Escape") {
      event.preventDefault();
      event.target.blur();
    }
    return;
  }

  if (event.key === "Escape") {
    event.preventDefault();
    invoke("hide_widget");
    return;
  }
  // A gate is never one keystroke away. Approve and Deny stay where they are,
  // reachable by Tab like everything else, because a hotkey that answers a
  // gate is a hotkey that answers it by accident.
  if (event.key.toLowerCase() === "e") {
    event.preventDefault();
    toggleExpand();
  } else if (event.key.toLowerCase() === "n") {
    event.preventDefault();
    if (!state.expanded) toggleExpand();
    dom.captureInput.focus();
  }
});

// Persist the position once the drag ends rather than on every mouse move.
window.addEventListener("mouseup", () => invoke("save_widget_position", {}));

listen("desktop-telemetry", (event) => applyTelemetry(event.payload));
listen("health-report", (event) => applyHealth(event.payload));
// `approval-requested` is gone: it was the quickbar telling this window what
// it had found in a chat chunk, which made two surfaces the authority on the
// same queue. The queue below is read once, by Rust, from /api/pending.
listen("approval-resolved", (event) => {
  // Check the id. This used to close unconditionally, so resolving one gate
  // hid a different one that was still pending - and the queue re-read that
  // followed then force-expanded a widget the user may have collapsed.
  const resolved = event.payload;
  if (!state.approval) return;
  if (resolved && resolved.id && String(resolved.id) !== state.approval.id) return;
  closeApproval();
});

/* ==========================================================================
   Boot
   ========================================================================== */

(async () => {
  setCaptureTarget("logseq");
  syncNoteTargets();
  refreshNoteTargets();
  // Asked again each time the widget is focused, so an app set up since shows.
  window.addEventListener("focus", () => refreshNoteTargets());
  syncTaskControls();

  // App lock first, so a card already waiting is never drawn in full.
  applyAppLock(await readAppLock());
  listen("security-changed", (event) => {
    applyAppLock(event.payload && event.payload.appLock);
    // Rust decides again whether the widget's private words come back.
    loadBoard();
    loadHabitStrip();
  });
  // Habit names are private words too: read them again now, not at the next
  // minute's tick.
  listen("private-hidden", () => {
    loadBoard();
    loadHabitStrip();
  });
  board.id = boardChoice();

  // Restore the mode the user left the widget in.
  const prefs = await invoke("get_widget_prefs");
  applyExpanded(Boolean(prefs && prefs.expanded));
  await setPinned(prefs ? Boolean(prefs.alwaysOnTop) : true);

  // One stream, owned by Rust, fanned out to all three surfaces.
  followTheme();
  // The widget measures itself and asks Rust to match, so a zoom step has to
  // re-measure or the frame keeps the old height around the new text.
  followZoom(() => syncSize());
startLink();

  // Focus session: read once now, again on every `focus` event and when the
  // link comes back; counted down here once a second in between.
  onEvent((frame) => {
    if (frame && frame.kind === "focus") loadFocus();
    // "Your widget": a timer, reminder or focus change may be on it.
    if (frame && board.id && (frame.kind === "focus" || frame.kind === "schedule")) loadBoard();
  });
  loadFocus();
  loadHabitStrip();
  setInterval(loadHabitStrip, 60000);

  onLink((link) => {
    // A held-open event stream is a stronger liveness signal than a probe that
    // succeeded a moment ago, so the lane pill follows it directly.
    if (!link.connected) applyLane("offline");

    // Offline used to be reported and never acted on: the dot went red, the
    // pill said OFFLINE, and there was nothing anywhere in this window to do
    // about it. And connected-but-stale showed nothing at all, while Approve
    // and Deny quietly went grey. Both now say what is wrong, in the same
    // words every window uses (linkWords), red for offline, amber for stale.
    const words = linkWords(link);
    dom.offline.hidden = words.canAct;
    if (!words.canAct) {
      dom.offlineText.textContent = clip(words.text, 110);
      dom.offlineText.title = link.error || "";
      dom.offline.dataset.tone = words.tone;
    }
    postFace();

    // Live progress — docs/AUTONOMY-PROPOSALS.md §3c. Only shown while
    // something is actually reported in progress; offline already has its
    // own row above, and an idle Atlas has nothing to narrate.
    const working = link.connected && link.activity === "working";
    const detail = working ? link.activityDetail : "";
    dom.widgetProgress.hidden = !detail;
    if (detail) dom.widgetProgress.textContent = detail;

    // Pause/stop/inject — docs/AUTONOMY-PROPOSALS.md §3d. `activity` is the
    // one field this window trusts for whether a task is live at all, and
    // "paused" counts as live: a paused task still has a card worth showing
    // controls on, per §3d ("`not_run` steps stay live rather than closed
    // out"). Anything else - idle, disconnected, or a value neither client
    // nor server has defined - means there is nothing to pause, stop, or
    // note, and a stale Resume from a task that already ended cannot carry
    // over into whatever runs next.
    state.taskActivity = link.connected ? link.activity : "idle";
    dom.taskControls.hidden = state.taskActivity !== "working" && state.taskActivity !== "paused";
    syncTaskControls();

    syncApprovalButtons();
    syncFocusButtons();
    if (link.connected) loadHabitStrip(); else paintHabitStrip();
    syncScreenPolling(link);
    syncBoardButtons();
    if (link.connected && !focus.readOnce) loadFocus();
    syncSize();
  });

  onQueue((queue) => {
    const open = queue.items[0] || null;
    if (open) openApproval(open);
    else if (state.approval) closeApproval();
    // "1 of 3", the quickbar's wording. A number only - nothing here acts on
    // more than the one card on screen.
    const total = queue.items.length;
    dom.apprCount.hidden = !open || total < 2;
    dom.apprCount.textContent = open && total > 1 ? `1 of ${total}` : "";
    postFace();
  });

  // The face frame: posted to when it loads and whenever what it shows
  // changes. Read once from Atlas (so a phone change arrives), then from
  // memory on every change.
  if (dom.faceFrame) dom.faceFrame.addEventListener("load", postFace);
  // A serious moment starting or ending (the `wellbeing` event, section
  // 38.1) is not a link change, so it has its own call to post again.
  onSerious(() => postFace());
  // Lip-sync: Atlas's voice and the owner's microphone, passed into the
  // face (face-voice.js) - an event reaches this page, never its frame.
  relayFaceVoice(dom.faceFrame, listen);
  // A fact saved, a long answer ready, a focus session on or off - for the
  // animal's small nod, glow and focus buddy (face-moments.js), the same way.
  relayFaceMoments(dom.faceFrame, listen, IS_TAURI ? invokeStrict : null);
  // The beat of what this PC plays, for a character that moves to it (face-music.js).
  relayFaceMusic(dom.faceFrame, IS_TAURI ? invokeStrict : null);
  listen("appearance-changed", () => readFaceAppearance(false));
  readFaceAppearance(true);
  // The sun, the moon and the weather behind the animal (sky-feed.js): kept
  // in this computer's localStorage for the face frame, which holds no
  // command of its own (capability sky-read).
  startSkyFeed({ onEvent });

  // Ollama and the cloud lane's own state are not on the bus, so their dots need
  // a probe. Once at boot, and then on the shared slow beat.
  //
  // It used to be boot only - "there is no timer here any more", which was true
  // and was the bug: 2026-10-13, both of the owner's lanes died at about 16:30
  // and this window looked healthy until he asked something at 21:5x. A lane
  // dying generates no event on the bus, so nothing else here would ever notice.
  const report = await invoke("check_server_health");
  if (report) applyHealth(report);
  const probeHealth = async () => {
    // Not while a report is already in flight: one beat can outlast the next
    // if the PC is slow to answer, and stacked probes are how a widget starts
    // costing more than it looks.
    if (healthBusy) return;
    healthBusy = true;
    try {
      const next = await invoke("check_server_health");
      if (next) applyHealth(next);
    } finally {
      healthBusy = false;
    }
  };
  startHealthBeat(probeHealth);

  // And when Atlas comes back after a restart. A "model isn't running" read
  // taken while it was starting otherwise stayed up until the next slow beat
  // (field test, 2026-12-29). Asked once straight away, and once more after
  // the PC's own 15-second status reading has had time to refresh.
  let wasConnected = null;
  let again = null;
  onLink((link) => {
    if (wasConnected === false && link.connected) {
      probeHealth();
      clearTimeout(again);
      again = setTimeout(probeHealth, 20000);
    }
    wasConnected = link.connected;
  });

  syncSize();
  console.info(
    `[widget] ready - backend ${IS_TAURI ? "connected" : "absent (browser preview)"}`
  );
})();
