/**
 * The "About you" card, on the Brain's Memory tab (the owner's choice of
 * 2026-12-06; JARVIS-API.md `/api/about`; src/about-card.js, brain.js
 * paintAboutYou, src-tauri/src/brain/about.rs).
 *
 * What must hold:
 * - the card says what it is in the words both apps use, and each line is
 *   shown word for word under its section, with where it came from ("Why?")
 *   and when it was last confirmed;
 * - nothing reaches the card without the owner's yes: "Draft it" only makes a
 *   draft, and "Use it" / "Not now" decide it;
 * - the weekly check asks at most five lines, one tap each ("Yes" / "Not any
 *   more"), then says it is done;
 * - every change is ONE brain_about_act with that one action, asks nothing
 *   first (the owner's own tap) and is greyed on a stale link;
 * - a Health line says it stays on the PC;
 * - hidden under Windows Hello, a PC without the card says so.
 *
 * The pure words first, then the Brain window in a real browser on the uikit
 * mock, then CONTROL checks that read the Rust.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import {
  ABOUT_DETAIL,
  ABOUT_MISSING,
  ABOUT_OFF_NOTE,
  ABOUT_ON_NOTE,
  ABOUT_TITLE,
  bySection,
  CHECK_DONE_NOTE,
  CHECK_TITLE,
  confirmedWords,
  DRAFT_ADD,
  EMPTY_CARD,
  LOCAL_ONLY,
  MAKE_DRAFT,
  NOT_ANY_MORE,
  NOT_NOW,
  readAbout,
  SAID,
  STILL_RIGHT,
  TURN_OFF,
  TURN_ON,
  USE_IT,
  WHY,
} from "../src/about-card.js";
import * as K from "./uikit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const NOW = Math.floor(Date.now() / 1000);
const LINES = [
  { text: "Lives in York", by: "fact", section: "Everyday", confirmed: NOW - 86400 * 40,
    why: "Built from something you told Atlas on 02 Nov 2026." },
  { text: "Runs the lab on Tuesdays", by: "you", section: "Career", confirmed: NOW - 86400 * 3,
    why: "You wrote this." },
  { text: "Left knee clicks on stairs", by: "you", section: "Health", confirmed: NOW - 86400,
    why: "You wrote this." },
];
const ON = { enabled: true, lines: LINES };

/* ── The words ─────────────────────────────────────────────────────────── */

await check("the card's words are both apps' words, word for word", async () => {
  assert.equal(ABOUT_TITLE, "About you");
  const html = read("src/brain.html");
  assert.match(html, /<h2>About you<\/h2>/);
  assert.ok(html.includes(`>${ABOUT_DETAIL}</p>`));
});

await check("the PC's answer is read, and anything else is no card", async () => {
  const v = readAbout({ enabled: true, about: ["a"], lines: [
    { text: "Lives in York", by: "fact", section: "Everyday", why: "x", confirmed: 5, local_only: false },
    { text: "", by: "you" }, { by: "you" }, null,
    { text: "Knee", by: "you", section: "Health", local_only: true }],
  sections: ["Everyday", "Health"], draft: ["Lives in York"],
  change: { added: ["Likes tea"], removed: ["Old"] },
  check: { due: true, items: Array.from({ length: 9 }, (_, i) => ({ text: `l${i}` })) } });
  assert.equal(v.available, true);
  assert.deepEqual(v.lines.map((l) => l.text), ["Lives in York", "Knee"]);
  assert.equal(v.lines[1].localOnly, true);
  assert.deepEqual(v.draft, { added: ["Likes tea"], removed: ["Old"] });
  assert.equal(v.check.items.length, 5, "the check asks at most five");
  assert.deepEqual(bySection(v).map((g) => [g.name, g.lines.length]), [["Everyday", 1], ["Health", 1]]);
  for (const nothing of [null, undefined, {}, { ok: true }, "x", { available: false }]) {
    const n = readAbout(nothing);
    assert.equal(n.available, false, JSON.stringify(nothing));
    assert.equal(n.why, ABOUT_MISSING);
  }
  assert.equal(readAbout({ about: [], draft: [], change: { added: [], removed: [] } }).draft, null);
  const hidden = readAbout({ about: [], hidden: true, hidden_count: 3, enabled: true });
  assert.equal(hidden.hidden, true);
  assert.equal(hidden.hiddenCount, 3);
  assert.equal(confirmedWords(0), "not confirmed yet");
  assert.match(confirmedWords(1700000000), /^last confirmed \d+ \w+ 20\d\d$/);
});

