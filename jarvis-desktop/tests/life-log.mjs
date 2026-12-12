/**
 * Habits and Mood on the Brain's Work tab (2026-12-10; JARVIS-API.md section
 * 180; src/life-log.js, brain.js paintHabits / paintMood, src-tauri/src/brain/
 * life_log.rs).
 *
 * What must hold:
 * - the two cards are in the Work view, each with its own menu id;
 * - the pure reading keeps rows and invents nothing: no score, streak,
 *   percentage or average anywhere in the module or the cards;
 * - a habit's tick, undo and stop, a new habit, today's mood and clearing it
 *   each send exactly one command, and none raises a card;
 * - every write is held on a stale link (greyed here, refused in Rust);
 * - a PC without either says so in its own words;
 * - CONTROL: the Rust/JS/permissions wiring agrees, on the Brain window only.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import {
  activeCount, habitYearGrid, HABITS_DETAIL, HABITS_MISSING, isoDay, lastDays, MOOD_DETAIL, MOOD_MISSING,
  moodGrid, MOOD_RANGES, monthCalendar, moodLine, moodOn, readHabitDays, readHabits, readMood, shiftMonth, tickedOn, widgetHabitRows, pauseWords,
} from "../src/life-log.js";
import * as K from "./uikit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const TODAY = isoDay(new Date());
const HABIT = { id: "h0123456789", text: "stretch for ten minutes", active: true, stopped: null,
  last_tick: "", history: [] };
const TICKED = { ...HABIT, id: "habcdef0123", text: "walk", last_tick: TODAY,
  history: [{ day: TODAY, status: "done", words: "" }] };

/* ── The words and the pure reading ───────────────────────────────────── */

await check("both cards are in the Work view with their own menu ids, and say what they are", async () => {
  const html = read("src/brain.html");
  const work = html.slice(html.indexOf('id="view-work"'), html.indexOf("<!-- ── Projects"));
  assert.match(work, /id="habits-card"[^>]*data-menu-id="brain\.work\.habits"/);
  assert.match(work, /id="mood-card"[^>]*data-menu-id="brain\.work\.mood"/);
  assert.match(work, /<h2>Habits<\/h2>/);
  assert.match(work, /<h2>Mood<\/h2>/);
  assert.match(HABITS_DETAIL, /no score or streak/i);
});

await check("reading habits: ids, ticks as rows, limits, and a PC without the feature", async () => {
  const v = readHabits({ ok: true, habits: [HABIT, TICKED, { id: 5 }, null] });
  assert.equal(v.available, true);
  assert.equal(v.habits.length, 2, "a row without a real id was kept");
  assert.equal(tickedOn(v.habits[1], TODAY), true);
  assert.equal(tickedOn(v.habits[0], TODAY), false);
  assert.equal(activeCount(v), 2);
  assert.equal(v.limits.habits, 20);
  for (const nothing of [null, {}, "x"]) {
    const n = readHabits(nothing);
    assert.equal(n.available, false);
    assert.equal(n.why, HABITS_MISSING);
  }
  assert.equal(readHabits({ available: false, why: "old" }).why, "old");
  assert.equal(activeCount(readHabits({ habits: [{ ...HABIT, active: false }] })), 0);
});

await check("reading mood: whole numbers inside the scale only, rows as sent", async () => {
  const v = readMood({ ok: true, history: [
    { day: TODAY, value: 4, words: "ok" }, { day: "2026-01-01", value: 9 }, { day: "bad", value: 3 },
  ] });
  assert.equal(v.history.length, 1);
  assert.equal(moodOn(v, TODAY).value, 4);
  assert.equal(moodOn(v, "2020-01-01"), null);
  assert.equal(moodLine(moodOn(v, TODAY)), "Today: 4 of 5.");
  assert.equal(readMood(null).why, MOOD_MISSING);
  assert.match(MOOD_DETAIL, /never learned from/);
});

await check("the last days end today and run oldest first", async () => {
  const days = lastDays(14, new Date(2026, 11, 10));
  assert.equal(days.length, 14);
  assert.equal(days[13], "2026-12-10");
  assert.equal(days[0], "2026-11-27");
});

