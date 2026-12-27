/**
 * "Coming up" on the Brain's Work tab, the toast when a job goes off, and
 * the "Done" line under an answer made without the model (the owner's
 * decisions of 2026-09-25; JARVIS-API.md section 21; src/coming-up.js,
 * brain.js paintComingUp, src-tauri/src/brain/schedule.rs, stream.rs).
 *
 * What must hold:
 * - the section says what it is in the words both apps use;
 * - timers count down, alarms and reminders say when, a repeating one says
 *   how often and its next time, a waiting one says it waits for the card;
 * - each row has its own Pause / Resume / Delete (to-do: Done / Delete),
 *   and a tap sends ONE brain_schedule_act for that one id, asking nothing;
 * - there is no "delete all", "clear" or "done all" anywhere;
 * - held on a stale link (greyed here, refused in Rust);
 * - the words hidden with the private lists under Windows Hello;
 * - a PC without the scheduler says so;
 * - a `schedule` event reads the list again;
 * - an answer whose route says `quick` shows the "Done" line;
 * - CONTROL: the Rust toasts on `fired`, reads the words by id, and shows
 *   only the kind's lock-screen words while App lock or hiding is on; the
 *   phone says the same words.
 * - the standby schedule (2026-09-25): two times and Set up, ONE
 *   brain_schedule_add_standby (the PC raises one card), then its row in the
 *   list and a pointer instead of the form; held on a stale link; its line
 *   says how the last end went; no toast for a kind the PC says notifies
 *   nobody; the phone says the same words.
 * - the everyday quick wins (2026-09-25): "Just went off" with Snooze - ONE
 *   brain_schedule_act "snooze" for that id, ten minutes, asking nothing -
 *   and (2026-10-13, DEF-008) Delete beside it, the same one action every
 *   other row offers, which clears an entry that has already gone off; named
 *   lists under their own headings with their own Add box; "Clear
 *   list" asks "are you sure?" first and sends the list and the count it
 *   showed - nothing on a "no"; all of it greyed on a stale link; list names
 *   hidden with the private lists; the to-do list itself has no Clear; the
 *   phone and the PC say the same words.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import {
  actionsOf,
  HELP_LABEL,
  HELP_PREFIX,
  helpWords,
  addPlaceholder,
  CLEAR_LIST_LABEL,
  clearListQuestion,
  aloudFor,
  NEXT_TIME_HINT,
  NEXT_TIME_TITLE,
  nextTimeAbout,
  TELLME_HINT,
  TELLME_LOCK_SCREEN,
  TELLME_BROKEN_LOCK_SCREEN,
  TELLME_TITLE,
  TIMER_ALOUD,
  COMING_UP_DETAIL,
  COMING_UP_TITLE,
  countdown,
  DELETE_LABEL,
  DONE_LINE,
  HIDDEN_LIST_TITLE,
  labelOf,
  LISTS_NOTE,
  namedLists,
  SNOOZE_LABEL,
  SNOOZE_SECONDS,
  tagOf,
  todoItems,
  WENT_OFF_ACTIONS,
  WENT_OFF_DETAIL,
  WENT_OFF_TITLE,
  wentOffMeta,
  EMPTY_JOBS,
  EMPTY_TODO,
  LOCK_SCREEN,
  lengthWords,
  metaOf,
  priorityWords,
  dueWords,
  readSchedule,
  SCHEDULE_MISSING,
  STANDBY_ADD,
  STANDBY_BAD_TIMES,
  STANDBY_DETAIL,
  STANDBY_END_LABEL,
  STANDBY_IS_SET,
  STANDBY_START_LABEL,
  STANDBY_TITLE,
  standbyOf,
  standbyTimes,
  titleOf,
  TOAST_TITLES,
  TODO_TITLE,
  WAITING,
} from "../src/coming-up.js";
import * as HUD_ACTIONS from "../src/hud-actions.js";
import * as K from "./uikit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");
const readRepo = (p) => readFileSync(join(HERE, "..", "..", p), "utf8");

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const NOW = Math.floor(Date.now() / 1000);
const JOBS = [
  { id: "s0000000001", kind: "timer", text: "pasta", state: "active", due: NOW + 600,
    left: 600, duration: 600, repeats: false },
  { id: "s0000000002", kind: "alarm", text: "", state: "active", due: NOW + 3600,
    left: 3600, when: "07:00 tomorrow", repeats: false },
  { id: "s0000000003", kind: "reminder", text: "take my pills", state: "active",
    due: NOW + 7200, when: "07:00 on Monday", repeats: true,
    repeat: "every weekday (Monday to Friday) at 07:00", next: [NOW + 7200] },
  { id: "s0000000004", kind: "reminder", text: "stretch", state: "waiting", repeats: true,
    repeat: "every 2 hours", next: [NOW + 7200] },
];
const TODO = [{ id: "s0000000005", kind: "todo", text: "buy milk", state: "active", repeats: false }];

/* ── The words ─────────────────────────────────────────────────────────── */

await check("the section's words are both apps' words, word for word", async () => {
  assert.equal(COMING_UP_TITLE, "Coming up");
  assert.equal(TODO_TITLE, "To-do list");
  const html = read("src/brain.html");
  assert.match(html, /<h2>Coming up<\/h2>/);
  assert.ok(html.includes(`>${COMING_UP_DETAIL}</p>`));
  assert.match(html, />To-do list<\/h3>/);
  const kt = readRepo("jarvis-client/app/src/main/java/com/jarvis/client/net/Schedule.kt")
    .replace(/"\s*\+\s*\n?\s*"/g, "");
  for (const words of [COMING_UP_TITLE, COMING_UP_DETAIL, TODO_TITLE, EMPTY_JOBS, EMPTY_TODO,
    WAITING, SCHEDULE_MISSING, DONE_LINE, ...Object.values(TOAST_TITLES),
    ...Object.values(LOCK_SCREEN)]) {
    assert.ok(kt.includes(`"${words.replace(/"/g, '\\"')}"`), `the phone does not say: ${words}`);
  }
  // The PC's own words for a locked screen (jarvis_schedule.KINDS) are these.
  const py = readRepo("backend/jarvis_schedule.py");
  for (const [kind, words] of Object.entries(LOCK_SCREEN)) {
    if (kind === "tellme") continue;   // its own module; checked below
    assert.ok(py.includes(`register_kind("${kind}"`) && py.includes(`"${words}"`), kind);
  }
  const tm = readRepo("backend/jarvis_tellme.py");
  assert.ok(tm.includes('KIND = "tellme"') && tm.includes(`LOCK_SCREEN = "${LOCK_SCREEN.tellme}"`)
    && tm.includes(`TITLE = "${TOAST_TITLES.tellme}"`));
  // And the Rust toast's.
  const rs = read("src-tauri/src/brain/schedule.rs");
  for (const [kind, title] of Object.entries(TOAST_TITLES)) {
    assert.ok(rs.includes(`"${kind}" => "${title}"`), `toast title ${kind}`);
  }
  assert.ok(readRepo("backend/jarvis_quick.py").includes(`DONE_LINE = "${DONE_LINE}"`));
});

