/**
 * The Story desk's Listen and Write tabs (src/stories-write.js, src/stories-audio.js), driven in a
 * real browser with a stubbed bridge and Chromium's pretend microphone.
 *
 * What is proved: recording is sent in pieces while it goes and finished with its true size (and can
 * be sent again if the PC says not all of it arrived); a recording plays in pieces and the line being
 * said lights up; talking into the page puts words at the cursor; the page saves itself, and a page
 * changed somewhere else keeps what was typed; "Read it to me" plays the person's own voice for a
 * quotation; "Family is here" hides what is private.
 *
 * The bridge is a stand-in: the answers copy the shapes of backend/jarvis_story_desk.py.
 */
import assert from "node:assert/strict";
import { chromium } from "playwright";
import { CHROME, serve } from "./uikit.mjs";

const server = await serve();
const browser = await chromium.launch({
  ...(CHROME ? { executablePath: CHROME } : {}),
  args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
    "--autoplay-policy=no-user-gesture-required"],
});

const fails = [];
const check = async (name, fn) => {
  try {
    await fn();
    console.log(`ok    ${name}`);
  } catch (e) {
    fails.push(name);
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};

/** Runs inside the page: a PC that answers like the Story desk. */
function fakePc() {
  const calls = [];
  const pc = { calls, finishRefusals: 0, changedElsewhere: false, sha: 1 };
  const text = 'The stove was green.\n\nShe said, "I still cannot smell coffee without hearing her." '
    + "Then she laughed.\n\nWe sold it the the next year.";
  const lines = [
    { i: 1, at: 0, speaker: "Speaker 1", words: "Tell me about the house." },
    { i: 2, at: 5, speaker: "Speaker 2", words: "I still cannot smell coffee without hearing her." },
    { i: 3, at: 16, speaker: "Speaker 2", words: "We sold it the next year." },
  ];
  const wav = (seconds) => {
    const n = Math.round(seconds * 8000);
    const bytes = new Uint8Array(44 + n * 2);
    const view = new DataView(bytes.buffer);
    const put = (at, s) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
    put(0, "RIFF");
    view.setUint32(4, 36 + n * 2, true);
    put(8, "WAVEfmt ");
    view.setUint32(16, 16, true);
    view.setUint16(20, 1, true);
    view.setUint16(22, 1, true);
    view.setUint32(24, 8000, true);
    view.setUint32(28, 16000, true);
    view.setUint16(32, 2, true);
    view.setUint16(34, 16, true);
    put(36, "data");
    view.setUint32(40, n * 2, true);
    let out = "";
    for (let i = 0; i < bytes.length; i += 0x8000) out += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return btoa(out);
  };
  const recording = () => ({ id: "r_1", title: "The farm kitchen", added: "2026-12-25", seconds: 40,
    transcript: "ready", transcript_said: "", marks: 2, about: "" });
  const person = () => ({ ok: true, id: "p_1", name: "Rose", consent: "yes", share: "us", form: "short",
    recordings: [recording()], aside: [], facts: [{ id: "f_1", kind: "memory", words: "Sold in 1962." }],
    pages: [{ id: "g_1", title: "The green stove", words: 20, state: "rough", changed_since: false }],
    marks: [], board: [], care: [], notes: [], sittings: [], noticed: [], files: [], asked: [],
    profile: {}, progress: { board: {} }, years: { years: [], gaps: [] }, card: { waiting: false, said: "" },
    notice: false, goal: "unsure", next: "" });
  const offer = { line: "This is story work: the General preset would suit it better than Coding. Switch?",
    why: "Both run the same model.", choices: [{ id: "switch", label: "Switch to General" },
      { id: "not_now", label: "Not now" }, { id: "never", label: "Don't suggest this again" }] };
  const desk = { ok: true, preset_offer: offer, state: "ready", folder: "C:/Stories", choices: [], said: "",
    people: [{ id: "p_1", name: "Rose", recordings: 1, pages: 1, next: "" },
      { id: "p_2", name: "Bo", recordings: 0, pages: 0, next: "" }], forms: [], shares: [], consents: [],
    fact_kinds: [{ id: "memory", name: "Memory" }], prompts: [], guide: [],
    manners: [{ id: "story", name: "Like a story" }], voices: [{ id: "same", name: "Same as Atlas" }],
    columns: [{ id: "ask", name: "To ask" }], tags: [], care_kinds: [], goals: [], noticed_kinds: [], went: [],
    angles: [], eyes: [{ id: "stranger", name: "A stranger" }],
    page_states: [{ id: "rough", name: "Rough" }, { id: "agreed", name: "They are happy with it" }] };

  function get(q) {
    if (q.what === "desk") return desk;
    if (q.what === "person") return person();
    if (q.what === "page") {
      return { ok: true, id: "g_1", title: "The green stove", text, sha: String(pc.sha), state: "rough",
        changed_since: false, editor: { stage: "Get it down", say: "Don't fix yet.", try: ["check"] },
        sizes: { words: 20 } };
    }
    if (q.what === "recording") {
      return { ok: true, ...recording(), lines, speakers: ["Speaker 1", "Speaker 2"], piece: 15, marks: [
        { id: "m_1", rec: "r_1", at: 5, words: "coffee" },
        { id: "m_2", rec: "r_1", at: 16, until: 20, out: true, words: "PRIVATE BIT" },
        { id: "m_3", rec: "r_1", at: 8, until: 9, out: true, words: "MID LINE" }] };
    }
    if (q.what === "audio") {
      const from = Number(q.from);
      const seconds = Math.max(0, Math.min(15, 40 - from));
      return { ok: true, from, seconds, last: from + seconds >= 40, wav: seconds ? wav(seconds) : "" };
    }
    return { ok: false, said: "No such part." };
  }

  function post(b) {
    if (b.do === "upload_start") return { ok: true, upload: "u_1", chunk: 2097152, said: "Ready." };
    if (b.do === "upload_chunk") return { ok: true, seq: b.seq };
    if (b.do === "upload_finish") {
      if (b.cancel) return { ok: true, said: "Nothing was kept." };
      if (pc.finishRefusals > 0) {
        pc.finishRefusals -= 1;
        return { status: 409, ok: false, said: "Not all of it arrived, so it is not saved yet." };
      }
      return { ok: true, said: "The recording is saved on this PC.", rec: "r_1" };
    }
    if (b.do === "dictate") return { ok: true, words: "we had a red barn" };
    if (b.do === "page_save") {
      if (pc.changedElsewhere) {
        return { status: 409, ok: false, said: "This page was changed somewhere else, like in Obsidian." };
      }
      pc.sha += 1;
      return { ok: true, said: "Saved.", sha: String(pc.sha) };
    }
    if (b.do === "aloud") {
      const source = b.text;
      const quote = source.indexOf('"I still');
      const end = source.indexOf('hearing her."') + 'hearing her."'.length;
      return { ok: true, manner: "story", pieces: [
        { from: 0, to: 20, text: "The stove was green.", talk: false, rest: 0.05 },
        { from: quote, to: end, text: "I still cannot smell coffee", talk: true, rest: 0.05,
          real: { rec: "r_1", from: 5, until: 6 } }] };
    }
    if (b.do === "say") return { ok: true, wav: wav(0.3) };
    if (b.do === "listen") {
      return { ok: true, line: lines[1], why: "A clear picture.", question: "What did the kitchen smell like?" };
    }
    if (b.do === "feedback" && b.kind === "eyes") {
      return { ok: true, viewpoint: "A stranger", said: "These are guesses about a reader.",
        notes: [{ quote: "The stove was green.", might: "They might wonder whose stove.", ask: "Whose was it?" }] };
    }
    if (b.do === "feedback" && b.kind === "people") {
      return { ok: true, said: "Who is in it, and where.", differ: [{ words: "1962", other: "1963" }],
        people: [{ name: "Harold", times: 2, lines: ["Harold came home."] }] };
    }
    if (b.do === "feedback") {
      return { ok: true, said: "Only what I noticed.", sizes: { words: 20, minutes: 1, paragraphs: 3, average: 7 },
        notes: [{ kind: "care", para: 3, quote: "the next year", say: "SECRET CARE", why: "You decide." },
          { kind: "double", para: 3, quote: "the the", say: "The same word twice.", why: "A slip." }] };
    }
    return { ok: true, said: "Saved." };
  }

  window.__pc = pc;
  window.__destroyed = 0;
  window.__streams = [];
  const media = navigator.mediaDevices;
  const real = media.getUserMedia.bind(media);
  media.getUserMedia = async (want) => {
    const stream = await real(want);
    window.__streams.push(stream);
    return stream;
  };
  window.__TAURI__ = { window: { getCurrentWindow: () => ({ destroy: async () => { window.__destroyed += 1; } }) },
    event: { listen: async () => () => {} }, core: { invoke: async (command, args) => {
    if (command === "story_grammar") {
      const at = args.text.indexOf("the the");
      return at < 0 ? [] : [{ from: at, to: at + 7, kind: "repeat", say: "Twice?", words: ["the"] }];
    }
    if (command === "stories_family") return null;
    const body = command === "stories_get" ? args.query : args.body;
    calls.push({ command, body: { ...body, data: body.data && body.data.length, wav: body.wav && body.wav.length } });
    const answer = command === "stories_get" ? get(body) : post(body);
    const status = answer.status || (answer.ok ? 200 : 400);
    return { status, body: answer };
  } } };
}

const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, permissions: ["microphone"] });
const page = await context.newPage();
const errors = [];
page.on("pageerror", (e) => errors.push(String(e)));
await page.addInitScript(fakePc);
await page.goto(`${server.base}/stories.html`);