await check("the mood grid: one cell per day, oldest first, rows only, Monday-first columns", async () => {
  const v = readMood({ ok: true, history: [{ day: "2026-12-10", value: 5 }, { day: "2026-12-08", value: 1 }] });
  const end = new Date(2026, 11, 10);
  assert.deepEqual(MOOD_RANGES.map((r) => r.days), [7, 30, 365]);
  const week = moodGrid(v, "week", end);
  assert.equal(week.days.length, 7);
  assert.equal(week.days[6].day, "2026-12-10");
  assert.equal(week.days[6].value, 5);
  assert.equal(week.days[4].value, 1);
  assert.equal(week.days[5].value, null, "a day with no entry must stay blank");
  assert.equal(week.lead, 4, "2026-12-04 is a Friday, so Monday to Thursday are blank");
  assert.equal(moodGrid(v, "year", end).days.length, 365);
  assert.equal(moodGrid(v, "nonsense", end).range.id, "year");
  assert.equal(moodGrid(null, "week", end).days.every((c) => c.value === null), true);
});

await check("nothing computes a score, streak, percentage or average", async () => {
  for (const src of [read("src/life-log.js"), read("src-tauri/src/brain/life_log.rs")]) {
    const code = src.split("\n").filter((l) => !/^\s*(\/\/|\*|\/\*)/.test(l)).join("\n");
    assert.doesNotMatch(code, /(const|let|function|fn)\s+\w*(streak|percent|average|score)/i);
    assert.doesNotMatch(code, /\*\s*100\b/);
  }
});

/* ── The Brain window ─────────────────────────────────────────────────── */

const { base, close } = await K.serve();
const browser = await K.launch();
const SIZE = { width: 1180, height: 900 };

async function workTab(data = {}) {
  const page = await K.open(browser, base, "brain.html", data, SIZE);
  await page.locator("#tab-work").click();
  await page.waitForTimeout(500);
  return page;
}
const calls = (page) => page.evaluate(() => window.__life.calls);

await check("a PC without either says so, and offers no new-habit form", async () => {
  const page = await workTab({});
  const habits = await page.locator("#habits-list").innerText();
  const mood = await page.locator("#mood-body").innerText();
  const formHidden = await page.locator("#habits-new-form").isHidden();
  await page.close();
  assert.equal(habits, HABITS_MISSING);
  assert.equal(mood, MOOD_MISSING);
  assert.ok(formHidden);
});

await check("habits: a row of days, Done today, Undo and Stop tracking each send one command", async () => {
  const page = await workTab({ life: { habits: [HABIT, TICKED] } });
  assert.equal(await page.locator("#habits-list .habit-block").count(), 2);
  assert.equal(await page.locator("#habits-list .habit-dot").count(), 28);
  const first = page.locator('#habits-list [data-habit="h0123456789"]');
  await first.getByRole("button", { name: "Done today" }).click();
  await page.waitForTimeout(400);
  const second = page.locator('#habits-list [data-habit="habcdef0123"]');
  await second.getByRole("button", { name: "Undo" }).click();
  await page.waitForTimeout(400);
  await second.getByRole("button", { name: "Stop tracking" }).click();
  await page.waitForTimeout(400);
  const sent = await calls(page);
  const text = await page.locator("#habits-list").innerText();
  await page.close();
  assert.deepEqual(sent.map((c) => [c.cmd, c.id]), [
    ["brain_habits_tick", "h0123456789"], ["brain_habits_untick", "habcdef0123"],
    ["brain_habits_stop", "habcdef0123"]]);
  assert.match(text, /stopped/);
  assert.doesNotMatch(text, /streak|%|score/i);
});

