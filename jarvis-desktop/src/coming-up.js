/**
 * "Coming up", on the Brain's Work tab - timers, alarms, reminders, the
 * repeating ones with their next time, and the to-do list (the owner's
 * decisions of 2026-09-25; JARVIS-API.md section 21; backend
 * jarvis_schedule.py).
 *
 * This module holds the words and reads what the PC sends; brain.js draws
 * the section and calls the three Rust commands (src-tauri/src/brain/
 * schedule.rs): brain_schedule (a read, with the words taken out while the
 * private lists are hidden), brain_schedule_act (ONE job: pause, resume,
 * delete, done, add time - held on a stale link, no card) and
 * brain_schedule_add_todo (one to-do item, held on a stale link). There is
 * no "delete all", here or anywhere.
 *
 * The phone says the same words (net/Schedule.kt); backend/test_schedule.py
 * and tests/coming-up.mjs check that they match.
 *
 * Since 2026-09-25 (the creativity audit's everyday quick wins):
 *  - "Just went off": a timer, alarm or reminder that went off in the last
 *    hour, with Snooze (brain_schedule_act "snooze" - a one-off copy ten
 *    minutes later; a repeating one keeps its usual times; no card) and,
 *    since 2026-10-13, Delete (DEF-008: brain_schedule_act "delete" now
 *    reaches a job that has already gone off - see WENT_OFF_ACTIONS);
 *  - named lists ("shopping"), each under its own heading with its items,
 *    an Add box, and "Clear list" - which asks "are you sure?" first, like
 *    Forget, and sends how many items it showed (brain_schedule_clear_list),
 *    so nothing added since is lost. The to-do list itself has no Clear.
 *
 * @module coming-up
 */

/** The section, both apps' words. */
export const COMING_UP_TITLE = "Coming up";
export const COMING_UP_DETAIL =
  "Timers, alarms and reminders, kept on your PC. They go off on both apps, " +
  "and your phone rings its own copy when the PC is off. A repeating reminder or alarm is set up at once, with no " +
  "card; a repeating briefing or \"tell me when\" waits for your yes on an approval card.";
export const TODO_TITLE = "To-do list";

/** Nothing on a list. */
export const EMPTY_JOBS =
  "Nothing coming up. Ask Atlas on the PC to set a timer or remind you. "
  + "The box on the to-do list adds a to-do item.";
export const EMPTY_TODO = "Nothing on your to-do list.";

/** A PC without the scheduler (Rust answers `{available: false}`). */
export const SCHEDULE_MISSING =
  "Your PC's Jarvis does not have timers and reminders yet - run apply-patches.ps1 on the PC.";

/** The buttons. */
import {
  ACTION_LABELS,
  WENT_OFF_ACTIONS as SHARED_WENT_OFF_ACTIONS,
  actionNames,
} from "./hud-actions.js";

export const PAUSE_LABEL = "Pause";
export const RESUME_LABEL = "Resume";
export const DELETE_LABEL = "Delete";
export const DONE_LABEL = "Done";
/**
 * "Help with this" on a to-do item (2026-12-02): puts the item into the chat
 * box as a question, for the owner to read and send themselves - it never
 * sends anything on its own. The phone says the same words (net/Schedule.kt).
 */
export const HELP_LABEL = "Help with this";
export const HELP_PREFIX = "Help me with this to-do: ";
export const HELP_MAX_CHARS = 300;

/** What goes in the chat box for a to-do item; "" when there is nothing to ask about. */
export function helpWords(job) {
  const text = String((job && job.text) || "").replace(/\s+/g, " ").trim();
  if (!text || !job || job.kind !== "todo" || job.hidden) return "";
  return HELP_PREFIX + (text.length > HELP_MAX_CHARS ? text.slice(0, HELP_MAX_CHARS) : text);
}
export const ADD_LABEL = "Add";
export const ADD_PLACEHOLDER = "Add to the to-do list";

/** A repeating job whose card has not been answered. */
export const WAITING = "Waiting for your yes on the approval card.";