await check("countdowns, lengths and each row's lines", async () => {
  assert.equal(countdown(598), "9:58");
  assert.equal(countdown(3723), "1:02:03");
  assert.equal(countdown(-5), "0:00");
  assert.equal(lengthWords(5400), "1 hour 30 minutes");
  assert.equal(lengthWords(45), "45 seconds");
  const v = readSchedule({ jobs: JOBS, todo: TODO });
  assert.equal(titleOf(v.jobs[0]), "pasta timer");
  assert.deepEqual(metaOf(v.jobs[0], 2000), ["9:58 left"]);
  assert.equal(titleOf(v.jobs[1]), "Alarm");
  assert.deepEqual(metaOf(v.jobs[1]), ["07:00 tomorrow"]);
  assert.deepEqual(metaOf(v.jobs[2]), ["every weekday (Monday to Friday) at 07:00",
    "next: 07:00 on Monday"]);
  assert.deepEqual(metaOf(v.jobs[3]), ["every 2 hours", WAITING]);
  assert.deepEqual(actionsOf(v.jobs[0]), ["add_time", "pause", "delete"]);
  assert.deepEqual(actionsOf(v.jobs[3]), ["delete"]);
  assert.deepEqual(actionsOf(v.todo[0]), ["done", "delete"]);
  // A to-do's due day and priority are said under it (2026-12-02); normal says nothing.
  const dated = readSchedule({ jobs: [], todo: [{ ...TODO[0], due_date: "2026-12-07", priority: "high" }] });
  assert.deepEqual(metaOf(dated.todo[0]), ["Due 7 Dec", "High priority"]);
  assert.equal(priorityWords("low"), "Low priority");
  assert.equal(priorityWords("normal"), "");
  assert.equal(dueWords("2026-13-01"), "");
  assert.equal(dueWords("soon"), "");
  assert.deepEqual(metaOf(v.todo[0]), []);
  const missed = readSchedule({ jobs: [{ ...JOBS[2], missed: "missed at 07:00" }], todo: [] });
  assert.ok(metaOf(missed.jobs[0]).includes("Went off late (missed at 07:00) - the PC was off or asleep."));
  for (const nothing of [null, {}, { jobs: [] }, "x"]) {
    const n = readSchedule(nothing);
    assert.equal(n.available, false);
    assert.equal(n.why, SCHEDULE_MISSING);
  }
  const bad = readSchedule({ jobs: [{ id: "all", kind: "timer" }, { id: "*" }], todo: [] });
  assert.equal(bad.jobs.length, 0, "a row without a real id was kept");
});

await check("the standby schedule's words, title, lines and times", async () => {
  const kt = readRepo("jarvis-client/app/src/main/java/com/jarvis/client/net/Schedule.kt")
    .replace(/"\s*\+\s*\n?\s*"/g, "");
  for (const words of [STANDBY_TITLE, STANDBY_DETAIL, STANDBY_START_LABEL, STANDBY_END_LABEL,
    STANDBY_ADD, STANDBY_IS_SET, STANDBY_BAD_TIMES]) {
    assert.ok(kt.includes(`"${words}"`), `the phone does not say: ${words}`);
  }
  const html = read("src/brain.html");
  assert.ok(html.includes(`>${STANDBY_TITLE}</h3>`));
  assert.ok(html.includes(`>${STANDBY_DETAIL}</p>`));
  assert.ok(html.includes(`>${STANDBY_IS_SET}</p>`));
  assert.ok(read("src-tauri/src/brain/schedule.rs").includes(`"${STANDBY_BAD_TIMES}"`));
  const job = { id: "s00000000aa", kind: "standby", text: "", state: "active", due: NOW + 60,
    when: "awake at 07:00 today, if the schedule put it on standby", repeats: true, repeat: "every day from 01:00 to 07:00",
    note: "Went on standby at 01:00." };
  const v = readSchedule({ jobs: [job], todo: [] });
  assert.equal(titleOf(v.jobs[0]), STANDBY_TITLE);
  assert.equal(titleOf({ ...v.jobs[0], hidden: true }), STANDBY_TITLE, "hidden words hid the title");
  assert.deepEqual(metaOf(v.jobs[0]), ["every day from 01:00 to 07:00",
    "next: awake at 07:00 today, if the schedule put it on standby", "Went on standby at 01:00."]);
  assert.deepEqual(actionsOf(v.jobs[0]), ["pause", "delete"]);
  assert.equal(standbyOf(v).id, "s00000000aa");
  assert.equal(standbyOf(readSchedule({ jobs: JOBS, todo: [] })), null);
  assert.deepEqual(standbyTimes("1:00", "07:00"), { at: "01:00", until: "07:00" });
  for (const [a, b] of [["01:00", "01:00"], ["24:00", "07:00"], ["", "07:00"], ["7", "8"]]) {
    assert.equal(standbyTimes(a, b), null, `${a} ${b}`);
  }
  // The PC's own words for the kind.
  const py = readRepo("backend/jarvis_standby_schedule.py");
  assert.ok(py.includes('"standby schedule"')
    && py.includes('edges=("on standby", "awake", ", if the schedule put it on standby")'));
});

/* ── Snooze and named lists: the words and the reading ────────────────── */

const WENT = [{ id: "s00000000c1", kind: "alarm", text: "", state: "fired", repeats: false,
  went_off_at: "07:00", fired_at: NOW - 60 }];
const LISTED = [
  { id: "s00000000d1", kind: "todo", text: "milk", state: "active", list: "shopping" },
  { id: "s00000000d2", kind: "todo", text: "eggs", state: "active", list: "shopping" },
  { id: "s00000000d3", kind: "todo", text: "post the letter", state: "active", list: "" },
];
const LISTS = [{ name: "shopping", title: "Shopping list", open: 2 }];

await check("snooze and named lists: both apps' words, and the PC's", async () => {
  const kt = readRepo("jarvis-client/app/src/main/java/com/jarvis/client/net/Schedule.kt")
    .replace(/"\s*\+\s*\n?\s*"/g, "");
  for (const words of [WENT_OFF_TITLE, WENT_OFF_DETAIL, SNOOZE_LABEL, LISTS_NOTE, CLEAR_LIST_LABEL,
    HIDDEN_LIST_TITLE]) {
    assert.ok(kt.includes(`"${words.replace(/"/g, '\\"')}"`), `the phone does not say: ${words}`);
  }
  assert.ok(kt.includes(`const val SNOOZE_SECONDS = ${SNOOZE_SECONDS}`));
  const html = read("src/brain.html");
  assert.ok(html.includes(`>${WENT_OFF_TITLE}</h3>`) && html.includes(`>${WENT_OFF_DETAIL}</p>`));
  assert.ok(html.includes(`>${LISTS_NOTE}</p>`));
  const rs = read("src-tauri/src/brain/schedule.rs");
  assert.ok(rs.includes(`SNOOZE_LABEL: &str = "${SNOOZE_LABEL}"`));
  assert.ok(rs.includes(`SNOOZE_SECONDS: f64 = ${SNOOZE_SECONDS}.0`));
  const py = readRepo("backend/jarvis_schedule.py");
  assert.ok(py.includes(`SNOOZE_DEFAULT = ${SNOOZE_SECONDS}.0`));
  assert.ok(py.includes('DEFAULT_LIST_TITLE = "To-do list"'));
  // "Clear the shopping list" said to Jarvis points here, by this button's name.
  assert.ok(readRepo("backend/jarvis_quick.py").includes(CLEAR_LIST_LABEL));
  assert.equal(clearListQuestion("Shopping list", 3),
    "Clear the shopping list? This deletes all 3 items on it, and cannot be undone.");
  assert.equal(clearListQuestion("Packing list", 1),
    "Clear the packing list? This deletes all 1 item on it, and cannot be undone.");
  assert.equal(addPlaceholder("Shopping list"), "Add to the shopping list");
  assert.equal(addPlaceholder("To-do list"), "Add to the to-do list");
  // A fired entry can be CLEARED as well as snoozed (DEF-008, the owner's
  // decision of 2026-10-13). The second button is the same one action every
  // other row offers - "Delete", never a second word for it, and never
  // "clear", which in this module means a whole list (CLEAR_LIST_LABEL).
  assert.deepEqual([...WENT_OFF_ACTIONS], ["snooze", "delete"]);
  // ONE action name, ONE label, wherever it is drawn: the went-off row and
  // every live row go through the same labelOf, so Delete reads "Delete"
  // here too - and nothing on this row is worded "Clear", which in this
  // module means a whole named list (CLEAR_LIST_LABEL).
  assert.equal(labelOf("snooze"), SNOOZE_LABEL);
  assert.equal(labelOf("delete"), DELETE_LABEL);
  assert.notEqual(labelOf("delete"), CLEAR_LIST_LABEL);
  for (const action of WENT_OFF_ACTIONS) {
    assert.ok(labelOf(action) && labelOf(action) !== action, `no label for ${action}`);
  }
  // The phone's list is this list, word for word: one action name, one set of
  // buttons, in the same order, on both sides (Schedule.kt).
  const phoneList = /val WENT_OFF_ACTIONS = listOf\(([^)]*)\)/.exec(
    readRepo("jarvis-client/app/src/main/java/com/jarvis/client/net/Schedule.kt"));
  assert.ok(phoneList, "the phone has no WENT_OFF_ACTIONS");
  assert.deepEqual(phoneList[1].split(",").map((s) => s.trim().replace(/^"|"$/g, "")),
    [...WENT_OFF_ACTIONS], "the phone's went-off buttons are not the desktop's");
});