await check("year grid and month calendar: pure reading keeps rows and only counts days", async () => {
  const got = readHabitDays({ ok: true, habit: { history: [
    { day: "2026-12-10", status: "done" }, { day: "2026-12-09", status: "missed" }, { day: "bad" }] } });
  assert.equal(got.available, true);
  assert.equal(got.days.size, 2);
  assert.equal(readHabitDays({ available: false, why: "old" }).why, "old");
  assert.equal(readHabitDays({ ok: true }).available, false);
  const end = new Date(2026, 11, 11);
  const grid = habitYearGrid(got.days, end);
  assert.equal(grid.cells.length, 365);
  assert.equal(grid.cells[364].day, "2026-12-11");
  assert.equal(grid.ticked, 1, "a missed day is not a tick");
  assert.ok(grid.lead >= 0 && grid.lead < 7);
  const m = monthCalendar(got.days, 2026, 11, end);
  assert.equal(m.title, "December 2026");
  assert.equal(m.ticked, 1);
  assert.equal(m.weeks.length, 5);
  assert.ok(m.weeks.every((w) => w.length === 7));
  const flat = m.weeks.flat().filter(Boolean);
  assert.equal(flat.length, 31);
  assert.equal(flat.find((c) => c.date === 12).state, "future");
  assert.equal(flat.find((c) => c.date === 9).state, "missed");
  assert.deepEqual(shiftMonth(2026, 0, -1), { year: 2025, month: 11 });
  assert.deepEqual(shiftMonth(2026, 11, 1), { year: 2027, month: 0 });
  assert.ok(!/streak|score|%|average/i.test(JSON.stringify(m)));
});

await check("a habit's Calendar button opens a year grid and a month calendar, and sends one read", async () => {
  const older = { day: "2026-01-02", status: "done", words: "" };
  const page = await workTab({ life: { habits: [TICKED], older: [older] } });
  const block = page.locator('#habits-list [data-habit="habcdef0123"]');
  await block.getByRole("button", { name: "Calendar" }).click();
  await page.waitForSelector("#habits-list .habit-year .habit-cell[data-state=done]");
  const cells = await page.locator("#habits-list .habit-year .habit-cell:not(.pad)").count();
  const done = await page.locator("#habits-list .habit-year .habit-cell[data-state=done]").count();
  const monthDone = await page.locator("#habits-list .habit-day[data-state=done]").count();
  const text = await page.locator("#habits-list").innerText();
  await block.getByRole("button", { name: /Earlier/ }).click();
  const title = await page.locator("#habits-list .habit-month-title").innerText();
  const sent = await calls(page);
  await block.getByRole("button", { name: "Hide calendar" }).click();
  const closed = await page.locator("#habits-list .habit-year").count();
  await page.close();
  assert.equal(cells, 365);
  assert.ok(done >= 1 && done <= 2, "today's tick shows, and the older one only if it is inside the year");
  assert.ok(monthDone >= 1);
  assert.doesNotMatch(text, /streak|%|score/i);
  assert.notEqual(title, "");
  assert.ok(sent.filter((c) => c.cmd === "brain_habit_days").length >= 1);
  assert.ok(sent.filter((c) => c.cmd === "brain_habit_days").every((c) => c.id === "habcdef0123"));
  assert.equal(closed, 0);
});

await check("pause mode: Pause offers four lengths, sends one command, shows Paused and Resume", async () => {
  const page = await workTab({ life: { habits: [HABIT, TICKED] } });
  const first = page.locator('#habits-list [data-habit="h0123456789"]');
  await first.getByRole("button", { name: /Pause/ }).click();
  const choices = await first.locator(".habit-pause-pick button").allInnerTexts();
  await first.locator('.habit-pause-pick [data-pause="fortnight"]').click();
  await page.waitForTimeout(500);
  const text = await first.innerText();
  const tick = await first.getByRole("button", { name: "Done today" }).count();
  await first.getByRole("button", { name: "Resume" }).click();
  await page.waitForTimeout(500);
  const sent = await calls(page);
  const after = await first.innerText();
  await page.close();
  assert.deepEqual(choices, ["1 week", "2 weeks", "1 month", "Until I resume"]);
  assert.match(text, /Paused until you resume it|Paused until/);
  assert.equal(tick, 0, "a paused habit is not offered Done today");
  assert.deepEqual(sent.map((c) => [c.cmd, c.id, c.days]),
    [["brain_habits_pause", "h0123456789", 14], ["brain_habits_resume", "h0123456789", undefined]]);
  assert.match(after, /Done today/);
  assert.doesNotMatch(text + after, /streak|%|score/i);
});