/** "Just went off" and Snooze (jarvis_schedule.Scheduler.snooze). */
export const WENT_OFF_TITLE = "Just went off";
export const WENT_OFF_DETAIL =
  "In the last 24 hours. Snooze sets it to go off again in 10 minutes - a repeating one keeps its " +
  "usual times.";
export const SNOOZE_LABEL = "Snooze 10 minutes";
/** How long Snooze sets (jarvis_schedule.SNOOZE_DEFAULT). */
export const SNOOZE_SECONDS = 600;

/** Named lists ("add milk to the shopping list"). */
export const LISTS_NOTE =
  "To start another list, say or type \"add milk to the shopping list\".";
export const CLEAR_LIST_LABEL = "Clear list";
/** A named list's title, while the private lists hide its name. */
export const HIDDEN_LIST_TITLE = "(hidden) list";

/** A word that stands in for words the private lists hide. */
export const HIDDEN_TEXT = "(hidden)";

/** Under an answer made without the model (X-Jarvis-Route `quick`). */
export const DONE_LINE = "Answered on this PC without the AI model.";

/**
 * The standby schedule (backend jarvis_standby_schedule.py): Standby - the
 * same Standby as the tray's Change power mode - on a timetable, every day.
 * Since 2026-09-26 (the owner's decision after the approvals audit) setting
 * it up needs no approval card: it is set up at once and sits in the list
 * above like any repeating job, where Pause skips it and Delete turns it
 * off. Both apps' words.
 */
export const STANDBY_TITLE = "Standby schedule";
export const STANDBY_DETAIL =
  "Atlas goes on standby at night and wakes in the morning - but it wakes only if the " +
  "schedule put it on standby: if you chose Standby yourself, it stays on until you choose " +
  "Active. Standby unloads its models and frees the graphics card; waking loads the chat " +
  "model again, so the first answer is quick. Timers and reminders still go off. Setting " +
  "it up needs no approval card, and Delete turns it off at once.";
export const STANDBY_START_LABEL = "Standby at";
export const STANDBY_END_LABEL = "Wake at";
export const STANDBY_ADD = "Set up";
export const STANDBY_IS_SET =
  "Your standby schedule is in the list above. Pause skips it and Delete turns it off. " +
  "Neither wakes Atlas - choose Active for that.";
export const STANDBY_BAD_TIMES = "Write each time as HH:MM, like 01:00, and pick two different times.";
export const STANDBY_DEFAULT_START = "01:00";
export const STANDBY_DEFAULT_END = "07:00";

/**
 * "Tell me when" (backend jarvis_tellme.py, 2026-09-25): Jarvis looks every
 * few minutes for an email from someone, or a Home Assistant device doing
 * something, and ONLY tells - urgently, ringing until seen, if asked. Set
 * up by saying or typing it, with ONE approval card on the PC; each sits in
 * the list above with Pause and Delete, like any repeating job. Both apps'
 * words (net/Schedule.kt).
 */
export const TELLME_TITLE = "Tell me when";
export const TELLME_HINT =
  "Say \"tell me when an email from Alex arrives\" or \"tell me when the price on " +
  "https://example.com/kettle drops below 25\". Add \"urgently\" to make it ring " +
  "until you look. It asks once with an approval card, then only tells you.";
export const TELLME_LOCK_SCREEN = "Atlas: something you asked to be told about happened.";
/**
 * A "tell me when" that cannot look (2026-09-28): the PC says `"state":
 * "broken"` once (repeats held back for hours, cleared by itself at the next
 * good look), and the Windows toast (brain/schedule.rs toast_broken) shows
 * the job's `broken` sentence - or only these words while App lock or "Hide
 * memory lists and chat history" is on. Never rings. Both apps' words.
 */
export const TELLME_BROKEN_LOCK_SCREEN = "Atlas: a \"tell me when\" cannot look right now.";

/**
 * "Remind me next time I talk about ..." (backend jarvis_next_time.py,
 * 2026-09-28): a reminder with no time of its own, brought up in the chat the
 * next time the owner's own words mention the subject - at most 3 times, at
 * least a day apart, gone after 90 days. Set by saying or typing it, with no
 * card; its row has Delete only (nothing to pause). Never a notification, so
 * it has no toast title or lock-screen words. Both apps' words
 * (net/Schedule.kt; the PC's own in jarvis_next_time.py).
 */