/* ── The Brain window ─────────────────────────────────────────────────── */

const { base, close } = await K.serve();
const browser = await K.launch();
const SIZE = { width: 1180, height: 820 };

async function memoryTab(data = {}) {
  const page = await K.open(browser, base, "brain.html", data, SIZE);
  await page.locator("#tab-memory").click();
  await page.waitForTimeout(400);
  return page;
}
const writes = (page) => page.evaluate(() => window.__memoryWrites);
const box = (page) => page.locator("#memory-aboutyou");

await check("the card: switch note, every line word for word under its section, with date and source", async () => {
  const page = await memoryTab({ about: ON });
  const card = page.locator("#memory-aboutyou-card");
  const title = (await card.locator("h2").textContent()).trim();
  const text = await box(page).innerText();
  const heads = await box(page).locator("h3").allInnerTexts();
  await page.close();
  assert.equal(title, ABOUT_TITLE);
  assert.match(text, new RegExp(ABOUT_ON_NOTE));
  assert.deepEqual(heads, ["Everyday", "Career", "Health"]);
  for (const l of LINES) assert.ok(text.includes(l.text), l.text);
  assert.match(text, /last confirmed \d+ \w+ 20\d\d/);
  assert.ok(text.includes(LOCAL_ONLY), "a Health line must say it stays on the PC");
  assert.equal((text.match(new RegExp(LOCAL_ONLY, "g")) || []).length, 1, "only the Health line");
});

await check("\"Why?\" opens the source of ONE line, and hides again", async () => {
  const page = await memoryTab({ about: ON });
  const first = box(page).locator(".row-item").first();
  await first.getByRole("button", { name: WHY }).click();
  const open = await box(page).innerText();
  await box(page).locator(".row-item").first().getByRole("button", { name: "Hide" }).click();
  const shut = await box(page).innerText();
  const sent = await writes(page);
  await page.close();
  assert.match(open, /Built from something you told Atlas on 02 Nov 2026/);
  assert.doesNotMatch(shut, /Built from something you told Atlas/);
  assert.deepEqual(sent, [], "a look asks the PC to change nothing");
});

await check("off: the card says so, and offers Turn on; one tap sends ONE switch, asking nothing", async () => {
  const page = await memoryTab({ about: { enabled: false, lines: LINES } });
  let asked = false;
  page.on("dialog", (d) => { asked = true; d.dismiss(); });
  const note = await box(page).innerText();
  await box(page).getByRole("button", { name: TURN_ON }).click();
  await page.waitForTimeout(400);
  const after = await box(page).innerText();
  const sent = await writes(page);
  await page.close();
  assert.match(note, new RegExp(ABOUT_OFF_NOTE));
  assert.equal(asked, false);
  assert.deepEqual(sent, [{ cmd: "brain_about_act", action: "switch", enabled: true }]);
  assert.match(after, new RegExp(ABOUT_ON_NOTE));
  assert.ok(after.includes(TURN_OFF));
});

await check("Draft it makes a draft; nothing is on the card until Use it", async () => {
  const page = await memoryTab({ about: { enabled: true, lines: [], propose: ["Works on Atlas"] } });
  assert.match(await box(page).innerText(), new RegExp(EMPTY_CARD.slice(0, 30)));
  await box(page).getByRole("button", { name: MAKE_DRAFT }).click();
  await page.waitForTimeout(400);
  const waiting = await box(page).innerText();
  assert.ok(waiting.includes(DRAFT_ADD + "Works on Atlas"));
  assert.equal(await box(page).locator(".about-rows .row-item").count(), 0, "a draft is not the card");
  assert.equal(await page.locator("#toast").innerText(), SAID.draftMade);
  await box(page).getByRole("button", { name: USE_IT }).click();
  await page.waitForTimeout(400);
  const done = await box(page).locator(".about-rows .row-item").allInnerTexts();
  const sent = await writes(page);
  await page.close();
  assert.equal(done.length, 1);
  assert.match(done[0], /Works on Atlas/);
  assert.deepEqual(sent.map((w) => w.action), ["propose", "approve"]);
});