await check("pause mode: paused days show as hatched squares and are not ticks", async () => {
  const day = (n) => isoDay(new Date(new Date().getFullYear(), new Date().getMonth(), new Date().getDate() - n));
  const paused = { ...TICKED, id: "hfedcba9876", text: "swim", last_tick: "", history: [],
    paused: true, paused_until: "", pauses: [{ from: day(3), to: "" }] };
  const page = await workTab({ life: { habits: [paused] } });
  await page.locator('#habits-list [data-habit="hfedcba9876"]').getByRole("button", { name: "Calendar" }).click();
  await page.waitForSelector("#habits-list .habit-year .habit-cell");
  const hatched = await page.locator("#habits-list .habit-year .habit-cell[data-state=paused]").count();
  const ticked = await page.locator("#habits-list .habit-year .habit-cell[data-state=done]").count();
  const tag = await page.locator('#habits-list [data-habit="hfedcba9876"] .tag').allInnerTexts();
  await page.close();
  assert.equal(hatched, 4, "the 3 days before today and today itself");
  assert.equal(ticked, 0);
  assert.ok(tag.includes("paused"));
});

await check("pause mode: the pure reading keeps ranges, hatches only untouched days, and drops paused habits from the widget", async () => {
  const v = readHabits({ ok: true, habits: [{ ...HABIT, paused: true, paused_until: "2026-12-20",
    pauses: [{ from: "2026-12-10", to: "2026-12-20" }, { from: "bad" }] }, { ...TICKED }] });
  assert.equal(v.habits[0].paused, true);
  assert.equal(v.habits[0].pausedUntil, "2026-12-20");
  assert.equal(v.habits[0].pauses.length, 1);
  assert.equal(pauseWords(v.habits[0]), "Paused until 2026-12-20.");
  const days = new Map([["2026-12-12", "done"]]);
  const g = habitYearGrid(days, new Date(2026, 11, 13), 5, v.habits[0].pauses);
  assert.deepEqual(g.cells.map((c) => c.state), ["none", "paused", "paused", "done", "paused"]);
  const m = monthCalendar(days, 2026, 11, new Date(2026, 11, 13), v.habits[0].pauses);
  assert.equal(m.weeks.flat().filter((c) => c && c.state === "paused").length, 3);
  const w = widgetHabitRows(v, "2026-12-13");
  assert.equal(w.total, 1, "the paused habit is not counted as to do");
  assert.ok(!w.rows.some((r) => r.id === HABIT.id));
});

await check("a new habit is sent in the owner's own words, with no card", async () => {
  const page = await workTab({ life: { habits: [] } });
  await page.locator("#habits-new-text").fill("read before bed");
  await page.getByRole("button", { name: "Add", exact: true }).first().click();
  await page.waitForTimeout(400);
  const sent = await calls(page);
  await page.close();
  assert.deepEqual(sent.map((c) => [c.cmd, c.text]), [["brain_habits_create", "read before bed"]]);
});

await check("mood: tapping a number logs today, tapping again replaces it, Clear removes it", async () => {
  const page = await workTab({ life: { mood: [] } });
  await page.locator("#mood-body").getByRole("button", { name: "4", exact: true }).click();
  await page.waitForTimeout(400);
  const line = await page.locator("#mood-body").innerText();
  await page.locator("#mood-body").getByRole("button", { name: "2", exact: true }).click();
  await page.waitForTimeout(400);
  await page.locator("#mood-body").getByRole("button", { name: "Clear today" }).click();
  await page.waitForTimeout(400);
  const sent = await calls(page);
  await page.close();
  assert.match(line, /Today: 4 of 5\./);
  assert.deepEqual(sent.map((c) => [c.cmd, c.value]), [
    ["brain_mood_set", 4], ["brain_mood_set", 2], ["brain_mood_clear", undefined]]);
});