const sent = (verb) => page.evaluate((v) => window.__pc.calls.filter((c) => c.body.do === v).map((c) => c.body), verb);
const asked = (what) => page.evaluate(
  (w) => window.__pc.calls.filter((c) => c.body.what === w).map((c) => c.body), what);
const until = async (fn, what, ms = 8000) => {
  const end = Date.now() + ms;
  while (!(await fn())) {
    if (Date.now() > end) throw new Error(`timed out waiting for ${what}`);
    await page.waitForTimeout(100);
  }
};

await check("opening the desk on a preset not set up for writing offers General, and never switches itself", async () => {
  await until(async () => page.locator("#st-preset-offer").isVisible(), "the offer");
  assert.equal((await sent("preset_answer")).length, 0);
  await page.getByRole("button", { name: "Not now" }).click();
  await until(async () => (await sent("preset_answer")).length === 1, "the answer");
  assert.equal((await sent("preset_answer"))[0].act, "not_now");
  assert.equal(await page.locator("#st-preset-offer").count(), 0);
});

await page.getByText("Rose").first().click();
await page.click("#st-tab-listen");

await check("a recording is sent while it goes, finished with its size, and can be sent again", async () => {
  await page.evaluate(() => { window.__pc.finishRefusals = 1; });
  await page.getByRole("button", { name: "Start recording" }).click();
  await until(async () => (await sent("upload_start")).length === 1, "the upload to start");
  assert.equal((await sent("upload_start"))[0].recorded, true);
  await page.waitForTimeout(2500);
  await page.locator(".sw-recbar").getByRole("button", { name: "Stop and keep" }).click();
  await until(async () => page.getByRole("button", { name: "Send it again" }).isVisible(), "the refusal");
  assert.match(await page.locator(".sw-record").innerText(), /Not all of it arrived/);
  const first = (await sent("upload_finish"))[0];
  assert.ok(first.bytes > 1000, `bytes was ${first.bytes}`);
  await page.getByRole("button", { name: "Send it again" }).click();
  await until(async () => (await sent("upload_finish")).filter((b) => !b.cancel).length === 2, "the second finish");
  const all = (await sent("upload_finish")).filter((b) => !b.cancel);
  assert.equal(all[1].bytes, first.bytes);
});