export const NEXT_TIME_TITLE = "Reminder for next time";
export const NEXT_TIME_HINT =
  "Say or type \"remind me next time I talk about the dentist to ask about the bill\". " +
  "Atlas brings it up in the chat when your own words mention it - at most 3 times, a day " +
  "apart at least - and it is gone after 90 days. No card; Delete stops it.";
/** The line naming the subject: `When you talk about "the dentist"`. */
export function nextTimeAbout(about) {
  return `When you talk about \u201c${about}\u201d`;
}

/**
 * A Today card (backend jarvis_today.py, 2026-09-28): the owner's own words
 * on the Today card of the Work tab at a time, on chosen days (today.js).
 * Its row here is like a repeating reminder's: Pause skips it, Delete
 * removes it. It never notifies. Both apps' words (net/Schedule.kt).
 */
export const TODAY_CARD_TITLE = "Today card";

/** A notification's title, by kind (brain/schedule.rs toast_title). */
export const TOAST_TITLES = Object.freeze({
  timer: "Timer done",
  alarm: "Alarm",
  reminder: "Reminder",
  todo: "To-do",
  tellme: TELLME_TITLE,
});

/** What a locked screen may show, by kind, when the PC did not say. */
export const LOCK_SCREEN = Object.freeze({
  timer: "Atlas: your timer is done.",
  alarm: "Atlas: alarm.",
  reminder: "Atlas: a reminder is due.",
  todo: "Atlas: a to-do item is due.",
  tellme: TELLME_LOCK_SCREEN,
});

/** The title of the review decks' own daily job. */
export const REVIEW_JOB_TITLE = "Card review";

/** A quote job's title (backend jarvis_quotes.KIND, 2026-11-05): the words
 *  arrive with each firing, so the row says what kind of thing it is. */
export const QUOTE_JOB_TITLE = "Quote of the day";

/** The tag on a row, by kind. */
export const KIND_TAGS = Object.freeze({
  timer: "timer",
  alarm: "alarm",
  reminder: "reminder",
  todo: "to-do",
  standby: "standby",
  briefing: "briefing",
  tellme: "tell me when",
  nexttime: "next time",
  today: "today card",
  // Review decks' own daily job (backend jarvis_decks.KIND): Decks owns it,
  // so it is named plainly and offers no Pause or Delete here.
  review: "card review",
  // A quote (backend jarvis_quotes.KIND, 2026-11-05).
  quote: "quote",
  // A scheduled AI job (backend jarvis_ai_jobs.KIND, 2026-12-12): the row's
  // title is the owner's own request, so the tag only says what it is.
  ai_job: "AI job",
  // A scheduled mode (backend jarvis_scheduled_modes.KIND): the row's title is
  // the steps in the owner's own words.
  mode: "scheduled mode",
  // Reading new texts on the owner's schedule (backend jarvis_texts.KIND).
  texts_check: "text check",
});

/** A snoozed copy's tag ends with this ("alarm, snoozed"). */
export const SNOOZED_TAG = "snoozed";

/** What the desktop says aloud when a timer goes off while hands-free
 *  listening ("Hey Atlas") is on. Never the timer's own words: the room
 *  may not be private. */
export const TIMER_ALOUD = "Your timer is done.";

/**
 * The line to say aloud for a `schedule` event, or null. Only a TIMER
 * going off, and only while the Jarvis bar is listening hands-free - "when
 * voice is on" (the owner's decision of 2026-09-25). A kind that notifies
 * nobody says nothing.
 */
export function aloudFor(frame, listening) {
  if (!listening || !frame || frame.kind !== "schedule") return null;
  const d = frame.data || {};
  if (d.state !== "fired" || d.kind !== "timer" || d.notify === false) return null;
  // A frame can arrive LATE (a reconnect, an event replayed after the link
  // came back), so the guard needs the firing's own time: `fired_at`, an
  // absolute epoch on the event (2026-11-24). It used to test `age_s`, a key
  // the event never carried, so a timer that rang hours ago was spoken as if
  // it had just gone. A frame with no time at all is treated as fresh, which
  // is what an older backend's event means.
  if (typeof d.fired_at === "number" && Date.now() / 1000 - d.fired_at > 600) return null;
  return TIMER_ALOUD;
}