await check("mood grid on the Brain: switch, squares with numbers, dotted blanks, legend, no command sent", async () => {
  const d = (n) => isoDay(new Date(new Date().getFullYear(), new Date().getMonth(), new Date().getDate() - n));
  const page = await workTab({ life: { mood: [{ day: d(0), value: 4, words: "" }, { day: d(2), value: 1, words: "" }] } });
  assert.equal(await page.locator("#mood-body .mood-grid .mood-cell[data-day]").count(), 365);
  await page.locator('#mood-body button[data-range="week"]').click();
  assert.equal(await page.locator("#mood-body .mood-grid .mood-cell[data-day]").count(), 7);
  const filled = page.locator("#mood-body .mood-grid .mood-cell[data-day]:not([data-value='none'])");
  assert.equal(await filled.count(), 2);
  assert.equal(await page.locator(`#mood-body .mood-cell[data-day="${d(2)}"]`).innerText(), "1", "the number shows, not only a colour");
  assert.equal(await page.locator("#mood-body .mood-grid .mood-cell[data-value='none']").count(), 5);
  assert.equal(await page.locator("#mood-body .mood-legend .mood-cell").count(), 6);
  assert.equal(await page.locator('#mood-body button[data-range="week"]').getAttribute("aria-pressed"), "true");
  const sent = await calls(page);
  await page.close();
  assert.deepEqual(sent, [], "switching the range must send nothing");
});

await check("hidden private lists: the numbers stay, the words and the new-habit form do not", async () => {
  const page = await workTab({ life: { hidden: true, habits: [{ ...HABIT, text: "" }],
    mood: [{ day: TODAY, value: 3, words: "" }] } });
  const habits = await page.locator("#habits-list").innerText();
  const mood = await page.locator("#mood-body").innerText();
  const form = await page.locator("#habits-new-form").isHidden();
  const wordsField = await page.locator("#mood-body input").count();
  await page.close();
  assert.match(habits, /A habit/);
  assert.match(habits, /Windows Hello/);
  assert.match(mood, /Today: 3 of 5\./);
  assert.ok(form);
  assert.equal(wordsField, 0);
});

/* ── The always-on widget's one-tap habit row ─────────────────────────── */

const widgetPage = (life) => K.open(browser, base, "widget.html", { pending: [], life }, { width: 320, height: 560 });
const H = (n, done = false, active = true) => ({ id: `h00000000${n}${n}`.slice(0, 11), text: `habit ${n}`, active,
  stopped: null, last_tick: "", history: done ? [{ day: TODAY, status: "done", words: "" }] : [] });

await check("widget row: only the habits still to do, at most three, never a verdict", async () => {
  const v = readHabits({ ok: true, habits: [H(1, true), H(2), H(3), H(4), H(5), H(6, false, false)] });
  const got = widgetHabitRows(v, TODAY);
  assert.equal(got.show, true);
  assert.equal(got.done, 1);
  assert.equal(got.total, 5);
  assert.equal(got.rows.length, 3);
  assert.ok(!got.rows.some((r) => r.text === "habit 1"), "a ticked habit has no button");
  assert.equal(widgetHabitRows(readHabits({ ok: true, habits: [], hidden: false }), TODAY).show, false);
  assert.equal(widgetHabitRows(readHabits({ ok: true, habits: [H(1)], hidden: true }), TODAY).show, false,
    "hidden private lists: nothing on the widget");
  assert.equal(widgetHabitRows({ available: false }, TODAY).show, false);
});

await check("widget row: shows the three to do, and Done sends exactly one tick", async () => {
  const page = await widgetPage({ habits: [H(1, true), H(2), H(3)] });
  await page.waitForSelector("#habit-strip:not([hidden]) .habit-strip-row");
  const rows = await page.locator("#habit-strip .habit-strip-row").count();
  const count = await page.locator("#habit-strip-count").innerText();
  const text = await page.locator("#habit-strip").innerText();
  await page.locator('#habit-strip [data-habit="' + H(2).id + '"]').getByRole("button", { name: "Done" }).click();
  await page.waitForTimeout(500);
  const sent = await page.evaluate(() => window.__life.calls.filter((c) => c.cmd === "widget_habit_done"));
  const left = await page.locator("#habit-strip .habit-strip-row").count();
  await page.close();
  assert.equal(rows, 2);
  assert.equal(count, "1 of 3 done today");
  assert.doesNotMatch(text, /streak|%|score/i);
  assert.deepEqual(sent.map((c) => c.id), [H(2).id]);
  assert.equal(left, 1, "the ticked habit's row is gone after the re-read");
});