await check("a recording plays in pieces and the line being said lights up", async () => {
  await page.locator("#st-listen .sw-item", { hasText: "The farm kitchen" }).click();
  await page.locator("#st-listen .sw-play").click();
  await until(async () => (await asked("audio")).some((q) => q.from === 15), "the next piece to be fetched");
  await page.locator("#st-listen input.sw-seek").fill("17");
  await page.locator("#st-listen input.sw-seek").dispatchEvent("change");
  await until(async () => (await page.locator(".sw-line.on").innerText()).includes("We sold it"), "line 3");
  await page.getByRole("button", { name: "Back 10 seconds" }).click();
  await until(async () => (await page.locator(".sw-line.on").innerText()).includes("coffee"), "line 2");
  await page.locator("#st-listen .sw-play").click();
  assert.equal(await page.locator("#st-listen .sw-play").textContent(), "Play");
});

await check("a kept-out moment that starts in the middle of a line is crossed through", async () => {
  const out = await page.locator(".sw-line.out").allInnerTexts();
  assert.ok(out.some((t) => t.includes("coffee") && t.includes("Kept out")), JSON.stringify(out));
});

await check("a microphone that drops mid-recording still ends and keeps what it heard", async () => {
  const finishes = async () => (await sent("upload_finish")).filter((b) => !b.cancel).length;
  const before = await finishes();
  await page.getByRole("button", { name: "Start recording" }).click();
  await until(async () => page.locator(".sw-recbar").isVisible(), "the recording to start");
  await page.waitForTimeout(1500);
  await page.evaluate(() => {
    for (const track of window.__streams.at(-1).getTracks()) {
      track.stop();
      track.dispatchEvent(new Event("ended"));
    }
  });
  await page.waitForTimeout(1000);
  const stop = page.locator(".sw-recbar").getByRole("button", { name: "Stop and keep" });
  if (await stop.isVisible()) await stop.click();
  await until(async () => (await finishes()) === before + 1, "the recording to be finished");
  await until(async () => !(await page.locator(".sw-recbar").isVisible()), "the recording bar to go");
});