await check("Not now throws the draft away and the card stays as it was", async () => {
  const page = await memoryTab({ about: { enabled: true, lines: LINES, draftAdded: ["Likes tea"] } });
  await box(page).getByRole("button", { name: NOT_NOW }).click();
  await page.waitForTimeout(400);
  const text = await box(page).innerText();
  const sent = await writes(page);
  await page.close();
  assert.doesNotMatch(text, /Likes tea/);
  assert.deepEqual(sent.map((w) => w.action), ["reject"]);
});

await check("writing a line yourself sends ONE add with its section; Remove sends ONE remove", async () => {
  const page = await memoryTab({ about: ON });
  await box(page).getByPlaceholder("Write a line about you").fill("  Prefers mornings ");
  await box(page).getByPlaceholder(/^Section/).fill("Habits");
  await box(page).getByRole("button", { name: "Add line" }).click();
  await page.waitForTimeout(400);
  const heads = await box(page).locator("h3").allInnerTexts();
  await box(page).locator(".row-item", { hasText: "Lives in York" }).getByRole("button", { name: "Remove" }).click();
  await page.waitForTimeout(400);
  const left = await box(page).innerText();
  const sent = await writes(page);
  await page.close();
  assert.ok(heads.includes("Habits"));
  assert.doesNotMatch(left, /Lives in York/);
  assert.deepEqual(sent, [
    { cmd: "brain_about_act", action: "add", text: "Prefers mornings", section: "Habits" },
    { cmd: "brain_about_act", action: "remove", text: "Lives in York" }]);
});

await check("an empty line is not sent", async () => {
  const page = await memoryTab({ about: ON });
  await box(page).getByRole("button", { name: "Add line" }).click();
  await page.waitForTimeout(200);
  const sent = await writes(page);
  await page.close();
  assert.deepEqual(sent, []);
});

await check("the weekly check: at most five lines, one tap each, then done", async () => {
  const many = Array.from({ length: 7 }, (_, i) => ({ text: `Line number ${i}`, by: "fact", section: "Everyday",
    confirmed: NOW - 86400 * (30 - i) }));
  const page = await memoryTab({ about: { enabled: true, lines: many, checkDue: true } });
  const check1 = page.locator(".about-check");
  assert.equal((await check1.locator("h3").innerText()).trim(), CHECK_TITLE);
  assert.equal(await check1.locator(".row-item").count(), 5, "never more than five");
  const yes = STILL_RIGHT;
  for (let i = 0; i < 4; i++) {
    await check1.locator(".row-item").first().getByRole("button", { name: yes, exact: true }).click();
    await page.waitForTimeout(350);
  }
  assert.equal(await page.locator(".about-check .row-item").count(), 1, "one left after four taps");
  await page.locator(".about-check .row-item").first().getByRole("button", { name: NOT_ANY_MORE }).click();
  await page.waitForTimeout(500);
  const sent = await writes(page);
  const gone = await page.locator(".about-check").count();
  const toast = await page.locator("#toast").innerText();
  await page.close();
  assert.deepEqual(sent.map((w) => w.action), ["check_answer", "check_answer", "check_answer",
    "check_answer", "check_answer", "check_done"]);
  assert.deepEqual(sent.slice(0, 5).map((w) => w.stillRight), [true, true, true, true, false]);
  assert.equal(gone, 0, "the check goes away when it is done");
  assert.equal(toast, CHECK_DONE_NOTE);
});

await check("\"Ask me tomorrow\" sends one check_later and the check goes", async () => {
  const page = await memoryTab({ about: { ...ON, checkDue: true } });
  await page.locator(".about-check").getByRole("button", { name: "Ask me tomorrow" }).click();
  await page.waitForTimeout(400);
  const sent = await writes(page);
  const gone = await page.locator(".about-check").count();
  await page.close();
  assert.deepEqual(sent.map((w) => w.action), ["check_later"]);
  assert.equal(gone, 0);
});