/** A morning briefing job's title (it has no words of its own; briefing.js). */
export const BRIEFING_JOB_TITLE = "Morning briefing";

const num = (v) => (typeof v === "number" && Number.isFinite(v) ? v : null);
const text = (v) => (typeof v === "string" ? v : "");

/** 600 -> "10 minutes", 5400 -> "1 hour 30 minutes" (jarvis_schedule.length_words). */
export function lengthWords(seconds) {
  const s = Math.max(0, Math.round(Number(seconds) || 0));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const parts = [];
  if (h) parts.push(`${h} hour${h !== 1 ? "s" : ""}`);
  if (m) parts.push(`${m} minute${m !== 1 ? "s" : ""}`);
  if (sec && !h) parts.push(`${sec} second${sec !== 1 ? "s" : ""}`);
  return parts.length ? parts.join(" ") : "0 seconds";
}

/** 598 -> "9:58", 3723 -> "1:02:03". A countdown, never negative. */
export function countdown(seconds) {
  const s = Math.max(0, Math.ceil(Number(seconds) || 0));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const sec = s % 60;
  const two = (n) => String(n).padStart(2, "0");
  return h ? `${h}:${two(m)}:${two(sec)}` : `${m}:${two(sec)}`;
}

/**
 * `brain_schedule`'s answer, read. `{jobs, todo}` from the PC;
 * `available: false` with `why` from an older PC; `hidden: true` while the
 * private lists are hidden (Rust took the words out). A row without an id
 * the PC makes ("s" and ten hex digits) is dropped, never guessed.
 */