await check("reading: what went off, the lists, and which items are on which", async () => {
  const v = readSchedule({ jobs: [], todo: LISTED, went_off: WENT, lists: LISTS });
  assert.equal(v.wentOff.length, 1);
  assert.deepEqual(wentOffMeta(v.wentOff[0]), ["Went off at 07:00"]);
  assert.deepEqual(wentOffMeta({ ...v.wentOff[0], missed: "missed at 07:00" }),
    ["Went off at 07:00 (late - the PC was off or asleep)"]);
  assert.deepEqual(todoItems(v).map((j) => j.text), ["post the letter"]);
  const lists = namedLists(v);
  assert.equal(lists.length, 1);
  assert.equal(lists[0].title, "Shopping list");
  assert.deepEqual(lists[0].items.map((j) => j.text), ["milk", "eggs"]);
  assert.equal(tagOf({ kind: "alarm", snoozed: true }), "alarm, snoozed");
  assert.equal(tagOf({ kind: "reminder", repeats: true }), "reminder, repeats");
  const old = readSchedule({ jobs: [], todo: [] });
  assert.deepEqual([old.wentOff, old.lists], [[], []], "an older PC is read as nothing new");
  const hid = namedLists(readSchedule({ jobs: [], todo: LISTED.map((j) => ({ ...j, list: j.list ? "hidden-1" : "" })),
    lists: [{ name: "hidden-1", title: "", open: 2 }], hidden: true }));
  assert.equal(hid[0].title, HIDDEN_LIST_TITLE);
});