await check("no check while it is not due, or while the card is off", async () => {
  const a = await memoryTab({ about: ON });
  const b = await memoryTab({ about: { enabled: false, lines: LINES, checkDue: true } });
  const none = [await a.locator(".about-check").count(), await b.locator(".about-check").count()];
  await a.close();
  await b.close();
  assert.deepEqual(none, [0, 0]);
});

await check("on a stale link every change is greyed", async () => {
  const page = await memoryTab({ about: { ...ON, draftAdded: ["Likes tea"], checkDue: true },
    link: { stale: true } });
  const names = [TURN_OFF, USE_IT, NOT_NOW, "Remove", "Add line", STILL_RIGHT, NOT_ANY_MORE];
  const state = {};
  for (const n of names) {
    const b = box(page).getByRole("button", { name: n, exact: true });
    state[n] = (await b.count()) ? await b.first().isDisabled() : "missing";
  }
  await page.close();
  assert.deepEqual(state, Object.fromEntries(names.map((n) => [n, true])));
});

await check("hidden with the other memory lists until Windows Hello says it is you", async () => {
  const page = await memoryTab({ about: ON, security: { hidden: true } });
  const text = await box(page).innerText();
  await page.close();
  assert.doesNotMatch(text, /York|Tuesdays|knee/);
  assert.match(text, /hidden until Windows Hello/);
  assert.ok(text.includes(TURN_OFF), "the switch stays");
});

await check("a PC without the card: the section says so and offers nothing", async () => {
  const page = await memoryTab({});
  const text = await box(page).innerText();
  const buttons = await box(page).locator("button").count();
  await page.close();
  assert.equal(text.trim(), ABOUT_MISSING);
  assert.equal(buttons, 0);
});

/* ── CONTROL: the Rust ────────────────────────────────────────────────── */

await check("CONTROL: brain_about_act is held on a stale link, one action per call, Brain only", async () => {
  const rs = read("src-tauri/src/brain/about.rs");
  const f = rs.slice(rs.indexOf("pub async fn brain_about_act("));
  const body = f.slice(0, f.indexOf("\n}\n"));
  assert.ok(body.indexOf("require_link_live") >= 0
    && body.indexOf("require_link_live") < body.indexOf(".post("), "not held on a stale link");
  assert.ok(body.indexOf("private_hidden") >= 0
    && body.indexOf("private_hidden") < body.indexOf(".post("),
  "a change is possible while the words are hidden");
  assert.match(rs, /const ALLOWED_WHILE_HIDDEN: \[&str; 2\] = \["switch", "reject"\];/);
  const list = rs.slice(rs.indexOf("pub async fn brain_about("));
  assert.match(list.slice(0, list.indexOf("\n}\n")), /private_hidden/,
    "the card is not hidden with the other memory lists");
  for (const cmd of ["brain_about", "brain_about_act"]) {
    assert.match(read("src-tauri/build.rs"), new RegExp(`"${cmd}"`));
    assert.match(read("src-tauri/src/lib.rs"), new RegExp(`brain::about::${cmd},`));
    const sets = read("src-tauri/permissions/surfaces.toml").split("[[set]]").slice(1);
    const holders = sets.filter((s) => s.includes(`"allow-${cmd.replace(/_/g, "-")}"`))
      .map((s) => s.match(/identifier = "([^"]+)"/)[1]);
    assert.deepEqual(holders, ["brain-memory"], cmd);
    assert.match(read(`src-tauri/permissions/autogenerated/${cmd}.toml`),
      new RegExp(`commands.allow = \\["${cmd}"\\]`));
  }
  assert.match(read("src-tauri/src/brain/routes.rs"), /"\/api\/memory\/shared",/);
  assert.match(read("src/brain.js"), /SAID as ABOUT_SAID/);
  assert.match(read("package.json"), /node tests\/about-card\.mjs/, "not in test:ui");
});

await browser.close();
close();
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}`
  : "\n\"About you\": the owner's yes for every change, one tap per line, held on a stale link");
process.exit(fails.length ? 1 : 0);