export function readSchedule(answer) {
  const a = answer && typeof answer === "object" ? answer : {};
  const available = a.available !== false && Array.isArray(a.jobs) && Array.isArray(a.todo);
  const ok = (j) => j && typeof j === "object" && /^s[0-9a-f]{10}$/.test(String(j.id || ""));
  const row = (j) => ({
    id: j.id,
    kind: text(j.kind),
    text: text(j.text),
    state: text(j.state),
    due: num(j.due),
    left: num(j.left),
    duration: num(j.duration),
    when: text(j.when),
    repeats: j.repeats === true,
    repeat: text(j.repeat),
    next: Array.isArray(j.next) ? j.next.filter((t) => num(t) !== null) : [],
    missed: text(j.missed),
    note: text(j.note),
    urgent: j.urgent === true,
    alert: text(j.alert),
    hidden: j.hidden === true,
    list: text(j.list),
    // A scheduled search's kept results (outside text: shown as text only).
    results: (Array.isArray(j.results) ? j.results : []).slice(0, 20)
      .filter((r) => r && typeof r === "object")
      .map((r) => ({ found: num(r.found_at), title: text(r.title), url: text(r.url) })),
    // A to-do's own priority (low|normal|high) and due day (YYYY-MM-DD), 2026-12-02: the PC
    // already stores both; both apps now say them under the item.
    priority: text(j.priority),
    dueDate: text(j.due_date),
    // Phase 2 (2026-10-22): the PC's rank in its own list (a number), and the
    // machine rule a repeating row's editor prefills from.
    rank: Number.isInteger(j.rank) ? j.rank : null,
    rule: j.rule && typeof j.rule === "object" ? j.rule : null,
    // A reminder for next time's subject - the owner's words, blanked with
    // `text` while the private lists are hidden (brain/schedule.rs).
    about: text(j.about),
    // A Today card (jarvis_today.py, 2026-09-28): whether it shows today
    // ("showing" / "later" / ""), and from when - by the PC's own clock.
    today: text(j.today),
    showsAt: text(j.shows_at),
    snoozed: j.snoozed === true,
    wentOffAt: text(j.went_off_at),
    // The to-do list's own day (2026-11-02; JARVIS-API section 179): the day
    // this item was written, and the PC's own words for how old that is
    // ("from yesterday", "from Friday (3d ago)", "from Oct 26"). Both are
    // computed ON THE PC - the app never works out an age from its own clock,
    // which can be a day out from the one that wrote the item - and `carry` is
    // absent for an item written today.
    createdDate: text(j.created_date),
    carry: text(j.carry),
    // What was approved ahead (2026-12-27): the PC's own lines, and each
    // allowance as a switch or a choice. Absent while the words are hidden.
    approval: approvalOf(j.approval),
  });
  const lists = Array.isArray(a.lists) ? a.lists.filter((l) => l && typeof l === "object"
    && typeof l.name === "string" && l.name && Number.isInteger(l.open) && l.open > 0)
    .map((l) => ({ name: l.name, title: text(l.title) || l.name, open: l.open })) : [];
  return {
    available,
    why: available ? "" : text(a.why) || SCHEDULE_MISSING,
    hidden: available && a.hidden === true,
    // The PC's own Phase 2 marker: an older backend never draws an edit
    // control (Lead decision, 2026-10-22).
    phase2: available && a.phase2 === true,
    jobs: available ? a.jobs.filter(ok).map(row) : [],
    todo: available ? a.todo.filter(ok).map(row) : [],
    // An older PC sends neither: nothing went off, and no named lists.
    wentOff: available && Array.isArray(a.went_off) ? a.went_off.filter(ok).map(row) : [],
    lists: available ? lists : [],
    // The Today board (GTD-2, 2026-10-18): added by Rust from
    // GET /api/today/cockpit, passed on as it came so today.js reads it.
    // An older PC sends none: the page keeps its Today cards as they were.
    cockpit: available && a.cockpit && typeof a.cockpit === "object" ? a.cockpit : null,
    // Did the board's own read FAIL? Rust's `cockpit_error` (silent-failure
    // audit 2026-10-27, row 5). Only a real failure sets it: a PC that has no
    // board route at all sends no marker, so the page can tell "nothing is
    // due" from "I could not ask" instead of drawing both the same way.
    cockpitError: available && a.cockpit_error === true,
    // How the to-do list carries over (2026-11-02): "rollover" (the default:
    // today's list is everything still open, each older item tagged) or "day"
    // (each item stays on the day it was written). An older PC sends neither
    // key: it is then read as rollover, which is what it really does.
    todoMode: available && a.todo_mode === "day" ? "day" : "rollover",
    todoModes: available && Array.isArray(a.todo_modes)
      ? a.todo_modes.filter((m) => m && (m.value === "rollover" || m.value === "day"))
        .map((m) => ({ value: m.value, label: text(m.label), detail: text(m.detail) }))
      : [],
    // The same open items grouped by the day they were written, for the
    // day-labelled mode: [{date, label, count, items}], today first. Each
    // entry's `items` are ids into this same `todo` list, so no item is ever
    // sent twice.
    todoDays: available && Array.isArray(a.todo_days)
      ? a.todo_days.filter((d) => d && typeof d.date === "string"
        && Array.isArray(d.items)).map((d) => ({
        date: d.date, label: text(d.label) || d.date,
        count: Number(d.items.length) || 0, items: d.items.map(String),
      }))
      : [],
  };
}

/**
 * A job's approve-ahead block, read: {lines, options} or null. Only an
 * allowance with a key, a label and a plain value is kept.
 */
export function approvalOf(a) {
  if (!a || typeof a !== "object" || !Array.isArray(a.lines)) return null;
  const plain = (v) => typeof v === "boolean" || Number.isInteger(v);
  const options = (Array.isArray(a.options) ? a.options : [])
    .filter((o) => o && typeof o.key === "string" && plain(o.value))
    .map((o) => ({
      key: o.key,
      label: text(o.label),
      value: o.value,
      choices: (Array.isArray(o.choices) ? o.choices : [])
        .filter((c) => c && plain(c.value))
        .map((c) => ({ value: c.value, label: text(c.label) })),
    }));
  return { lines: a.lines.map(text).filter(Boolean), options };
}

