/**
 * "Which note did you mean?" - the buttons under the quickbar's answer
 * (X-Jarvis-Route `choices`, docs/JARVIS-API.md "A question with choices").
 * A tap sends the number as typed words; a new message drops the buttons.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as K from "./uikit.mjs";

const { base, close } = await K.serve();
const browser = await K.launch();
const route = "\u001fjarvis-route:" + JSON.stringify({
  quick: "note_which",
  choices: [
    { id: "1", label: "Practice/Zebra.md", description: "The note in Practice" },
    { id: "2", label: "Zebra.md", description: "The note at the top of your vault" },
  ],
});
const body = ['data: {"choices":[{"delta":{"content":"Which one?"}}]}', "data: [DONE]"];

try {
  const page = await K.open(browser, base, "index.html",
    { chatReplies: [[route, ...body], body] }, { width: 750, height: 700 });
  await page.locator("#prompt").fill("add milk to my zebra note");
  await page.locator("#prompt").press("Enter");
  await page.waitForTimeout(400);
  const buttons = page.locator("#answer-choices button");
  assert.deepEqual(await buttons.allTextContents(), ["1. Practice/Zebra.md", "2. Zebra.md"]);
  await buttons.nth(1).click();
  await page.waitForTimeout(400);
  const sent = await page.evaluate(() =>
    window.__calls.filter(([c]) => c === "stream_chat").map(([, a]) => a.messages.at(-1)));
  assert.equal(sent.length, 2, "a tap sends exactly one message");
  assert.equal(sent[1].content, "2");
  assert.equal(sent[1].provenance, "typed");
  assert.equal(await buttons.count(), 0, "the buttons stayed after the tap");
  console.log("ok    the choices are buttons, and a tap sends the number");

  // Atlas's own question (`: jarvis-choices`, 2026-12-13): the options come
  // at the END of the stream, not in the header, and a tap sends the
  // choice's own words - what the owner could have typed - not a number.
  const asked = [
    'data: {"choices":[{"delta":{"content":"Which do you want?\\n- **Keep it**\\n- **Clear it**"}}]}',
    ': jarvis-choices ' + JSON.stringify({ choices: [
      { id: "1", label: "Keep it", description: "", say: "Keep it" },
      { id: "2", label: "Clear it", description: "", say: "Clear it" },
      { id: "9", label: "junk", say: "junk" },
    ] }),
    'data: {"choices":[{"delta":{},"finish_reason":"stop"}]}',
    "data: [DONE]",
  ];
  const own = await K.open(browser, base, "index.html",
    { chatReplies: [asked, body] }, { width: 750, height: 700 });
  await own.locator("#prompt").fill("tidy my downloads");
  await own.locator("#prompt").press("Enter");
  await own.waitForTimeout(400);
  const ownButtons = own.locator("#answer-choices button");
  assert.deepEqual(await ownButtons.allTextContents(), ["Keep it", "Clear it"],
    "Atlas's own choices are buttons with their own words, and a bad id is left out");
  await ownButtons.nth(1).click();
  await own.waitForTimeout(400);
  const ownSent = await own.evaluate(() =>
    window.__calls.filter(([c]) => c === "stream_chat").map(([, a]) => a.messages.at(-1)));
  assert.equal(ownSent.length, 2, "a tap on Atlas's own choice sends exactly one message");
  assert.equal(ownSent[1].content, "Clear it");
  assert.equal(ownSent[1].provenance, "typed");
  assert.equal(await ownButtons.count(), 0);
  console.log("ok    Atlas's own question is buttons, and a tap sends the choice's words");

  // The main window (jarvis_hud.html): its own offerChoices(), run for real.
  const hud = readFileSync(new URL("../src/jarvis_hud.html", import.meta.url), "utf8");
  const from = hud.indexOf("function offerChoices(");
  const fn = hud.slice(from, hud.indexOf("\n}\n", from) + 2);
  const bare = await browser.newPage();
  await bare.setContent('<div id="log"><div class="msg"><div class="body">Which?</div></div></div><textarea id="input">half written</textarea>');
  await bare.addScriptTag({ content: `const $ = (id) => document.getElementById(id); const S = {}; window.sent = [];
    function send(){ window.sent.push([$("input").value, S.inputTag]); $("input").value = ""; }
    ${fn}
    offerChoices(document.querySelector(".body"), { choices: [{ id: "1", label: "a.md" }, { id: "2", label: "<b>.md" }] });` });
  assert.deepEqual(await bare.locator(".answer-choices button").allTextContents(), ["1. a.md", "2. <b>.md"]);
  await bare.locator(".answer-choices button").nth(0).click();
  assert.deepEqual(await bare.evaluate(() => window.sent), [["1", "typed"]]);
  assert.equal(await bare.locator("#input").inputValue(), "half written");
  assert.equal(await bare.locator(".answer-choices").count(), 0);
  console.log("ok    the main window's choices send the number and keep the draft");

  await bare.setContent('<div id="log"><div class="msg"><div class="body">Want me to?</div></div></div><textarea id="input">half</textarea>');
  await bare.addScriptTag({ content: `const $ = (id) => document.getElementById(id); const S = {}; window.sent = [];
    function send(){ window.sent.push([$("input").value, S.inputTag]); $("input").value = ""; }
    ${fn}
    offerChoices(document.querySelector(".body"), { choices: [{ id: "1", label: "Yes", say: "Yes" }, { id: "2", label: "No", say: "No" }] });` });
  assert.deepEqual(await bare.locator(".answer-choices button").allTextContents(), ["Yes", "No"]);
  await bare.locator(".answer-choices button").nth(0).click();
  assert.deepEqual(await bare.evaluate(() => window.sent), [["Yes", "typed"]]);
  assert.equal(await bare.locator("#input").inputValue(), "half");
  console.log("ok    the main window's own-question choices send their words");

  // ...and the main window's stream reader keeps them for that call.
  for (const needle of ["jarvis-choices", "askedChoices = JSON.parse(asked[1]).choices",
    "askedChoices = j.jarvis_choices", "offerChoices(shownNode, Array.isArray(askedChoices)"]) {
    assert.ok(hud.includes(needle), `jarvis_hud.html reads Atlas's own choices (${needle})`);
  }
  console.log("ok    the main window reads the choices line and the stream:false field");
} finally {
  await browser.close();
  await close();
}