await check("Listen with me is off until pressed, and its question can go on the board", async () => {
  assert.equal((await sent("listen")).length, 0);
  await page.getByRole("button", { name: "Listen with me: off" }).click();
  await page.getByRole("button", { name: "Ask Atlas now" }).click();
  await page.getByRole("button", { name: "Put this question on the board" }).click();
  await until(async () => (await sent("card")).length === 1, "the card");
  assert.equal((await sent("card"))[0].col, "ask");
  assert.equal((await sent("card"))[0].by, "atlas");
});

await page.click("#st-tab-write");
await page.locator("#st-write .sw-item", { hasText: "The green stove" }).click();
const box = page.locator("textarea.sw-page");

await check("talking it in puts the words at the cursor, and the page saves itself", async () => {
  await box.evaluate((t) => { t.focus(); t.setSelectionRange(t.value.length, t.value.length); });
  await page.getByRole("button", { name: "Talk it in" }).click();
  await page.waitForTimeout(1200);
  await page.getByRole("button", { name: "Stop talking" }).click();
  await until(async () => (await box.inputValue()).endsWith("next year. we had a red barn"), "the words");
  assert.ok((await sent("dictate"))[0].wav > 1000);
  await until(async () => (await sent("page_save")).length === 1, "the save", 6000);
  assert.equal((await sent("page_save"))[0].was, "1");
  await box.press("Control+z");
  assert.ok((await box.inputValue()).endsWith("next year."), "Ctrl+Z takes the words out");
});

await check("Read it to me says each piece and plays their own voice for the quotation", async () => {
  await box.evaluate((t) => t.setSelectionRange(0, 0));
  const before = (await asked("audio")).length;
  await page.locator(".sw-readbar").getByRole("button", { name: "Read", exact: true }).click();
  await until(async () => (await sent("say")).length >= 1, "a sentence to be spoken");
  await until(async () => (await asked("audio")).length > before, "their recording");
  assert.equal((await asked("audio")).at(-1).from, 5);
  await until(async () => page.locator(".sw-page").isVisible(), "the page to come back", 10000);
});

await check("a spelling fix happens only when pressed", async () => {
  await page.getByRole("button", { name: "Spelling" }).click();
  assert.ok((await box.inputValue()).includes("the the"));
  await page.getByRole("button", { name: 'Use "the"' }).click();
  assert.ok(!(await box.inputValue()).includes("the the"));
});