/** Seconds left on a timer now, from what the PC said `sinceMs` ago. */
export function leftNow(job, sinceMs) {
  if (job.left === null) return null;
  if (job.state !== "active") return job.left;
  return Math.max(0, job.left - Math.max(0, sinceMs) / 1000);
}

/** The to-do list's own items: those on no named list. */
export function todoItems(view) {
  return view ? view.todo.filter((j) => !j.list) : [];
}

/**
 * The tag under one to-do item, in the PC's own words: "from yesterday",
 * "from Friday (3d ago)", "from Oct 26" - or "" for an item written today.
 *
 * The words are the PC's (`jarvis_schedule.carry_words`), passed in the item's
 * `carry` field. This function does NOT work an age out from the app's clock:
 * the PC and the phone can disagree about what day it is, and the one that
 * wrote the item is the one that knows. While the private lists are hidden
 * there is no tag to show - the words are gone, and an age would be a fact
 * about them.
 */
export function carryOf(job) {
  if (!job || job.hidden) return "";
  return String(job.carry || "");
}

/**
 * The day-labelled view of the same to-do list, for the "Day by day" mode:
 * [{date, label, count, items}] with the items themselves (not ids), today
 * first. Nothing is moved, copied or re-ordered: the same rows the rollover
 * list draws, grouped by the day the PC says each was written.
 *
 * A view from a PC that does not send `todo_days` (an older backend) falls back
 * to one day - the rollover list - so the screen still shows every open item
 * rather than an empty list.
 */
export function todoDays(view) {
  if (!view) return [];
  const byId = new Map(view.todo.map((j) => [j.id, j]));
  const days = view.todoDays
    .map((d) => ({
      date: d.date,
      label: d.label,
      count: d.count,
      items: d.items.map((id) => byId.get(id)).filter(Boolean),
    }))
    .filter((d) => d.items.length);
  if (days.length) return days;
  return view.todo.length
    ? [{ date: "", label: "", count: view.todo.length, items: view.todo }]
    : [];
}

/** The two modes, the PC's words first and a plain fallback if it sent none. */
export function todoModes(view) {
  if (view && view.todoModes.length) return view.todoModes;
  return [
    { value: "rollover", label: "Daily rollover", detail: "" },
    { value: "day", label: "Day by day", detail: "" },
  ];
}

/**
 * The named lists with their items, in the PC's order: [{name, title, open,
 * items}]. A list with no items left is not shown (it is gone on the PC too).
 */
export function namedLists(view) {
  if (!view) return [];
  return view.lists.map((l) => ({
    ...l,
    title: view.hidden ? HIDDEN_LIST_TITLE : l.title,
    items: view.todo.filter((j) => j.list === l.name),
  })).filter((l) => l.items.length);
}

/** "Add to the shopping list" - the Add box's words under each list. */
export function addPlaceholder(title) {
  const t = String(title || "To-do list");
  return `Add to the ${t.charAt(0).toLowerCase()}${t.slice(1)}`;
}

/** The "are you sure?" before Clear list - both apps' words. */
export function clearListQuestion(title, count) {
  const t = String(title || "");
  const n = Number(count) || 0;
  return `Clear the ${t.charAt(0).toLowerCase()}${t.slice(1)}? This deletes all ${n} ` +
    `item${n === 1 ? "" : "s"} on it, and cannot be undone.`;
}

/** The line under something that went off: "Went off at 07:00". */
export function wentOffMeta(job) {
  const out = [];
  if (job.wentOffAt) {
    out.push(`Went off at ${job.wentOffAt}` + (job.missed ? " (late - the PC was off or asleep)" : ""));
  }
  if (job.repeats && job.repeat) out.push(job.repeat);
  return out;
}

/** A row's tag: "alarm", "reminder, repeats", "alarm, snoozed", "tell me when, urgent". */
export function tagOf(job) {
  const base = KIND_TAGS[job.kind] || job.kind;
  if (job.kind === "tellme") return job.urgent ? `${base}, urgent` : base;
  if (job.snoozed) return `${base}, ${SNOOZED_TAG}`;
  return job.repeats ? `${base}, repeats` : base;
}