await check("widget row: nothing shows for a PC without habits, or with the private lists hidden", async () => {
  const none = await widgetPage(undefined);
  await none.waitForTimeout(400);
  const noneHidden = await none.locator("#habit-strip").isHidden();
  await none.close();
  const hid = await widgetPage({ habits: [H(1)], hidden: true });
  await hid.waitForTimeout(400);
  const hidHidden = await hid.locator("#habit-strip").isHidden();
  await hid.close();
  assert.ok(noneHidden);
  assert.ok(hidHidden);
});

await check("CONTROL: every write is held on a stale link, the reads are redacted, and the wiring agrees", async () => {
  const rs = read("src-tauri/src/brain/life_log.rs");
  const writes = ["brain_habits_create", "brain_habits_tick", "brain_habits_untick", "brain_habits_stop",
    "brain_habits_pause", "brain_habits_resume",
    "brain_mood_set", "brain_mood_clear"];
  for (const cmd of writes) {
    const f = rs.slice(rs.indexOf(`pub async fn ${cmd}(`));
    const body = f.slice(0, f.indexOf("\n}\n"));
    assert.ok(body.indexOf("require_link_live") >= 0
      && body.indexOf("require_link_live") < body.indexOf("post("),
      `${cmd} is not held on a stale link`);
  }
  for (const cmd of ["brain_habits", "brain_habit_days", "brain_mood"]) {
    const f = rs.slice(rs.indexOf(`pub async fn ${cmd}(`));
    assert.match(f.slice(0, f.indexOf("\n}\n")), /private_hidden/, `${cmd} is not redacted`);
  }
  const caps = JSON.parse(read("src-tauri/capabilities/brain.json")).permissions;
  assert.ok(caps.includes("brain-life-log"));
  for (const cmd of [...writes, "brain_habits", "brain_habit_days", "brain_mood"]) {
    assert.match(read("src-tauri/build.rs"), new RegExp(`"${cmd}"`));
    assert.match(read("src-tauri/src/lib.rs"), new RegExp(`brain::life_log::${cmd},`));
    const sets = read("src-tauri/permissions/surfaces.toml").split("[[set]]").slice(1);
    const holders = sets.filter((s) => s.includes(`"allow-${cmd.replace(/_/g, "-")}"`))
      .map((s) => s.match(/identifier = "([^"]+)"/)[1]);
    assert.deepEqual(holders, ["brain-life-log"], cmd);
  }
  const widgetCap = JSON.parse(read("src-tauri/capabilities/widget.json")).permissions;
  assert.ok(widgetCap.includes("widget-habits") && !widgetCap.includes("brain-life-log"));
  for (const cmd of ["widget_habits", "widget_habit_done"]) {
    assert.match(read("src-tauri/build.rs"), new RegExp(`"${cmd}"`));
    assert.match(read("src-tauri/src/lib.rs"), new RegExp(`brain::life_log::${cmd},`));
    const sets = read("src-tauri/permissions/surfaces.toml").split("[[set]]").slice(1);
    const holders = sets.filter((x) => x.includes(`"allow-${cmd.replace(/_/g, "-")}"`))
      .map((x) => x.match(/identifier = "([^"]+)"/)[1]);
    assert.deepEqual(holders, ["widget-habits"], cmd);
  }
  const w = read("src-tauri/src/brain/life_log.rs");
  assert.match(w.slice(w.indexOf("pub async fn widget_habit_done(")), /brain_habits_tick\(app, id\)/);
  for (const other of ["quickbar", "widget", "hud", "settings", "faces", "floating", "onboarding"]) {
    assert.ok(!read(`src-tauri/capabilities/${other}.json`).includes("brain-life-log"),
      `${other} holds brain-life-log`);
  }
});

await browser.close();
close();
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}`
  : "\nHabits and Mood: rows only, no score, no card, held on a stale link, hidden with the private lists");
process.exit(fails.length ? 1 : 0);
