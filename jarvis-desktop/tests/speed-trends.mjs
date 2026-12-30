/**
 * "How Atlas is doing" (the owner's ask, 2026-12-30): the simple page, the
 * detailed one and its chips (trends.js, src-tauri/src/brain/speed_trends.rs).
 * The numbers are made up, in the contract file the phone's test reads too.
 * Set JARVIS_SHOTS=<folder> to keep pictures of the two pages.
 */
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import * as K from "./uikit.mjs";

const here = path.dirname(fileURLToPath(import.meta.url));
const read = (p) => fs.readFileSync(path.join(here, "..", p), "utf8");
const DATA = JSON.parse(read("../jarvis-client/app/src/test/resources/contract/speed-trends.json"));
const SHOTS = process.env.JARVIS_SHOTS;

const { base, close } = await K.serve();
const browser = await K.launch();
const fails = [];
async function check(name, run) {
  try { await run(); console.log(`ok   ${name}`); }
  catch (error) { fails.push(name); console.log(`FAIL ${name}\n${error.stack}`); }
}

async function models(extra = {}) {
  const page = await K.open(browser, base, "brain.html", { brain: { ...K.BRAIN, ...extra } },
    { width: 1100, height: 900 });
  await page.locator("#tab-faculties").click();
  await page.waitForTimeout(300);
  return page;
}

async function shot(page, name) {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.locator("#trends-card").screenshot({ path: path.join(SHOTS, name) });
}

await check("the simple page first, then one tap to the detailed one", async () => {
  const page = await models({ speed_trends: DATA });
  assert.equal(await page.locator("#trends-card").isVisible(), false);
  await page.locator("#trends-open").click();
  await page.locator("#trends .trends-big").first().waitFor();
  const simple = await page.locator("#trends").innerText();
  assert.match(simple, /Answers, last 7 days/i);
  assert.match(simple, /148/);
  assert.match(simple, /21 more than the 7 days before/);
  assert.match(simple, /Atlas started writing sooner than last week\./);
  assert.match(simple, /Records start on 1 September\./);
  assert.match(simple, /Today, so far/);
  assert.equal(await page.locator("#trends select").count(), 0);
  await shot(page, "pc-1-simple.png");

  await page.locator("#trends").getByRole("button", { name: "More detail" }).click();
  await page.locator("#trends select").first().waitFor();
  await page.locator("#trends").getByRole("button", { name: "30 days" }).click();
  await page.locator("#trends").getByRole("button", { name: "Starts writing" }).click();
  await page.waitForTimeout(200);
  const detail = await page.locator("#trends").innerText();
  assert.match(detail, /By model/i);
  assert.match(detail, /example-model-8b/);
  assert.match(detail, /Web search/);
  assert.equal(await page.locator("#trends .trends-bars").count(), 1);
  await shot(page, "pc-2-detail.png");

  await page.locator("#trends select").nth(1).selectOption("without");
  await page.waitForTimeout(200);
  const asked = await page.evaluate(() => window.__trendsReads.at(-1));
  assert.deepEqual(asked, { days: 30, model: null, tools: "without" });

  await page.locator("#trends-close").click();
  assert.equal(await page.locator("#trends-card").isVisible(), false);
  await page.close();
});

await check("hidden tools say why, and an older PC says so plainly", async () => {
  let page = await models({ speed_trends: { ...DATA, tools: [], tools_hidden: "Hidden now." } });
  await page.locator("#trends-open").click();
  await page.locator("#trends").getByRole("button", { name: "More detail" }).click();
  const said = await page.locator("#trends").innerText();
  assert.match(said, /Hidden now\./);
  assert.doesNotMatch(said, /Web search/);
  await page.close();
  page = await models();
  await page.locator("#trends-open").click();
  await page.waitForTimeout(300);
  assert.match(await page.locator("#trends").innerText(), /run apply-patches\.ps1/);
  await page.close();
});

await check("CONTROL: the Brain's only, a read, and in the built app", async () => {
  const sets = read("src-tauri/permissions/surfaces.toml").split("[[set]]").slice(1);
  const holders = sets.filter((s) => s.includes('"allow-brain-speed-trends"'))
    .map((s) => s.match(/identifier = "([^"]+)"/)[1]);
  assert.deepEqual(holders, ["brain-read"]);
  assert.match(read("src-tauri/build.rs"), /"brain_speed_trends"/);
  assert.match(read("src-tauri/src/lib.rs"), /brain::speed_trends::brain_speed_trends,/);
  assert.match(read("src-tauri/src/brain/speed_trends.rs"), /words_hidden\(&app\)[\s\S]*hide_tools/);
});

await browser.close();
close();
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nHow Atlas is doing holds");
process.exit(fails.length ? 1 : 0);