await check("\"tell me when\": its words in both apps, its row, and ringing", async () => {
  const kt = readRepo("jarvis-client/app/src/main/java/com/jarvis/client/net/Schedule.kt")
    .replace(/"\s*\+\s*\n?\s*"/g, "");
  for (const words of [TELLME_TITLE, TELLME_HINT, TELLME_LOCK_SCREEN]) {
    assert.ok(kt.includes(`"${words.replace(/"/g, '\\"')}"`), `the phone does not say: ${words}`);
  }
  assert.ok(read("src/brain.html").includes(`>${TELLME_HINT}</p>`));
  assert.ok(read("src-tauri/src/brain/schedule.rs").includes(`"${TELLME_LOCK_SCREEN}"`));
  // A watch that cannot look (2026-09-28): the same generic words on the
  // phone, in the Rust toast and on the PC (jarvis_tellme.BROKEN_LOCK_SCREEN).
  const esc = `"${TELLME_BROKEN_LOCK_SCREEN.replace(/"/g, '\\"')}"`;
  assert.ok(kt.includes(esc), "the phone's broken-watch words");
  assert.ok(read("src-tauri/src/brain/schedule.rs").includes(esc), "the toast's broken-watch words");
  assert.ok(readRepo("backend/jarvis_tellme.py").includes(`BROKEN_LOCK_SCREEN = ${esc}`),
    "the PC's broken-watch words");
  const job = { id: "s00000000bb", kind: "tellme", text: "an email from Alex arrives",
    state: "active", due: NOW + 300, when: "12:05 today", repeats: true,
    repeat: "every 5 minutes", urgent: true,
    note: "Until Sunday 25 October at 12:00, or the first time it happens. Urgent: rings until you look." };
  const v = readSchedule({ jobs: [job], todo: [] });
  assert.equal(titleOf(v.jobs[0]), "When an email from Alex arrives");
  assert.equal(titleOf({ ...v.jobs[0], hidden: true, text: "" }), TELLME_TITLE);
  assert.equal(tagOf(v.jobs[0]), "tell me when, urgent");
  assert.equal(tagOf({ ...v.jobs[0], urgent: false }), "tell me when");
  assert.deepEqual(metaOf(v.jobs[0]), ["Looks every 5 minutes", job.note]);
  assert.deepEqual(metaOf({ ...v.jobs[0], state: "paused" }), ["Looks every 5 minutes", "Paused",
    job.note]);
  assert.deepEqual(actionsOf(v.jobs[0]), ["pause", "delete"]);
  assert.equal(tagOf(readSchedule({ jobs: JOBS, todo: [] }).jobs[2]), "reminder, repeats");
  // Said aloud: a timer going off, only while listening hands-free. The frame
  // now carries the firing's own absolute time (`fired_at`) - an `age_s` on
  // the event would always read 0, and this test used to inject it by hand,
  // so it never exercised a real frame (2026-11-24).
  const nowS = Math.floor(Date.now() / 1000);
  const fired = { kind: "schedule",
    data: { id: "s0000000001", kind: "timer", state: "fired", fired_at: nowS } };
  assert.equal(aloudFor(fired, true), TIMER_ALOUD);
  assert.equal(aloudFor({ ...fired, data: { ...fired.data, fired_at: nowS - 601 } }, true), null);
  assert.equal(aloudFor({ ...fired, data: { ...fired.data, fired_at: nowS - 60 } }, true), TIMER_ALOUD);
  // A frame with no time at all is an older backend's event: still spoken.
  assert.equal(aloudFor({ kind: "schedule",
    data: { id: "s0000000001", kind: "timer", state: "fired" } }, true), TIMER_ALOUD);
  assert.equal(aloudFor(fired, false), null);
  assert.equal(aloudFor({ ...fired, data: { ...fired.data, kind: "reminder" } }, true), null);
  assert.equal(aloudFor({ ...fired, data: { ...fired.data, state: "changed" } }, true), null);
  assert.equal(aloudFor({ kind: "step", data: {} }, true), null);
  const main = read("src/main.js");
  assert.match(main, /const aloud = aloudFor\(frame, state\.autoListening\);/);
  // The Rust: a match toasts by id, generic words when locked, rings when urgent.
  const stream = read("src-tauri/src/stream.rs");
  assert.match(stream, /"schedule" if event\.data\["state"\]\.as_str\(\) == Some\("matched"\) =>/);
  assert.match(stream, /spawn\(crate::brain::schedule::toast_matched\(/);
  const rs = read("src-tauri/src/brain/schedule.rs");
  const fnm = rs.slice(rs.indexOf("pub async fn toast_matched("));
  const body = fnm.slice(0, fnm.indexOf("\n}\n"));
  assert.match(body, /read_job\(/);
  assert.match(body, /security\.app_lock \|\| crate::lock::private_hidden/);
  assert.match(body, /first_time\(/);
  assert.match(body, /rings\("tellme", &data\)/);
  assert.match(rs, /kind == "alarm"\s*\|\| \(kind == "tellme"/);
  const toast = read("src-tauri/src/winrt_toast.rs");
  assert.match(toast, /scenario="alarm"/);
  assert.match(toast, /Notification\.Looping\.Alarm" loop="true"/);
});

/* ── The Brain window ─────────────────────────────────────────────────── */

const { base, close } = await K.serve();
const browser = await K.launch();
const SIZE = { width: 1180, height: 900 };

async function workTab(data = {}) {
  const page = await K.open(browser, base, "brain.html", data, SIZE);
  await page.locator("#tab-tasks").click();
  await page.locator('[data-part-pick="scheduled"]').click();
  await page.waitForTimeout(500);
  return page;
}

await check("the section: title, its line, every job with its own buttons, and the to-do list", async () => {
  const page = await workTab({ schedule: { jobs: JOBS, todo: TODO } });
  const card = page.locator("#coming-up-card");
  const title = (await card.locator("h2").textContent()).trim();
  const note = await card.locator(".note").first().innerText();
  const rows = await page.locator("#coming-up .row-item").allInnerTexts();
  const buttons = [];
  const items = page.locator("#coming-up .row-item");
  for (let i = 0; i < await items.count(); i++) buttons.push(await items.nth(i).locator("button").allInnerTexts());
  const todo = await page.locator("#todo-list .row-item").allInnerTexts();
  const todoButtons = await page.locator("#todo-list .row-item button").allInnerTexts();
  const everyButton = await page.locator("#coming-up-card button").allInnerTexts();
  await page.close();
  assert.equal(title, COMING_UP_TITLE);
  assert.equal(note, COMING_UP_DETAIL);
  assert.equal(rows.length, 4);
  assert.match(rows[0], /pasta timer/);
  assert.match(rows[0], /\d+:\d\d left/);
  assert.match(rows[1], /07:00 tomorrow/);
  assert.match(rows[2], /every weekday/);
  assert.match(rows[3], new RegExp(WAITING.replace(/[.]/g, "\\.")));
  // The first row is a TIMER: +5 minutes is the one action the PC allows only
  // for a timer (jarvis_schedule.act), so only that row offers it.
  assert.deepEqual(buttons, [["+5 minutes", "Pause", "Delete"], ["Pause", "Delete"],
    ["Pause", "Delete"], ["Delete"]]);
  assert.equal(todo.length, 1);
  assert.match(todo[0], /buy milk/);
  assert.deepEqual(todoButtons, ["Done", "Delete", HELP_LABEL]);
  for (const b of everyButton) {
    assert.doesNotMatch(b, /\ball\b|clear|everything/i, `a bulk control: ${b}`);
  }
});

await check("a \"tell me when\" is a row with Pause and Delete, and the hint says how to set one up", async () => {
  const tell = { id: "s00000000bb", kind: "tellme", text: "an email from Alex arrives",
    state: "active", due: NOW + 300, repeats: true, repeat: "every 5 minutes", urgent: true,
    note: "Until Sunday 25 October at 12:00, or the first time it happens." };
  const page = await workTab({ schedule: { jobs: [tell], todo: [] } });
  const first = page.locator("#coming-up .row-item").first();
  const row = await first.textContent();
  const tag = await first.locator(".row-tag").textContent();
  const buttons = await first.locator("button").allInnerTexts();
  const hint = await page.locator("#tellme-hint").innerText();
  await page.close();
  assert.ok(row.includes("When an email from Alex arrives"), row);
  assert.equal(tag, "tell me when, urgent");
  assert.ok(row.includes("Looks every 5 minutes"), row);
  assert.deepEqual(buttons.map((b) => b.trim()), ["Pause", "Delete"]);
  assert.equal(hint.trim(), TELLME_HINT);
});

await check("a reminder for next time is a row with Delete only, its subject hidden with the words", async () => {
  const job = { id: "s00000000cc", kind: "nexttime", text: "ask about the bill",
    about: "the dentist", state: "active", due: NOW + 90 * 86400, repeats: false,
    when: "until Sunday 27 December", note: "Waits for you to talk about it." };
  const v = readSchedule({ jobs: [job], todo: [] });
  assert.equal(titleOf(v.jobs[0]), "ask about the bill");
  assert.equal(tagOf(v.jobs[0]), "next time");
  assert.deepEqual(metaOf(v.jobs[0]), [nextTimeAbout("the dentist"), "until Sunday 27 December",
    "Waits for you to talk about it."]);
  assert.deepEqual(actionsOf(v.jobs[0]), ["delete"]);
  const hidden = { ...v.jobs[0], hidden: true, text: "", about: "" };
  assert.equal(titleOf(hidden), NEXT_TIME_TITLE);
  assert.ok(!metaOf(hidden).join(" ").includes("dentist"));
  // The words, both apps and the PC's own (jarvis_next_time.py).
  assert.ok(read("src/brain.html").includes(`>${NEXT_TIME_HINT}</p>`));
  const kt = readRepo("jarvis-client/app/src/main/java/com/jarvis/client/net/Schedule.kt")
    .replace(/"\s*\+\s*\n?\s*"/g, "");
  for (const words of [NEXT_TIME_TITLE, NEXT_TIME_HINT]) {
    assert.ok(kt.includes(`"${words.replace(/"/g, '\\"')}"`), `the phone does not say: ${words}`);
  }
  assert.ok(readRepo("backend/jarvis_next_time.py").includes(`LIST_TITLE = "${NEXT_TIME_TITLE}"`));
  const page = await workTab({ schedule: { jobs: [job], todo: [] } });
  const first = page.locator("#coming-up .row-item").first();
  const row = await first.textContent();
  const buttons = await first.locator("button").allInnerTexts();
  await page.close();
  assert.ok(row.includes("ask about the bill") && row.includes("the dentist"), row);
  assert.deepEqual(buttons.map((b) => b.trim()), ["Delete"]);
});

await check("a timer counts down on its own, once a second", async () => {
  const page = await workTab({ schedule: { jobs: [JOBS[0]], todo: [] } });
  const first = await page.locator("#coming-up .row-item .countdown").innerText();
  await page.waitForTimeout(2200);
  const later = await page.locator("#coming-up .row-item .countdown").innerText();
  await page.close();
  assert.notEqual(first, later, `${first} did not move`);
});

await check("a tap sends ONE change for that id, asks nothing, and the list reads again", async () => {
  const page = await workTab({ schedule: { jobs: JOBS, todo: TODO } });
  let asked = false;
  page.on("dialog", (d) => { asked = true; d.dismiss(); });
  await page.locator("#coming-up .row-item").nth(1).getByRole("button", { name: "Delete" }).click();
  await page.waitForTimeout(500);
  await page.locator("#todo-list .row-item").first().getByRole("button", { name: "Done" }).click();
  await page.waitForTimeout(500);
  await page.locator("#coming-up .row-item").first().getByRole("button", { name: "Pause" }).click();
  await page.waitForTimeout(500);
  const sent = await page.evaluate(() => window.__scheduleCalls);
  const rows = await page.locator("#coming-up .row-item").count();
  const todo = await page.locator("#todo-list").innerText();
  const firstButtons = await page.locator("#coming-up .row-item").first().locator("button").allInnerTexts();
  await page.close();
  assert.equal(asked, false, "a change asked a question");
  assert.deepEqual(sent, [
    { cmd: "brain_schedule_act", id: "s0000000002", action: "delete" },
    { cmd: "brain_schedule_act", id: "s0000000005", action: "done" },
    { cmd: "brain_schedule_act", id: "s0000000001", action: "pause" },
  ]);
  assert.equal(rows, 3);
  assert.match(todo, new RegExp(EMPTY_TODO.replace(/[.]/g, "\\.")));
  assert.deepEqual(firstButtons, ["+5 minutes", "Resume", "Delete"]);
});

await check("a to-do item is added in the owner's words, one at a time", async () => {
  const page = await workTab({ schedule: { jobs: [], todo: [] } });
  await page.locator("#todo-text").fill("post the letter");
  await page.locator("#todo-add").click();
  await page.waitForTimeout(500);
  const sent = await page.evaluate(() => window.__scheduleCalls);
  const todo = await page.locator("#todo-list").innerText();
  const empty = await page.locator("#coming-up").innerText();
  await page.close();
  assert.deepEqual(sent, [{ cmd: "brain_schedule_add_todo", text: "post the letter" }]);
  assert.match(todo, /post the letter/);
  assert.equal(empty.trim(), EMPTY_JOBS);
});

await check("on a stale link every change is greyed", async () => {
  const page = await workTab({ schedule: { jobs: JOBS, todo: TODO }, link: { stale: true } });
  // "Help with this" only fills the chat box (it changes nothing on the PC), so
  // it is the one button that stays on a stale link.
  const disabled = await page.locator("#coming-up-card .row-item button").evaluateAll(
    (bs, help) => bs.filter((b) => b.textContent.trim() !== help).map((b) => b.disabled), HELP_LABEL);
  const add = await page.locator("#todo-add").isDisabled();
  await page.close();
  assert.ok(disabled.length > 0 && disabled.every(Boolean), `${disabled}`);
  assert.equal(add, true, "Add was offered on a stale link");
});

await check("the words are hidden with the private lists; the times stay", async () => {
  const page = await workTab({ schedule: { jobs: JOBS, todo: TODO }, security: { hidden: true } });
  const text = await page.locator("#coming-up-card").innerText();
  await page.close();
  assert.doesNotMatch(text, /pasta|pills|stretch|milk/);
  assert.match(text, /07:00 tomorrow/);
  assert.match(text, /Hidden until Windows Hello/);
});

await check("a PC without the scheduler: the section says so", async () => {
  const page = await workTab({});
  const text = await page.locator("#coming-up").innerText();
  const form = await page.locator("#todo-form").isHidden();
  await page.close();
  assert.equal(text.trim(), SCHEDULE_MISSING);
  assert.equal(form, true);
});

await check("a `schedule` event reads the list again", async () => {
  const page = await workTab({ schedule: { jobs: JOBS, todo: TODO } });
  const before = await page.evaluate(() => window.__schedule.reads);
  await page.evaluate(() => window.__emit("jarvis-event",
    { kind: "schedule", id: 9, data: { id: "s0000000001", kind: "timer", state: "fired", late: false } }));
  await page.waitForTimeout(400);
  const after = await page.evaluate(() => window.__schedule.reads);
  await page.close();
  assert.ok(after > before, `${before} -> ${after}`);
});

await check("the standby schedule: two times, Set up, ONE request, then its row", async () => {
  const page = await workTab({ schedule: { jobs: [JOBS[0]], todo: [] } });
  const formShown = await page.locator("#standby-form").isVisible();
  const setHidden = await page.locator("#standby-is-set").isHidden();
  const start = await page.locator("#standby-start").inputValue();
  const end = await page.locator("#standby-end").inputValue();
  let asked = false;
  page.on("dialog", (d) => { asked = true; d.dismiss(); });
  await page.locator("#standby-start").fill("23:30");
  await page.locator("#standby-end").fill("06:45");
  await page.locator("#standby-add").click();
  await page.waitForTimeout(600);
  const sent = await page.evaluate(() => window.__scheduleCalls);
  const rows = await page.locator("#coming-up .row-item").allInnerTexts();
  const buttons = await page.locator("#coming-up .row-item").nth(1).locator("button").allInnerTexts();
  const formAfter = await page.locator("#standby-form").isHidden();
  const setAfter = await page.locator("#standby-is-set").isVisible();
  await page.close();
  assert.equal(formShown && setHidden, true, "the form was not offered");
  assert.equal(start, "01:00");
  assert.equal(end, "07:00");
  assert.equal(asked, false, "Set up asked a question in the app - the card on the PC is the question");
  assert.deepEqual(sent, [{ cmd: "brain_schedule_add_standby", start: "23:30", end: "06:45" }]);
  assert.equal(rows.length, 2);
  assert.match(rows[1], new RegExp(STANDBY_TITLE));
  assert.match(rows[1], /every day from 23:30 to 06:45/);
  assert.match(rows[1], new RegExp(WAITING.replace(/[.]/g, "\\.")));
  assert.deepEqual(buttons, ["Delete"]);
  assert.equal(formAfter && setAfter, true, "a second standby schedule was offered");
});

await check("the standby schedule is held on a stale link, and says how it last went", async () => {
  const job = { id: "s00000000aa", kind: "standby", text: "", state: "active", due: NOW + 60,
    left: 60, when: "awake at 07:00 today, if the schedule put it on standby", repeats: true, repeat: "every day from 01:00 to 07:00",
    note: "Skipped standby at 01:00: a task was running, and standby would unload the model it uses." };
  const stale = await workTab({ schedule: { jobs: [], todo: [] }, link: { stale: true } });
  const disabled = await stale.locator("#standby-add").isDisabled();
  await stale.close();
  assert.equal(disabled, true, "Set up was offered on a stale link");
  const page = await workTab({ schedule: { jobs: [job], todo: [] }, security: { hidden: true } });
  const text = await page.locator("#coming-up").innerText();
  const buttons = await page.locator("#coming-up .row-item").first().locator("button").allInnerTexts();
  await page.close();
  assert.match(text, new RegExp(STANDBY_TITLE));
  assert.match(text, /Skipped standby at 01:00/);
  assert.match(text, /next: awake at 07:00 today, if the schedule put it on standby/);
  assert.deepEqual(buttons, ["Pause", "Delete"]);
});

await check("Just went off: Snooze is ONE change for that id, ten minutes, asking nothing", async () => {
  const page = await workTab({ schedule: { jobs: [], todo: [], went_off: WENT } });
  const shown = await page.locator("#went-off-part").isVisible();
  const title = await page.locator("#went-off-part h3").innerText();
  const text = await page.locator("#went-off").innerText();
  const first = page.locator("#went-off .row-item").first();
  // Two buttons, in the same order and with the same words as every other
  // row's: Snooze, then Delete. Delete is the danger one and is NOT a
  // "clear" - this module's Clear list means a whole named list.
  const buttons = (await first.locator("button").allInnerTexts()).map((b) => b.trim());
  const danger = await first.locator("button.danger").allInnerTexts();
  let asked = false;
  page.on("dialog", (d) => { asked = true; d.dismiss(); });
  await first.getByRole("button", { name: SNOOZE_LABEL }).click();
  await page.waitForTimeout(500);
  const sent = await page.evaluate(() => window.__scheduleCalls);
  const after = await page.locator("#went-off-part").isHidden();
  const rows = await page.locator("#coming-up .row-item").allInnerTexts();
  await page.close();
  assert.equal(shown, true, "Just went off was not shown");
  assert.equal(title.trim().toLowerCase(), WENT_OFF_TITLE.toLowerCase());
  assert.match(text, /Went off at 07:00/);
  assert.deepEqual(buttons, [SNOOZE_LABEL, DELETE_LABEL]);
  assert.deepEqual(danger.map((b) => b.trim()), [DELETE_LABEL]);
  assert.equal(asked, false, "Snooze asked a question");
  assert.deepEqual(sent, [{ cmd: "brain_schedule_act", id: "s00000000c1", action: "snooze",
    seconds: SNOOZE_SECONDS }]);
  assert.equal(after, true, "it stayed under Just went off");
  assert.equal(rows.length, 1);
  assert.match(rows[0], /snoozed/i);
});

await check("Just went off: Delete clears a fired entry, ONE change for that id, asking nothing", async () => {
  // DEF-008, the owner's decision of 2026-10-13: before this the row's only
  // way out was to wait an hour for it to age out. The button sends the same
  // `delete` every other row sends - no card and no "are you sure?" - and the
  // PC takes the entry out of "Just went off" with it.
  const page = await workTab({ schedule: { jobs: [], todo: [], went_off: WENT } });
  const shown = await page.locator("#went-off-part").isVisible();
  let asked = false;
  page.on("dialog", (d) => { asked = true; d.dismiss(); });
  await page.locator("#went-off .row-item").first().getByRole("button", { name: DELETE_LABEL }).click();
  await page.waitForTimeout(600);
  const sent = await page.evaluate(() => window.__scheduleCalls);
  const rows = await page.locator("#coming-up .row-item").count();
  const part = await page.locator("#went-off-part").isHidden();
  await page.close();
  assert.equal(shown, true, "Just went off was not shown");
  assert.equal(asked, false, "Delete asked a question");
  assert.deepEqual(sent, [{ cmd: "brain_schedule_act", id: "s00000000c1", action: "delete" }]);
  assert.equal(rows, 0, "the fired entry was still listed");
  assert.equal(part, true, "Just went off was left up with nothing in it");
});

await check("nothing went off: the part is not shown", async () => {
  const page = await workTab({ schedule: { jobs: JOBS, todo: TODO } });
  const hidden = await page.locator("#went-off-part").isHidden();
  await page.close();
  assert.equal(hidden, true);
});

await check("a named list: its heading, its items, its own Add, and Clear list asks first", async () => {
  const page = await workTab({ schedule: { jobs: [], todo: LISTED, lists: LISTS } });
  const heading = await page.locator("#named-lists h3").allInnerTexts();
  const items = await page.locator("#named-lists .row-item").allInnerTexts();
  const todo = await page.locator("#todo-list .row-item").allInnerTexts();
  const placeholder = await page.locator("#named-lists input").getAttribute("placeholder");
  const todoButtons = await page.locator("#todo-list, #todo-form").locator("button").allInnerTexts();
  await page.locator("#named-lists input").fill("bread");
  await page.locator("#named-lists").getByRole("button", { name: "Add" }).click();
  await page.waitForTimeout(500);
  // No: nothing is sent.
  const questions = [];
  page.once("dialog", (d) => { questions.push(d.message()); d.dismiss(); });
  await page.locator("#named-lists").getByRole("button", { name: CLEAR_LIST_LABEL }).click();
  await page.waitForTimeout(400);
  const afterNo = await page.evaluate(() => window.__scheduleCalls.length);
  // Yes: ONE request with the list and the count shown.
  page.once("dialog", (d) => { questions.push(d.message()); d.accept(); });
  await page.locator("#named-lists").getByRole("button", { name: CLEAR_LIST_LABEL }).click();
  await page.waitForTimeout(600);
  const sent = await page.evaluate(() => window.__scheduleCalls);
  const left = await page.locator("#named-lists .row-item").count();
  await page.close();
  assert.deepEqual(heading.map((h) => h.trim().toLowerCase()), ["shopping list"]);
  assert.equal(items.length, 2);
  assert.match(items[0], /milk/);
  assert.deepEqual(todo.length, 1, "a shopping item showed on the to-do list");
  assert.equal(placeholder, "Add to the shopping list");
  assert.ok(!todoButtons.some((b) => /clear/i.test(b)), "the to-do list has a Clear");
  assert.deepEqual(questions, [clearListQuestion("Shopping list", 3), clearListQuestion("Shopping list", 3)]);
  assert.equal(afterNo, 1, "a no still cleared");
  assert.deepEqual(sent, [
    { cmd: "brain_schedule_add_todo", text: "bread", list: "shopping" },
    { cmd: "brain_schedule_clear_list", list: "shopping", count: 3 },
  ]);
  assert.equal(left, 0);
});

await check("on a stale link Snooze, Delete on a fired entry, a list's Add and Clear list are greyed", async () => {
  const page = await workTab({ schedule: { jobs: [], todo: LISTED, lists: LISTS, went_off: WENT },
    link: { stale: true } });
  const wentOff = await page.locator("#went-off button").evaluateAll((bs) => bs.map((b) => b.disabled));
  const labels = (await page.locator("#went-off button").allInnerTexts()).map((b) => b.trim());
  // Help with this only fills the chat box, so it stays on a stale link.
  const lists = await page.locator("#named-lists button").evaluateAll(
    (bs, help) => bs.filter((b) => b.textContent.trim() !== help).map((b) => b.disabled), HELP_LABEL);
  await page.close();
  assert.deepEqual(labels, [SNOOZE_LABEL, DELETE_LABEL]);
  assert.ok(wentOff.length === 2 && wentOff.every(Boolean), `${wentOff}`);
  assert.ok(lists.length >= 2 && lists.every(Boolean), `${lists}`);
});

await check("hidden: no list names, no words, no Add and no Clear list", async () => {
  const page = await workTab({ schedule: { jobs: [], todo: LISTED, lists: LISTS, went_off:
    [{ ...WENT[0], kind: "reminder", text: "see Dr Patel" }] }, security: { hidden: true } });
  const text = await page.locator("#coming-up-card").innerText();
  const buttons = await page.locator("#named-lists button").allInnerTexts();
  await page.close();
  assert.doesNotMatch(text, /shopping|milk|eggs|letter|Patel/i);
  assert.match(text, /\(hidden\) list/i);
  assert.deepEqual(buttons.filter((b) => /clear|add/i.test(b)), []);
});

await check("an answer made without the model shows the Done line", async () => {
  const route = (r) => "\u001fjarvis-route:" + JSON.stringify(r);
  const page = await K.open(browser, base, "index.html", {
    chatReplies: [[route({ where: "local", lane: "no AI model", quick: "timer_set",
      injected_facts: 0, injected_ids: [] }), "Timer set for 10 minutes."],
    [route({ where: "local", lane: "qwen3:8b" }), "Hello."]],
  }, { width: 760, height: 620 });
  await page.locator("#prompt").fill("set a timer for 10 minutes");
  await page.keyboard.press("Enter");
  await page.waitForTimeout(700);
  const note = await page.locator("#answer-memory-note").innerText();
  await page.locator("#prompt").fill("hello");
  await page.keyboard.press("Enter");
  await page.waitForTimeout(700);
  const note2 = await page.locator("#answer-memory-note").isHidden();
  await page.close();
  assert.equal(note.trim(), DONE_LINE);
  assert.equal(note2, true, "the Done line stayed on an ordinary answer");
});

/* ── "Help with this" on a to-do item (2026-12-02) ───────────────────── */

await check("Help with this: the words, the cap, and what has nothing to ask about", async () => {
  assert.equal(HELP_LABEL, "Help with this");
  assert.equal(helpWords({ kind: "todo", text: "  post   the letter " }), `${HELP_PREFIX}post the letter`);
  const long = helpWords({ kind: "todo", text: "a".repeat(500) });
  assert.equal(long.length, HELP_PREFIX.length + 300, "cut at 300 characters");
  assert.equal(helpWords({ kind: "todo", text: "   " }), "", "an empty item has nothing to ask");
  assert.equal(helpWords({ kind: "timer", text: "tea" }), "", "only a to-do item is asked about");
  assert.equal(helpWords(null), "");
});

await check("Help with this: sends nothing, only the Brain may ask, and the chat window listens", async () => {
  const rs = read("src-tauri/src/brain/schedule.rs");
  const f = rs.slice(rs.indexOf("pub fn brain_help_with_todo("));
  const body = f.slice(0, f.indexOf("\n}\n"));
  assert.match(body, /emit_to\(crate::HUD_LABEL, crate::events::PREFILL_CHAT/, "emits to the chat window only");
  assert.doesNotMatch(body, /post\(|require_link_live|emit\(|emit_all/, "no write, no broadcast");
  assert.match(read("src-tauri/build.rs"), /"brain_help_with_todo"/);
  assert.match(read("src-tauri/src/lib.rs"), /brain::schedule::brain_help_with_todo,/);
  const sets = read("src-tauri/permissions/surfaces.toml").split("[[set]]").slice(1);
  const holders = sets.filter((x) => x.includes('"allow-brain-help-with-todo"'))
    .map((x) => x.match(/identifier = "([^"]+)"/)[1]);
  assert.deepEqual(holders, ["brain-schedule"]);
  const hud = read("src/jarvis_hud.html");
  const at = hud.indexOf('listen("prefill-chat"');
  assert.ok(at > 0, "the chat window listens for the words");
  const listener = hud.slice(at, at + 900);
  assert.match(listener, /box\.value = /);
  assert.doesNotMatch(listener, /\.click\(|submit|send\(/, "it never sends the words");
  assert.equal(read("src/jarvis_hud.html"), readRepo("jarvis-backend/jarvis_hud.html"), "the base copy is the same");
});

/* ── CONTROL: the Rust ────────────────────────────────────────────────── */

await check("CONTROL: toasts on fired only, words by id, lock-screen words while locked; Brain only", async () => {
  const stream = read("src-tauri/src/stream.rs");
  assert.match(stream, /"schedule" if event\.data\["state"\]\.as_str\(\) == Some\("fired"\) =>/);
  assert.match(stream, /spawn\(crate::brain::schedule::toast_fired\(/);
  const rs = read("src-tauri/src/brain/schedule.rs");
  const toast = rs.slice(rs.indexOf("pub async fn toast_fired("));
  const body = toast.slice(0, toast.indexOf("\n}\n"));
  assert.ok(body.indexOf("wants_toast(&data)") >= 0
    && body.indexOf("wants_toast(&data)") < body.indexOf("read_job("),
    "a kind that notifies nobody (the standby schedule at 01:00) would still be toasted");
  assert.match(body, /security\.app_lock \|\| crate::lock::private_hidden/);
  assert.match(body, /first_time\(/, "a replayed event could toast twice");
  for (const cmd of ["brain_schedule_act", "brain_schedule_add_todo", "brain_schedule_add_standby",
    "brain_schedule_clear_list"]) {
    const f = rs.slice(rs.indexOf(`pub async fn ${cmd}(`));
    const b = f.slice(0, f.indexOf("\n}\n"));
    assert.ok(b.indexOf("require_link_live") >= 0 && b.indexOf("require_link_live") < b.indexOf("post("),
      `${cmd} is not held on a stale link`);
  }
  const list = rs.slice(rs.indexOf("pub async fn brain_schedule("));
  assert.match(list.slice(0, list.indexOf("\n}\n")), /private_hidden/);
  for (const cmd of ["brain_schedule", "brain_schedule_act", "brain_schedule_add_todo",
    "brain_schedule_add_standby", "brain_schedule_clear_list"]) {
    assert.match(read("src-tauri/build.rs"), new RegExp(`"${cmd}"`));
    assert.match(read("src-tauri/src/lib.rs"), new RegExp(`brain::schedule::${cmd},`));
    const sets = read("src-tauri/permissions/surfaces.toml").split("[[set]]").slice(1);
    const holders = sets.filter((s) => s.includes(`"allow-${cmd.replace(/_/g, "-")}"`))
      .map((s) => s.match(/identifier = "([^"]+)"/)[1]);
    assert.deepEqual(holders, ["brain-schedule"], cmd);
  }
  const caps = JSON.parse(read("src-tauri/capabilities/brain.json")).permissions;
  assert.ok(caps.includes("brain-schedule"));
  for (const other of ["quickbar", "widget", "hud", "settings", "faces", "floating", "onboarding"]) {
    const c = read(`src-tauri/capabilities/${other}.json`);
    assert.ok(!c.includes("brain-schedule"), `${other} holds brain-schedule`);
  }
  // Phase 2 (2026-10-22): the six one-job actions stay, and the three new
  // verbs are named too (one job still - never "all" or a list).
  const actionsConst = rs.slice(rs.indexOf("pub(crate) const ACTIONS"), rs.indexOf("];", rs.indexOf("pub(crate) const ACTIONS")));
  for (const action of ["pause", "resume", "delete", "done", "add_time", "snooze",
    "edit", "move", "reorder"]) {
    assert.ok(actionsConst.includes(`"${action}"`), `ACTIONS lost ${action}`);
  }
  // The toast's Snooze: only for the kinds that can be snoozed, and the
  // relaunch lands in one snooze held on a stale link.
  const toastBody = rs.slice(rs.indexOf("pub async fn toast_fired("));
  assert.match(toastBody.slice(0, toastBody.indexOf("\n}\n")), /SNOOZABLE\s*\.contains/);
  const fromToast = rs.slice(rs.indexOf("pub(crate) async fn snooze_from_toast("));
  const ft = fromToast.slice(0, fromToast.indexOf("\n}\n"));
  assert.ok(ft.indexOf("require_link_live") >= 0 && ft.indexOf("require_link_live") < ft.indexOf("post("),
    "a toast's Snooze is not held on a stale link");
  const lib = read("src-tauri/src/lib.rs");
  assert.match(lib, /winrt_toast::snooze_id_from_argv\(&_argv\)/);
  assert.match(lib, /winrt_toast::snooze_at_startup\(&handle\)/);
});

await check("the review decks' daily job is named plainly and offers no Pause or Delete", async () => {
  const job = readSchedule({ jobs: [{ id: "s00000000c1", kind: "review", text: "", state: "active",
    repeats: true, repeat: "every day at 04:00", note: "3 cards ready" }], todo: [] }).jobs[0];
  assert.deepEqual(actionsOf(job), []);
  assert.equal(tagOf(job), "card review, repeats");
  assert.equal(titleOf(job), "Card review");
  assert.ok(metaOf(job).includes("3 cards ready"));
  // the phone says the same
  const kt = readRepo("jarvis-client/app/src/main/java/com/jarvis/client/net/Schedule.kt");
  assert.ok(kt.includes('"review" -> "card review"') && kt.includes('REVIEW_JOB_TITLE = "Card review"'));
});


/* ── F5 (2026-10-22): ONE action table, cross-surface hook ──────────────── */

await check("F5: the shared table offers add_time for a TIMER only, as the PC's act() allows", () => {
  const py = readRepo("backend/jarvis_schedule.py");
  assert.ok(py.includes('if kind != "timer":'),
    "jarvis_schedule.act no longer gates add_time on the timer kind");
  assert.ok(py.includes("Time can only be added to a timer."),
    "the PC's own add_time refusal sentence is gone");
  assert.equal(HUD_ACTIONS.kindAllowsAddTime("timer"), true);
  for (const kind of ["alarm", "reminder", "todo", "tellme", "nexttime", "standby", "review"]) {
    assert.equal(HUD_ACTIONS.kindAllowsAddTime(kind), false, `${kind} must not add time`);
    const names = HUD_ACTIONS.actionNames({ kind, state: "active" });
    assert.equal(names.includes("add_time"), false, `${kind} drew an add_time button`);
  }
  // The one row that MAY add time draws it first, in the words every surface uses.
  assert.deepEqual(HUD_ACTIONS.actionNames({ kind: "timer", state: "active" }),
    ["add_time", "pause", "delete"]);
  assert.deepEqual(HUD_ACTIONS.actionNames({ kind: "timer", state: "paused" }),
    ["add_time", "resume", "delete"]);
  // The Brain module is the same table, not a second one.
  assert.deepEqual(actionsOf({ kind: "timer", state: "active" }),
    HUD_ACTIONS.actionNames({ kind: "timer", state: "active" }));
});

await check("F5: the HUD page consumes the shared table (checked fallback, not a third copy)", () => {
  const page = read("src/jarvis_hud.html");
  assert.match(page, /import \{ actionsFor as hudActionsFor \} from "\.\/hud-actions\.js"/,
    "the HUD page does not import the one shared action table");
  assert.match(page, /window\.__hudActionsFor = hudActionsFor/,
    "the page never receives the shared table");
  assert.match(page, /window\.__hudActionsFallback = fallbackActionsFor/,
    "the browser-served fallback is not identifiable by a test");
  assert.match(page, /if \(typeof window\.__hudActionsFor === "function"\)/,
    "the page does not prefer the shared table");
});

/* The cross-surface hook: the phone is another owner's file, so this records
 * its real state instead of drifting. The phone's Coming up now HAS add_time
 * (the Q2/F5 Android PR consumed the shared schedule contract, 2026-10-23),
 * so the flag is true; if a later change takes it away, this test fails until
 * the surfaces are checked against each other again - the point of a hook. */
const PHONE_HAS_ADD_TIME = true;
await check("F5 hook: the phone's known action gap is recorded, not assumed away", () => {
  const kt = readRepo("jarvis-client/app/src/main/java/com/jarvis/client/net/Schedule.kt");
  for (const action of ["pause", "resume", "delete", "done", "snooze"]) {
    assert.ok(kt.includes(`"${action}"`), `the phone has no ${action} action`);
  }
  assert.equal(kt.includes('"add_time"'), PHONE_HAS_ADD_TIME,
    "the phone's add_time state changed: re-check the shared table and the phone surfaces");
});

/* ── Phase 2 (2026-10-22): Edit, move by list, keyboard reorder ─────────── */

const { canEdit: sharedCanEdit, rankOf: sharedRankOf, EDIT_LABEL, UP_LABEL, SAVE_LABEL } =
  await import("../src/hud-actions.js");

await check("Phase 2: the shared gate and the PC's own rank, read the same by both windows", () => {
  const v = readSchedule({ phase2: true, jobs: [], todo: [
    { id: "s00000000e1", kind: "todo", text: "milk", state: "active", list: "", rank: 0 },
    { id: "s00000000e2", kind: "todo", text: "eggs", state: "active", list: "", rank: 1 },
  ] });
  assert.equal(v.phase2, true, "the PC's phase2 marker was dropped by the read");
  assert.equal(v.todo[0].rank, 0);
  assert.equal(v.todo[1].rank, 1);
  assert.equal(readSchedule({ jobs: [], todo: [] }).phase2, false,
    "an older backend must read as phase2 false");
  // The gate is one function for both windows.
  const timer = { id: "s00000000e3", kind: "timer", text: "", state: "active", rank: null };
  assert.equal(sharedCanEdit(timer, { phase2: true }), true);
  assert.equal(sharedCanEdit(timer, { phase2: false }), false, "an older backend offers Edit");
  assert.equal(sharedCanEdit({ ...timer, hidden: true }, { phase2: true }), false);
  assert.equal(sharedCanEdit({ ...timer, state: "waiting" }, { phase2: true }), false);
  assert.equal(sharedCanEdit({ ...timer, kind: "tellme" }, { phase2: true }), false,
    "a module-managed kind is edited where it was set up");
  assert.equal(sharedRankOf({ rank: 4 }, 0), 4);
  assert.equal(sharedRankOf({ rank: null }, 2), 2);
});

await check("Phase 2: a to-do's ONE Edit button changes its words through brain_schedule_act", async () => {
  const page = await workTab({ schedule: { phase2: true, jobs: [], todo: [
    { id: "s00000000e1", kind: "todo", text: "milk", state: "active", list: "", rank: 0 },
    { id: "s00000000e2", kind: "todo", text: "eggs", state: "active", list: "", rank: 1 },
  ] } });
  const row = page.locator("#todo-list .row-item").first();
  assert.equal(await page.locator("#todo-list").getByRole("button", { name: EDIT_LABEL }).count(), 2,
    "each editable to-do draws one Edit");
  assert.equal(await row.getByRole("button", { name: UP_LABEL }).isDisabled(), true,
    "the first row's Move up is not disabled");
  await row.getByRole("button", { name: EDIT_LABEL }).click();
  await page.locator('#todo-list .schedule-editor input[data-field="What"]').fill("oat milk");
  await page.getByRole("button", { name: SAVE_LABEL }).click();
  await page.waitForTimeout(300);
  const sent = await page.evaluate(() => window.__scheduleCalls.slice());
  assert.deepEqual(sent.filter((c) => c.cmd === "brain_schedule_act"),
    [{ cmd: "brain_schedule_act", id: "s00000000e1", action: "edit",
       change: { text: "oat milk" } }]);
  assert.equal(sent.filter((c) => c.cmd === "brain_schedule_act").length, 1, "one change per tap");
  await page.close();
});

await check("A list item's note is shown in its editor and a change is sent with the edit", async () => {
  const page = await workTab({ schedule: { phase2: true, jobs: [], todo: [
    { id: "s00000000e7", kind: "todo", text: "Veritasium", state: "active", list: "channels",
      note: "a friend recommended it", rank: 0 },
  ], lists: [{ name: "channels", title: "Channels list", open: 1 }] } });
  const row = page.locator('[data-id="s00000000e7"]');
  await row.getByRole("button", { name: EDIT_LABEL }).click();
  const box = page.locator('.schedule-editor input[data-field="Note"]');
  assert.equal(await box.inputValue(), "a friend recommended it", "the editor shows the saved note");
  await page.getByRole("button", { name: SAVE_LABEL }).click();
  await page.waitForTimeout(300);
  let sent = await page.evaluate(() => window.__scheduleCalls.slice());
  assert.equal(sent.filter((c) => c.cmd === "brain_schedule_act").length, 0,
    "an unchanged note sends nothing");
  await box.fill("great science explainers");
  await page.getByRole("button", { name: SAVE_LABEL }).click();
  await page.waitForTimeout(300);
  sent = await page.evaluate(() => window.__scheduleCalls.slice());
  assert.deepEqual(sent.filter((c) => c.cmd === "brain_schedule_act"),
    [{ cmd: "brain_schedule_act", id: "s00000000e7", action: "edit",
       change: { note: "great science explainers" } }]);
  await page.close();
});

await check("Phase 2: an older backend draws no Edit at all (no fake controls)", async () => {
  const page = await workTab({ schedule: { jobs: [], todo: [
    { id: "s00000000e1", kind: "todo", text: "milk", state: "active", list: "" },
  ] } });
  assert.equal(await page.locator("#todo-list").getByRole("button", { name: EDIT_LABEL }).count(), 0,
    "a backend without the phase2 marker got an Edit button");
  await page.close();
});


/* ── #737 review fixes: custom days, no-op repeat card, list prefill ────── */

const REVIEW_JOBS = [
  { id: "s00000000f1", kind: "reminder", text: "Water plants", state: "active",
    repeats: true, rule: { every: "week", at: "09:00", days: [0, 2, 4, 5, 6] },
    repeat: "every week on Mon, Wed, Fri, Sat, Sun at 09:00", when: "tomorrow at 09:00" },
  { id: "s00000000f3", kind: "reminder", text: "Call Mum", state: "active",
    due: NOW + 3600, when: "in an hour" },
];
const REVIEW_TODO = [
  { id: "s00000000f2", kind: "todo", text: "milk", state: "active", list: "shopping" },
];
const REVIEW_LISTS = [{ name: "shopping", title: "Shopping list", open: 1 }];

await check("#737: the Brain shows and saves the owner's own custom days", async () => {
  const page = await workTab({ schedule: { phase2: true, jobs: REVIEW_JOBS,
    todo: REVIEW_TODO, lists: REVIEW_LISTS } });
  const row = page.locator('#coming-up .row-item[data-id="s00000000f1"]');
  await row.getByRole("button", { name: EDIT_LABEL }).click();
  const form = page.locator('#coming-up .schedule-editor').first();
  assert.equal(await form.locator('[data-field="Repeat"]').inputValue(), "custom");
  assert.deepEqual(await form.locator("[data-day]:checked").evaluateAll((boxes) => boxes.map((b) => b.value)),
    ["0", "2", "4", "5", "6"], "the owner's days were not pre-selected");
  await form.locator('[data-field="Time"]').fill("09:30");
  await form.getByRole("button", { name: SAVE_LABEL }).click();
  await page.waitForTimeout(300);
  const sent = await page.evaluate(() => window.__scheduleCalls.slice());
  assert.deepEqual(sent.filter((c) => c.cmd === "brain_schedule_act"),
    [{ cmd: "brain_schedule_act", id: "s00000000f1", action: "edit",
       change: { repeat: { every: "week", at: "09:30", days: [0, 2, 4, 5, 6] } } }]);
  await page.close();
});

await check("#737: an unchanged repeat raises no card (only the changed field is sent)", async () => {
  const page = await workTab({ schedule: { phase2: true, jobs: REVIEW_JOBS,
    todo: REVIEW_TODO, lists: REVIEW_LISTS } });
  const row = page.locator('#coming-up .row-item[data-id="s00000000f1"]');
  await row.getByRole("button", { name: EDIT_LABEL }).click();
  const form = page.locator('#coming-up .schedule-editor').first();
  await form.locator('[data-field="What"]').fill("Water the plants");
  await form.getByRole("button", { name: SAVE_LABEL }).click();
  await page.waitForTimeout(300);
  const sent = await page.evaluate(() => window.__scheduleCalls.slice());
  assert.deepEqual(sent.filter((c) => c.cmd === "brain_schedule_act"),
    [{ cmd: "brain_schedule_act", id: "s00000000f1", action: "edit",
       change: { text: "Water the plants" } }],
    "an unchanged repeat was sent (it would raise the ONE card for nothing)");
  await page.close();
});

await check("#737: the named list is selected by its own key (not its title)", async () => {
  const page = await workTab({ schedule: { phase2: true, jobs: REVIEW_JOBS,
    todo: REVIEW_TODO, lists: REVIEW_LISTS } });
  const row = page.locator('[data-id="s00000000f2"]');
  await row.getByRole("button", { name: EDIT_LABEL }).click();
  const form = page.locator('.schedule-editor').first();
  assert.equal(await form.locator('[data-field="List"]').inputValue(), "shopping",
    "the current list was not selected");
  await form.locator('[data-field="List"]').selectOption("todo");
  await form.getByRole("button", { name: SAVE_LABEL }).click();
  await page.waitForTimeout(300);
  const sent = await page.evaluate(() => window.__scheduleCalls.slice());
  assert.deepEqual(sent.at(-1), { cmd: "brain_schedule_act", id: "s00000000f2",
    action: "edit", change: { list: "todo" } });
  await page.close();
});

await check("#737: an untouched one-off sends no date or time churn", async () => {
  const page = await workTab({ schedule: { phase2: true, jobs: REVIEW_JOBS,
    todo: REVIEW_TODO, lists: REVIEW_LISTS } });
  const row = page.locator('#coming-up .row-item[data-id="s00000000f3"]');
  await row.getByRole("button", { name: EDIT_LABEL }).click();
  const form = page.locator('#coming-up .schedule-editor').first();
  await form.getByRole("button", { name: SAVE_LABEL }).click();
  await page.waitForTimeout(300);
  const sent = await page.evaluate(() => window.__scheduleCalls.slice());
  assert.deepEqual(sent.filter((c) => c.cmd === "brain_schedule_act"), [],
    "an unchanged one-off sent a write");
  await page.close();
});

await browser.close();
close();
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}`
  : "\nComing up: one job per tap, words hidden with the private lists, held on a stale link");
process.exit(fails.length ? 1 : 0);