/** A row's title: the owner's words, or what kind of thing it is. */
export function titleOf(job) {
  if (job.kind === "standby") return STANDBY_TITLE;
  // Review decks' daily job has no words of its own; its note ("3 cards ready") is the meta line.
  if (job.kind === "review") return REVIEW_JOB_TITLE;
  const words = job.hidden ? HIDDEN_TEXT : job.text;
  if (job.kind === "timer") {
    return words ? `${words} timer` : `${lengthWords(job.duration || 0)} timer`;
  }
  if (job.kind === "briefing") return BRIEFING_JOB_TITLE;
  if (job.kind === "tellme") {
    // "When an email from Alex arrives" - the owner's words, what is watched.
    return job.hidden || !words ? TELLME_TITLE : `When ${words}`;
  }
  if (job.kind === "nexttime") return job.hidden || !words ? NEXT_TIME_TITLE : words;
  if (job.kind === "today") return job.hidden || !words ? TODAY_CARD_TITLE : words;
  // A quote has no words of its own on the job - each firing carries its own.
  if (job.kind === "quote") return QUOTE_JOB_TITLE;
  if (words) return words;
  return job.kind === "alarm" ? "Alarm" : job.kind === "todo" ? "To-do" : "Reminder";
}

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "High priority" / "Low priority" for a to-do; "" for normal or unset (the phone says the same). */
export function priorityWords(priority) {
  return priority === "high" ? "High priority" : priority === "low" ? "Low priority" : "";
}

/** "Due 7 Dec" from "2026-12-07"; "" for anything else (the phone says the same). */
export function dueWords(dueDate) {
  const m = /^\d{4}-(\d{2})-(\d{2})$/.exec(String(dueDate || ""));
  const month = m ? Number(m[1]) : 0;
  return month >= 1 && month <= 12 ? `Due ${Number(m[2])} ${MONTHS[month - 1]}` : "";
}

/** The lines under a row's title. `sinceMs`: how long ago the PC said it. */
export function metaOf(job, sinceMs = 0, carry = "") {
  const out = [];
  if (job.state === "waiting") {
    if (job.repeat) out.push(job.repeat);
    out.push(WAITING);
    return out;
  }
  if (job.kind === "timer") {
    const left = leftNow(job, sinceMs);
    out.push(job.state === "paused" ? `Paused - ${countdown(left)} left` : `${countdown(left)} left`);
    return out;
  }
  if (job.kind === "nexttime") {
    // The subject (the owner's words - never while hidden), until when, and
    // how often it has come up: a count, never words.
    if (!job.hidden && job.about) out.push(nextTimeAbout(job.about));
    if (job.when) out.push(job.when);
    if (job.note) out.push(job.note);
    return out;
  }
  if (job.kind === "tellme") {
    // How often it looks, and the PC's line (until when, urgent, how the
    // last look went) - not the next look's time, which is not news.
    if (job.repeat) out.push(`Looks ${job.repeat}`);
    if (job.state === "paused") out.push("Paused");
    if (job.note) out.push(job.note);
    return out;
  }
  if (job.repeats && job.repeat) out.push(job.repeat);
  // A to-do's own age, in the PC's words (2026-11-02). Only in the rollover
  // list: the day-labelled view puts the day on the group's heading instead, so
  // the same fact is not said twice.
  if (job.kind === "todo" && carry) out.push(carry);
  if (job.kind === "todo") {
    const due = dueWords(job.dueDate);
    const pri = priorityWords(job.priority);
    if (due) out.push(due);
    if (pri) out.push(pri);
  }
  if (job.state === "paused") out.push("Paused");
  else if (job.when) out.push(job.repeats ? `next: ${job.when}` : job.when);
  if (job.missed) out.push(`Went off late (${job.missed}) - the PC was off or asleep.`);
  if (job.note) out.push(job.note);
  return out;
}

/** The standby schedule on the list, or null. There is only ever one. */
export function standbyOf(view) {
  return (view && view.jobs.find((j) => j.kind === "standby")) || null;
}

const HHMM = /^([01]?\d|2[0-3]):([0-5]\d)$/;

/**
 * The two times for a new standby schedule, tidied to HH:MM, or null when
 * either is not a time of day or they are the same (the PC says the same).
 */