await check("a page changed somewhere else keeps the words and offers a copy", async () => {
  await page.evaluate(() => { window.__pc.changedElsewhere = true; });
  await box.press("End");
  await box.type(" MY NEW WORDS");
  await until(async () => page.getByRole("button", { name: "Copy my words" }).isVisible(), "the warning", 6000);
  assert.ok((await box.inputValue()).includes("MY NEW WORDS"));
  assert.match(await page.locator(".sw-conflict").innerText(), /changed somewhere else/);
});

await check("the close button waits while words are unsaved, then closes on a second go", async () => {
  assert.equal(await page.evaluate(async () => window.Stories.beforeClose()), false);
  assert.equal(await page.evaluate(() => window.__destroyed), 0);
  assert.equal(await page.evaluate(async () => window.Stories.beforeClose()), true);
  assert.equal(await page.evaluate(() => window.__destroyed), 1);
});

await check("picking another person does not throw away unsaved writing", async () => {
  await page.evaluate(() => window.Stories.openPerson("p_2"));
  assert.equal(await page.evaluate(() => window.Stories.state.personId), "p_1");
  assert.ok((await box.inputValue()).includes("MY NEW WORDS"));
});

await check("a mistaken page can be set aside, after a second press", async () => {
  await page.evaluate(() => { window.__pc.changedElsewhere = false; });
  await page.locator("#st-write").getByRole("button", { name: "Open the other version" }).click();
  await page.locator("#st-write").getByRole("button", { name: "My words here will go. Open it?" }).click();
  await until(async () => !(await box.inputValue()).includes("MY NEW WORDS"), "the other version");
  await page.getByRole("button", { name: "Set this page aside" }).click();
  assert.equal((await sent("page_aside")).length, 0);
  await page.getByRole("button", { name: "Set it aside? It is not deleted" }).click();
  await until(async () => (await sent("page_aside")).length === 1, "the move");
  await page.locator("#st-write .sw-item", { hasText: "The green stove" }).click();
});

await check("Through other eyes and Who is in this show what the PC said", async () => {
  await page.getByRole("button", { name: "Through other eyes" }).click();
  await until(async () => (await page.locator(".sw-editor").innerText()).includes("They might wonder"), "the view");
  assert.match(await page.locator(".sw-note-said").innerText(), /guesses about a reader/);
  assert.equal((await sent("feedback")).at(-1).who, "stranger");
  await page.getByRole("button", { name: "Who is in this" }).click();
  await until(async () => (await page.locator(".sw-editor").innerText()).includes("Harold (2 times)"), "names");
  assert.match(await page.locator(".sw-editor").innerText(), /Or: 1963/);
});

await check("a suggested Editor button keeps its solid fill when pressed, so its words stay readable", async () => {
  const check_ = page.getByRole("button", { name: "Look for slips" });
  const fill = () => check_.evaluate((b) => getComputedStyle(b).backgroundColor);
  await page.mouse.move(0, 0);
  const before = await fill();
  await check_.click();
  await page.mouse.move(0, 0);
  await until(async () => (await check_.getAttribute("class")).includes("on"), "it to be pressed");
  assert.ok((await check_.getAttribute("class")).includes("st-primary"));
  assert.equal(await fill(), before);
});

await check("Family is here hides what is private", async () => {
  await page.getByRole("button", { name: "Look for slips" }).click();
  await until(async () => (await page.locator(".sw-editor").innerText()).includes("SECRET CARE"), "the note");
  await page.click("#st-family");
  await until(async () => !(await page.locator(".sw-editor").innerText()).includes("SECRET CARE"), "it to hide");
  await page.click("#st-tab-listen");
  assert.ok(!(await page.locator("#st-listen").innerText()).includes("PRIVATE BIT"));
});

await check("nothing on the page broke", async () => assert.deepEqual(errors, []));

await browser.close();
server.close();
if (fails.length) {
  console.log(`\n${fails.length} failed`);
  process.exit(1);
}
console.log("\nall passed");