export function standbyTimes(start, end) {
  const tidy = (v) => {
    const m = HHMM.exec(String(v || "").trim());
    return m ? `${m[1].padStart(2, "0")}:${m[2]}` : null;
  };
  const at = tidy(start);
  const until = tidy(end);
  if (!at || !until || at === until) return null;
  return { at, until };
}

/**
 * Under "Just went off", two buttons: Snooze and Delete - ONE job per tap.
 *
 * Delete is the same word and the same `delete` the live rows offer, and it
 * is here because a fired entry is one the owner can SEE: until 2026-10-13
 * the route refused it (DEF-008, `act()`'s own state gate), so the only way
 * off that row was to wait an hour. The fix for DEF-008 routes
 * `do == "delete"` before that gate, exactly as `snooze` already was, so the
 * one verb that could reach a fired job now reaches it. Nothing else about
 * the row moved: it still ages out after an hour, Snooze is still 24 hours,
 * and neither asks anything first - there is no card and no "are you sure?",
 * because clearing an entry that has ALREADY gone off changes nothing about
 * the future (the owner's 2026-09-25 decision: a plain timer or a one-time
 * reminder needs no approval card).
 *
 * The label is "Delete" rather than the register's own phrase "Clear this":
 * every other row in this module names this action "Delete" (`labelOf`), and
 * "Clear" is already taken here by "Clear list", which means a whole list.
 */
export const WENT_OFF_ACTIONS = SHARED_WENT_OFF_ACTIONS;

/** The buttons one row offers, as action names, in order. Never "all".
 *
 * F5 (2026-10-22): the table itself lives in `hud-actions.js`, shared with the
 * HUD's Reminders panel, so the Brain and the HUD cannot drift. `add_time` is
 * offered for a timer only, which is exactly where `jarvis_schedule.act`
 * allows it; the cross-surface test reads the backend's own refusal sentence.
 */
export function actionsOf(job) {
  return actionNames(job, false);
}

/** A button's label for an action name. */
export function labelOf(action) {
  return {
    add_time: ACTION_LABELS.add_time,
    pause: PAUSE_LABEL,
    resume: RESUME_LABEL,
    delete: DELETE_LABEL,
    done: DONE_LABEL,
    snooze: SNOOZE_LABEL,
  }[action] || action;
}

/** Is anything counting down (worth a once-a-second repaint)? */
export function anyTicking(view) {
  return Boolean(view && view.jobs.some((j) => j.kind === "timer" && j.state === "active"));
}


/* ---- the ONE "Coming up" read (2026-11-30, PR-S2) ---------------------- */

/** The desktop's path for the PC's own grouping - the same read the phone
 * uses (`Upcoming.PATH` in Kotlin, `jarvis_schedule_upcoming.py` behind it). */
export const UPCOMING_PATH = "/api/schedule/upcoming";

export const UPCOMING_TITLE = "Coming up, grouped by the PC";

export const UPCOMING_HIDDEN = "(words hidden while the private lists are hidden)";

/**
 * The PC's four groups, in its own order, with the PC's own words. The
 * desktop does NOT work out which row is today: it draws the groups the PC
 * sent, so the two apps cannot disagree about what "today" means. A document
 * that says it is not available is `[]` - never an invented empty "today".
 */
export function upcomingGroups(doc) {
  if (!doc || doc.available === false) return [];
  const groups = [
    ["Overdue", doc.overdue],
    ["Today", doc.today],
    ["Tomorrow", doc.tomorrow],
    ["This week", doc.this_week],
  ];
  return groups
    .filter(([, rows]) => Array.isArray(rows) && rows.length > 0)
    .map(([title, rows]) => [title, rows.map((row) => ({
      id: String(row.id || ""),
      kind: String(row.kind || ""),
      text: row.hidden ? UPCOMING_HIDDEN : String(row.text || ""),
      when: String(row.when || row.due_iso || ""),
      overdue: row.overdue === true,
    }))]);
}

/** Every row the PC sent, in its order - overdue first. */
export function upcomingRows(doc) {
  return upcomingGroups(doc).flatMap(([, rows]) => rows);
}
