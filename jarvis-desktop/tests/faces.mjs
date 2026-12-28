/**
 * The Faces window.
 *
 * This is the reactor kit — 3,800 lines of hand-written Canvas 2D that draw
 * twenty procedural faces — brought in from `docs/reference/` where it was a
 * standalone page. Almost none of it is mine and none of it is touched, so
 * these tests are not about the drawing. They are about the three things that
 * were wrong with it as a page and would have stayed wrong as a window, plus
 * the one rule that keeps it from drifting again.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { execFileSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as K from "./uikit.mjs";
import { pythonFor, toolOnPath } from "./lib/python.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..");
const read = (p) => readFileSync(join(ROOT, p), "utf8");

/** The generators behind the animals live in the repository's own `tools/`
 *  and are Python; resolve `python3`/`python` once, and skip loudly where
 *  neither exists (tests/lib/python.mjs). */
const PY = pythonFor(join(ROOT, "..", "backend"));
/** Measured once: the shader-size check needs this tool as well as Python. */
const HAVE_GLSLANG = toolOnPath("glslangValidator");

const { base, close } = await K.serve();
let browser = await K.launch();
// On CI this suite has, several times, reached a point where page loads of
// faces.html timed out (main, #2617 and #2618, 2026-12-27/28). The cause is not
// known. A fresh browser and up to two more tries, each said out loud; a page
// that really will not load still fails on the third. The stuck browser is
// closed first (for at most 10 s) so it does not go on using the machine.
async function openPage(...args) {
  for (let attempt = 1; ; attempt++) {
    try {
      return await K.open(browser, ...args);
    } catch (e) {
      if (attempt >= 3 || !/page\.goto: Timeout/.test(e.message)) throw e;
      console.log("      (a page load hung - starting a fresh browser and trying again)");
      await Promise.race([browser.close().catch(() => {}),
                          new Promise((done) => setTimeout(done, 10000))]);
      browser = await K.launch();
    }
  }
}
const fails = [];
const check = async (name, fn) => {
  try { await fn(); PY.noteRan(); console.log(`ok    ${name}`); }
  catch (e) {
    if (PY.caught(name, e)) return; // counted and printed as a skip, not a pass or a failure
    fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};

const open = () => openPage(base, "faces.html", {}, { width: 1300, height: 950 });
/** The state, pattern, colour, quality and speed controls sit under one
 *  "Fine-tune" line, closed until asked for (2026-11-30). Open it the way a
 *  person does, with its own line. */
const openFineTune = (page) => page.locator("#fine-tune > summary").click();

/* ── One spec, not two ───────────────────────────────────────────────────── */

await check("the window binds every state the spec defines", async () => {
  // The kit pasted the spec inline, and that copy had drifted to seven states
  // against the live eight — so `banked` could not be bound at all, on the one
  // surface whose entire job is binding. Nothing could have caught it: two
  // hand-maintained copies of the same data do not complain.
  const spec = JSON.parse(read("src/jarvis-visual-spec.json"));
  const page = await open();
  await page.waitForTimeout(2500);
  const shown = await page.evaluate(() =>
    [...document.querySelectorAll("#states .chip")].map((b) => b.dataset.s));
  await page.close();
  assert.deepEqual(shown, spec.states.map((s) => s.id));
  assert.ok(shown.includes("banked"), "banked is still unbindable");
});

await check("the generated spec script matches the JSON it came from", async () => {
  // Regenerate and compare. If this fails, someone edited the generated file
  // or changed the JSON without re-running the generator.
  //
  // Line endings are normalised before comparing, and that is not a weakening:
  // the question is whether the generated CONTENT still matches, and which
  // newline the platform writes is not content. Python opens the output in
  // text mode, so on Windows this generator rewrites the file with CRLF while
  // the committed copy holds LF - identical text, 2421 bytes apart. Comparing
  // raw strings therefore passed only once the file had already been rewritten
  // (the second run of the day), and failed on a freshly checked-out tree; it
  // also left the working copy showing as modified every time. On Linux, which
  // is where CI compares it, both sides are LF and this changes nothing.
  if (!PY.have) return PY.skip("the generated spec script matches the JSON it came from");
  const lf = (text) => text.replace(/\r\n/g, "\n");
  const before = lf(read("src/faces-spec.js"));
  execFileSync(PY.cmd, [join(ROOT, "scripts", "build-faces-spec.py")], { cwd: ROOT });
  assert.equal(lf(read("src/faces-spec.js")), before,
    "src/faces-spec.js is out of date — run `npm run faces:spec`");
});

await check("every face and pattern in the spec has a card or a chip", async () => {
  const spec = JSON.parse(read("src/jarvis-visual-spec.json"));
  const page = await open();
  await page.waitForTimeout(2500);
  const got = await page.evaluate(() => ({
    cards: document.querySelectorAll("#grid .card").length,
    patterns: [...document.querySelectorAll("#patterns .chip")].map((b) => b.dataset.p),
  }));
  await page.close();
  assert.equal(got.cards, spec.faces.length, `${got.cards} cards for ${spec.faces.length} faces`);
  assert.deepEqual(got.patterns, spec.patterns.map((p) => p.id));
});

await check("a put-away face waits behind More faces, one press away", async () => {
  // The owner's pick of 2026-12-12 ("fewer look-alike faces"): the faces the
  // spec puts away keep their card, hidden until More faces is pressed.
  const spec = JSON.parse(read("src/jarvis-visual-spec.json"));
  const away = spec.faces.filter((f) => f.archived === true).map((f) => f.id);
  assert.ok(away.length > 0, "the spec puts no face away, so this checks nothing");
  const page = await open();
  await page.waitForTimeout(1500);
  const hiddenIds = () => page.evaluate(() => [...document.querySelectorAll("#grid .card")]
    .filter((c) => c.hidden).map((c) => c.dataset.face));
  const before = await hiddenIds();
  const words = await page.locator("#more-faces").innerText();
  await page.click("#more-faces");
  const shown = await hiddenIds();
  const pressed = await page.locator("#more-faces").getAttribute("aria-pressed");
  await page.click("#more-faces");
  const again = await hiddenIds();
  await page.close();
  assert.deepEqual(before.sort(), away.slice().sort(), "the hidden cards are not the put-away faces");
  assert.equal(words, `Show ${away.length} more faces`);
  assert.deepEqual(shown, [], "More faces left a card hidden");
  assert.equal(pressed, "true");
  assert.deepEqual(again.sort(), away.slice().sort(), "a second press did not put them away again");
});

/* ── The two defects it arrived with ─────────────────────────────────────── */

await check("the page declares its encoding", async () => {
  // It never had a charset. Every `·` and `—` rendered as mojibake, which is
  // most of the labels on the page.
  const html = read("src/faces.html");
  assert.match(html.slice(0, 200), /<meta charset="utf-8"/i);
  const page = await open();
  const kicker = await page.evaluate(() => document.querySelector(".lbl")?.textContent || "");
  await page.close();
  assert.ok(kicker.includes("·"), `the separator rendered as "${kicker}"`);
  assert.ok(!/Â|â€/.test(kicker), `mojibake survives: "${kicker}"`);
});

await check("nothing is fetched from the network", async () => {
  // The kit linked Google Fonts. The content security policy blocks a remote
  // stylesheet, so in the app it would have silently fallen back to system
  // fonts — the same bug already recorded for the HUD as entry 8.
  const html = read("src/faces.html");
  // The SVG namespace is a name, not an address: nothing is fetched from it.
  assert.ok(!/https?:\/\//.test(html.replace(/<!--[\s\S]*?-->/g, "").replace(/http:\/\/www\.w3\.org\/2000\/svg/g, "")),
    "the page still references a remote URL");
  assert.match(html, /fonts\/fonts\.css/, "it does not use the bundled fonts");
});

/* ── It actually draws ───────────────────────────────────────────────────── */

await check("the faces are painted once they are on screen", async () => {
  // Only visible cards animate — an intersection observer, and the right call
  // for twenty procedural canvases several of which integrate a physics step
  // per frame. So this scrolls the grid past every one of them and then asks
  // whether each drew, which also exercises the lazy path itself.
  //
  // It WAITS FOR the drawing, rather than sleeping a fixed time and hoping.
  // The first version scrolled every 450 ms and settled for 1.2 s; on a busy
  // machine the first frame of a card can take longer than that, and the
  // test failed on a page that was fine. Now each scroll step waits until
  // every card on screen has drawn (up to 10 s a step), and a card counts as
  // painted the first time any pixel of it is seen - so a card that stops
  // animating once it scrolls away still counts.
  // Every face the spec lists, read from the spec: this was a literal 20,
  // and the red panda made it 21.
  const faces = JSON.parse(read("src/jarvis-visual-spec.json")).faces.length;
  const page = await open();
  await page.waitForFunction((n) => document.querySelectorAll("#grid canvas").length >= n,
    faces, { timeout: 30000 });
  // The put-away faces (faces[].archived) wait behind "More faces": show them,
  // so every card is scrolled past and checked.
  await page.click("#more-faces");
  const got = await page.evaluate(async () => {
    const canvases = [...document.querySelectorAll("#grid canvas")];
    const seen = new Set();
    const drew = (c) => {
      const ctx = c.getContext("2d");
      if (!ctx || !c.width || !c.height) return false;
      const d = ctx.getImageData(0, 0, c.width, c.height).data;
      for (let i = 3; i < d.length; i += 4) if (d[i] !== 0) return true;
      return false;
    };
    const note = () => canvases.forEach((c, i) => { if (!seen.has(i) && drew(c)) seen.add(i); });
    const onScreen = () => canvases
      .map((c, i) => [c.getBoundingClientRect(), i])
      .filter(([r]) => r.bottom > 0 && r.top < window.innerHeight)
      .map(([, i]) => i);
    const wait = (ms) => new Promise((r) => setTimeout(r, ms));
    const step = window.innerHeight * 0.8;
    for (let y = 0; y < document.body.scrollHeight; y += step) {
      window.scrollTo(0, y);
      const until = performance.now() + 10000;
      for (;;) {
        note();
        if (onScreen().every((i) => seen.has(i)) || performance.now() > until) break;
        await wait(100);
      }
    }
    note();
    return {
      n: seen.size,
      total: canvases.length,
      missing: canvases.map((_, i) => i).filter((i) => !seen.has(i)),
    };
  });
  await page.close();
  assert.equal(got.n, faces,
    `${got.n} of ${got.total} canvases drew anything (never painted: #${got.missing.join(", #")})`);
});

await check("a card that is off screen is not being animated", async () => {
  // The other half of the same fact, and the one worth protecting: twenty
  // canvases animating unseen is a laptop fan.
  const page = await open();
  await page.waitForTimeout(2500);
  const live = await page.evaluate(() =>
    document.getElementById("perf").textContent.match(/(\d+) live/)?.[1]);
  await page.close();
  assert.ok(live, "the page no longer reports how many faces are live");
  assert.ok(Number(live) < 20, `all ${live} faces animate with most of them off screen`);
});

await check("CONTROL: the page threw nothing", async () => {
  const page = await open();
  await page.waitForTimeout(3000);
  const errs = page.__errors.filter((e) => !/favicon/i.test(e));
  await page.close();
  assert.deepEqual(errs, [], errs.join(" | "));
});

/* ── Reach ───────────────────────────────────────────────────────────────── */

await check("CONTROL: the window is reachable and narrowly permitted", async () => {
  const tray = read("src-tauri/src/tray.rs");
  assert.match(tray, /ID_SHOW_FACES/, "no tray row opens it");
  const cap = JSON.parse(read("src-tauri/capabilities/faces.json"));
  // It draws. It has no business holding the stream, the queue or the settings.
  for (const denied of ["jarvis-link", "approvals", "settings-surface", "brain-read"]) {
    assert.ok(!cap.permissions.includes(denied),
      `the faces window was granted ${denied}`);
  }
});

/* ── The bindings are a document, and it is shared ───────────────────────── */

await check("what the editor saves is what the spec can read back", async () => {
  const page = await open();
  await page.waitForTimeout(2500);
  // Bind `banked` to something deliberate, then save and inspect the document.
  await openFineTune(page);
  await page.locator('#states .chip[data-s="banked"]').click();
  await page.locator('#patterns .chip[data-p="solid"]').click();
  await page.locator("#save").click();
  await page.waitForTimeout(300);
  const saved = await page.evaluate(() =>
    (window.__calls.find((c) => c[0] === "__saved") || [])[1]);
  await page.close();
  assert.ok(saved, "save sent nothing");
  const spec = JSON.parse(read("src/jarvis-visual-spec.json"));
  const ids = new Set(spec.states.map((s) => s.id));
  const patterns = new Set(spec.patterns.map((p) => p.id));
  for (const [state, binding] of Object.entries(saved.bindings)) {
    assert.ok(ids.has(state), `saved a state the spec does not have: ${state}`);
    assert.ok(patterns.has(binding.pattern),
      `saved a pattern the spec does not have: ${binding.pattern}`);
  }
  assert.equal(saved.bindings.banked.pattern, "solid");
});

await check("a hue-generating pattern is saved without a colour", async () => {
  // `rainbow` ignores the colour. Writing one would tell the phone it matters.
  const page = await open();
  await page.waitForTimeout(2500);
  await openFineTune(page);
  await page.locator('#states .chip[data-s="idle"]').click();
  await page.locator('#patterns .chip[data-p="rainbow"]').click();
  await page.locator("#save").click();
  await page.waitForTimeout(300);
  const saved = await page.evaluate(() =>
    (window.__calls.find((c) => c[0] === "__saved") || [])[1]);
  await page.close();
  assert.equal(saved.bindings.idle.pattern, "rainbow");
  assert.ok(!("color" in saved.bindings.idle),
    `a colour was stored anyway: ${JSON.stringify(saved.bindings.idle)}`);
});

await check("it says whether the phone will see the change", async () => {
  // Saved and shared are different facts. Claiming the phone changed when it
  // did not is worse than admitting the route is missing.
  const page = await open();
  await page.waitForTimeout(2500);
  await openFineTune(page);
  await page.locator("#save").click();
  await page.waitForTimeout(300);
  const shared = await page.locator("#save-state").innerText();
  await page.close();
  assert.match(shared, /phone sees this too/i, `said "${shared}"`);
});

await check("with no backend route it says so instead of claiming success", async () => {
  const page = await openPage(base, "faces.html", { noRoute: true },
    { width: 1300, height: 950 });
  await page.waitForTimeout(2500);
  await openFineTune(page);
  await page.locator("#save").click();
  await page.waitForTimeout(300);
  const said = await page.locator("#save-state").innerText();
  await page.close();
  assert.match(said, /this machine/i, `said "${said}"`);
  assert.doesNotMatch(said, /phone sees this too/i,
    "it claimed the phone would see a change that went nowhere");
});

await check("a saved document is applied when the window reopens", async () => {
  const page = await openPage(base, "faces.html", {
    appearance: {
      face: "orbit", updated: 1, source: "server", shared: true,
      bindings: { idle: { pattern: "pulse", color: "violet-4" } },
    },
  }, { width: 1300, height: 950 });
  await page.waitForTimeout(2500);
  const bound = await page.evaluate(() => {
    document.querySelector('#states .chip[data-s="idle"]').click();
    const on = document.querySelector('#patterns .chip[aria-pressed="true"]');
    return on ? on.dataset.p : null;
  });
  await page.close();
  assert.equal(bound, "pulse", "the stored binding was not applied");
});

await check("CONTROL: a state the spec does not have is ignored, not thrown on", async () => {
  // The phone may be a version ahead. Refusing the whole document over one
  // unknown key would make the older client unusable.
  const page = await openPage(base, "faces.html", {
    appearance: {
      face: null, updated: 1, source: "server", shared: true,
      bindings: { idle: { pattern: "solid", color: "ice-3" }, daydreaming: { pattern: "solid" } },
    },
  }, { width: 1300, height: 950 });
  await page.waitForTimeout(2500);
  const errs = page.__errors.filter((e) => !/favicon/i.test(e));
  await page.close();
  assert.deepEqual(errs, [], errs.join(" | "));
});

const savedDocs = (page) => page.evaluate(() =>
  window.__calls.filter((c) => c[0] === "__saved").map((c) => c[1]));

await check("a face can be chosen, and \"Use this face\" saves it at once (no Save press)", async () => {
  // Play test F1 (2026-09-28): "Use this face" used to save nothing until a
  // small Save chip behind the overlay was found. The phone applies in one tap.
  const page = await open();
  await page.waitForTimeout(2500);
  await page.locator("#grid .card canvas").first().click();
  await page.waitForTimeout(400);
  await page.locator("#solo-use").click();
  await page.waitForTimeout(300);
  const saved = await savedDocs(page);
  const said = await page.locator("#solo-state").innerText();
  const undo = await page.locator("#solo-undo").isVisible();
  await page.close();
  const spec = JSON.parse(read("src/jarvis-visual-spec.json"));
  assert.equal(saved.length, 1, "one save, straight away");
  assert.ok(saved[0].face, "no face was saved");
  assert.ok(spec.faces.some((f) => f.id === saved[0].face),
    `saved a face the spec does not have: ${saved[0].face}`);
  assert.match(said, /is Atlas's face now/, `said "${said}"`);
  assert.match(said, /phone wears it too/);
  assert.equal(undo, true, "Undo is offered");
});

await check("\"Use this face\" saves the face only - colours still being tried are not published", async () => {
  const page = await openPage(base, "faces.html", {
    appearance: { face: "orbit", updated: 1, source: "server", shared: true,
      bindings: { idle: { pattern: "pulse", color: "violet-4" } } },
  }, { width: 1300, height: 950 });
  await page.waitForTimeout(2500);
  // An unsaved experiment in the editor.
  await openFineTune(page);
  await page.locator('#states .chip[data-s="idle"]').click();
  await page.locator('#patterns .chip[data-p="solid"]').click();
  await page.locator('#grid canvas[data-face="redpanda"]').click();
  await page.waitForTimeout(400);
  await page.locator("#solo-use").click();
  await page.waitForTimeout(300);
  const saved = await savedDocs(page);
  await page.close();
  assert.equal(saved.length, 1);
  assert.equal(saved[0].face, "redpanda");
  assert.deepEqual(saved[0].bindings, { idle: { pattern: "pulse", color: "violet-4" } },
    "the saved colours, not the experiment");
});

await check("Undo puts the face that was in use back, and saves that", async () => {
  const page = await openPage(base, "faces.html", {
    appearance: { face: "orbit", updated: 1, source: "server", shared: true, bindings: {} },
  }, { width: 1300, height: 950 });
  await page.waitForTimeout(2500);
  await page.locator('#grid canvas[data-face="redpanda"]').click();
  await page.waitForTimeout(400);
  await page.locator("#solo-use").click();
  await page.waitForTimeout(300);
  await page.locator("#solo-undo").click();
  await page.waitForTimeout(300);
  const saved = await savedDocs(page);
  const said = await page.locator("#solo-state").innerText();
  const undo = await page.locator("#solo-undo").isVisible();
  const use = await page.locator("#solo-use").innerText();
  await page.close();
  assert.deepEqual(saved.map((d) => d.face), ["redpanda", "orbit"]);
  assert.match(said, /^Undone\./);
  assert.equal(undo, false, "one Undo per choice");
  assert.equal(use, "Use this face");
});

await check("a save that fails leaves the face NOT marked in use", async () => {
  const page = await openPage(base, "faces.html", { appearanceFails: "Jarvis could not be asked." },
    { width: 1300, height: 950 });
  await page.waitForTimeout(2500);
  await page.locator('#grid canvas[data-face="redpanda"]').click();
  await page.waitForTimeout(400);
  await page.locator("#solo-use").click();
  await page.waitForTimeout(300);
  const saved = await savedDocs(page);
  const use = await page.locator("#solo-use").innerText();
  const said = await page.locator("#solo-state").innerText();
  await page.close();
  assert.equal(saved.length, 0, "never publish over a face that did not load");
  assert.equal(use, "Use this face");
  assert.match(said, /cannot save/);
});

await check("the faces come first: one closed \"Fine-tune\" line holds every other control", async () => {
  const page = await open();
  await page.waitForTimeout(2500);
  const closed = await page.evaluate(() => {
    const fine = document.getElementById("fine-tune");
    const ids = ["states", "patterns", "palette", "quality", "fps", "allspeed",
      "randomise", "reset", "save", "save-state"];
    const grid = document.getElementById("grid");
    return {
      open: fine.open,
      outside: ids.filter((id) => !fine.contains(document.getElementById(id))),
      above: Boolean(fine.compareDocumentPosition(grid) & Node.DOCUMENT_POSITION_FOLLOWING),
      lineHeight: fine.getBoundingClientRect().height,
      firstFaceTop: grid.querySelector(".card").getBoundingClientRect().top,
    };
  });
  const hidden = await Promise.all(["#states .chip", "#palette .sw-btn", "#quality .chip", "#save"]
    .map((sel) => page.locator(sel).first().isVisible()));
  await openFineTune(page);
  const shown = await Promise.all(["#states .chip", "#palette .sw-btn", "#quality .chip", "#save"]
    .map((sel) => page.locator(sel).first().isVisible()));
  await page.close();
  assert.equal(closed.open, false, "Fine-tune starts closed");
  assert.deepEqual(closed.outside, [], "controls left outside Fine-tune");
  assert.ok(closed.above, "the line sits above the faces, so a change shows on them");
  assert.ok(closed.lineHeight < 60, `closed, Fine-tune is one line (${closed.lineHeight}px)`);
  assert.ok(closed.firstFaceTop < 400, `the first face starts at ${closed.firstFaceTop}px`);
  assert.deepEqual(hidden, [false, false, false, false]);
  assert.deepEqual(shown, [true, true, true, true]);
});

await check("a saved face that cannot be loaded is not hidden: Fine-tune opens to say why", async () => {
  const page = await openPage(base, "faces.html", { appearanceFails: "Jarvis could not be asked." },
    { width: 1300, height: 950 });
  await page.waitForTimeout(2500);
  const open = await page.evaluate(() => document.getElementById("fine-tune").open);
  const said = await page.locator("#save-state").innerText();
  await page.close();
  assert.equal(open, true);
  assert.match(said, /showing defaults, not your saved face/);
});

await check("the keyboard reaches the faces in two presses: Tab, then Enter on \"Skip to the faces\"", async () => {
  const page = await open();
  await page.waitForTimeout(2500);
  await page.keyboard.press("Tab");
  const first = await page.evaluate(() => document.activeElement.id);
  await page.keyboard.press("Enter");
  await page.waitForTimeout(100);
  const at = await page.evaluate(() => document.activeElement.getAttribute("aria-label"));
  const count = await page.locator("#face-n").innerText();
  const cards = await page.locator("#grid .card canvas").count();
  await page.close();
  assert.equal(first, "skip-to-faces");
  assert.match(at || "", / face$/, `focus is on ${at}`);
  assert.equal(Number(count), cards, "the count on the page is the real one");
});

await check("the animal voice question: the PC's words after an animal is picked; the answer is sent", async () => {
  const OFFER = { face: "redpanda", question: "The Red Panda has its own voice. Use it?",
    use: "Use it", keep: "Keep my voice" };
  const page = await open();
  await page.waitForTimeout(2500);
  await page.evaluate((o) => { window.__faceOffer = { offer: o, stale: false };
    window.__vt.faceOfferAnswer = { ok: true, http: 200, message: "Jarvis's voice now follows the face" }; },
  OFFER);
  await page.locator('#grid canvas[data-face="redpanda"]').click();
  await page.waitForTimeout(400);
  await page.locator("#solo-use").click();
  await page.waitForTimeout(400);
  const shown = await page.evaluate(() => ({
    hidden: document.getElementById("solo-offer").hidden,
    question: document.getElementById("solo-offer-question").textContent,
    use: document.getElementById("solo-offer-use").textContent,
    keep: document.getElementById("solo-offer-keep").textContent,
  }));
  await page.locator("#solo-offer-use").click();
  await page.waitForTimeout(300);
  const sent = await page.evaluate(() => window.__vt.calls
    .filter((c) => c[0] === "answer_face_voice_offer").map((c) => c[1]));
  const gone = await page.evaluate(() => document.getElementById("solo-offer").hidden);
  const said = await page.locator("#solo-state").innerText();
  await page.close();
  assert.deepEqual(shown, { hidden: false, ...{ question: OFFER.question, use: OFFER.use, keep: OFFER.keep } });
  assert.deepEqual(sent, [{ face: "redpanda", answer: "use" }]);
  assert.equal(gone, true);
  assert.equal(said, "Jarvis's voice now follows the face.");
});

await check("the animal voice question: greyed on a stale link; none for a face that is not an animal", async () => {
  const OFFER = { face: "redpanda", question: "The Red Panda has its own voice. Use it?",
    use: "Use it", keep: "Keep my voice" };
  const page = await open();
  await page.waitForTimeout(2500);
  await page.evaluate((o) => { window.__faceOffer = { offer: o, stale: true }; }, OFFER);
  await page.locator('#grid canvas[data-face="redpanda"]').click();
  await page.waitForTimeout(400);
  await page.locator("#solo-use").click();
  await page.waitForTimeout(400);
  const greyed = await page.evaluate(() => [document.getElementById("solo-offer").hidden,
    document.getElementById("solo-offer-use").disabled, document.getElementById("solo-offer-keep").disabled]);
  await page.close();
  assert.deepEqual(greyed, [false, true, true], "shown, but greyed (rule 4)");

  const other = await open();
  await other.waitForTimeout(2500);
  await other.evaluate((o) => { window.__faceOffer = { offer: o, stale: false }; }, OFFER);
  await other.locator('#grid canvas[data-face="orbit"]').click();
  await other.waitForTimeout(400);
  await other.locator("#solo-use").click();
  await other.waitForTimeout(400);
  const reads = await other.evaluate(() => window.__calls.filter((c) => c[0] === "__offerRead").length);
  const hidden = await other.evaluate(() => document.getElementById("solo-offer").hidden);
  await other.close();
  assert.equal(reads, 0, "not even asked for a face without a voice of its own");
  assert.equal(hidden, true);
});

await check("the Faces window may read only the voice question, never the voices list", async () => {
  const cap = JSON.parse(read("src-tauri/capabilities/faces.json"));
  assert.ok(cap.permissions.includes("face-voice-offer"));
  const toml = read("src-tauri/permissions/surfaces.toml");
  const set = toml.slice(toml.indexOf('identifier = "face-voice-offer"'));
  const perms = set.slice(set.indexOf("permissions = ["), set.indexOf("]") + 1);
  assert.deepEqual(perms.match(/allow-[a-z-]+/g), ["allow-get-face-voice-offer", "allow-answer-face-voice-offer"]);
});

await check("choosing the same face again clears the choice", async () => {
  // No choice is not the same as choosing the default: an absent `face` leaves
  // each client on its own, and a phone whose default differs should keep it.
  const page = await open();
  await page.waitForTimeout(2500);
  await page.locator("#grid .card canvas").first().click();
  await page.waitForTimeout(400);
  await page.locator("#solo-use").click();
  await page.locator("#solo-use").click();
  await page.waitForTimeout(400);
  // Each press saves at once, in order: the last save is "no face".
  const saved = await savedDocs(page);
  // The solo view is a full overlay and Save is behind it.
  await page.locator("#solo-close").click();
  await page.waitForTimeout(200);
  await openFineTune(page);
  await page.locator("#save").click();
  await page.waitForTimeout(300);
  const all = await savedDocs(page);
  await page.close();
  assert.equal(saved.length, 2, "both presses were saved, none dropped");
  assert.equal(saved[1].face, null, `face was ${JSON.stringify(saved[1].face)}`);
  assert.equal(all[all.length - 1].face, null, "Save keeps it cleared");
});

await check("the window says where a face choice actually lands", async () => {
  // The widget's open panel and the HUD window wear the chosen face here
  // (widget.js postFace, feed=parent), and so does the phone. The page used
  // to say "nothing on this desktop draws one yet", which the widget made
  // untrue (ease-of-use audit 2026-09-27, #5).
  const page = await open();
  await page.waitForTimeout(1500);
  const text = await page.evaluate(() => document.body.innerText);
  await page.close();
  assert.match(text, /face is worn by the widget's open panel and the HUD window on this PC,\s*and by the phone/i,
    "the page does not say where a chosen face is worn");
  assert.doesNotMatch(text, /nothing on this desktop draws one/i);
});

await check("CONTROL: the tray reads the saved bindings, not just the spec", async () => {
  // The bug this pass found: the editor edited a document nothing else read.
  const tray = read("src-tauri/src/tray.rs");
  assert.match(tray, /AppearanceState>\(\)\s*\n?\s*\.binding\(id\)/,
    "binding_for still reads the spec alone");
  assert.match(tray, /pub fn on_appearance_changed/,
    "nothing repaints the tray when the document changes");
  const rust = read("src-tauri/src/appearance.rs");
  assert.match(rust, /fn adopt\(/, "no path puts a saved document into the cache");
  assert.match(rust, /pub fn adopt_at_startup/, "the stored document is not loaded at startup");
});

await check("the spec's own defaults survive a save unchanged", async () => {
  // The strongest statement of the round trip: open the window, change
  // nothing, save, and the document must be exactly what the spec says. Three
  // of the eight states live entirely in `params` — `thinking` is `sweep`
  // narrowed to a 58 degree cool band — and a params bug renders all three as
  // their pattern's generic default on every surface.
  const page = await open();
  await page.waitForTimeout(2500);
  await openFineTune(page);
  await page.locator("#save").click();
  await page.waitForTimeout(300);
  const saved = await page.evaluate(() =>
    (window.__calls.find((c) => c[0] === "__saved") || [])[1]);
  await page.close();

  const spec = JSON.parse(read("src/jarvis-visual-spec.json"));
  for (const st of spec.states) {
    const want = st.default || {};
    const got = saved.bindings[st.id];
    assert.ok(got, `${st.id} was not saved at all`);
    assert.equal(got.pattern, want.pattern, `${st.id}: pattern`);
    assert.deepEqual(got.params || {}, want.params || {},
      `${st.id}: params did not survive — got ${JSON.stringify(got.params)}`);
  }
});

await check("the kit's private bookkeeping is never sent", async () => {
  // The randomiser writes `_fam` onto a binding to remember which hue family
  // it drew from. It means nothing to the phone and must not travel.
  const page = await open();
  await page.waitForTimeout(2500);
  await openFineTune(page);
  await page.locator("#randomise").click();
  await page.waitForTimeout(300);
  await page.locator("#save").click();
  await page.waitForTimeout(300);
  const saved = await page.evaluate(() =>
    (window.__calls.find((c) => c[0] === "__saved") || [])[1]);
  await page.close();
  for (const [state, binding] of Object.entries(saved.bindings)) {
    for (const key of Object.keys(binding)) {
      assert.ok(["pattern", "color", "params"].includes(key),
        `${state} carried an unexpected key: ${key}`);
    }
    assert.ok(!("_fam" in (binding.params || {})), `${state}: _fam leaked into params`);
  }
});

await check("a loaded document renders, rather than falling back to defaults", async () => {
  // The mirror bug: spreading params to the top level left BIND with no
  // `params` key, so the editor itself drew the pattern's generic default
  // after loading a document that specified otherwise.
  const page = await openPage(base, "faces.html", {
    appearance: {
      face: null, updated: 1, source: "server", shared: true,
      bindings: { thinking: { pattern: "sweep", params: { offset_deg: 10, span_deg: 20 } } },
    },
  }, { width: 1300, height: 950 });
  await page.waitForTimeout(2500);
  const bind = await page.evaluate(() => {
    // Round-trip it back out: if the load flattened the params, the save
    // cannot put them back.
    document.getElementById("save").click();
    return null;
  });
  await page.waitForTimeout(300);
  const saved = await page.evaluate(() =>
    (window.__calls.find((c) => c[0] === "__saved") || [])[1]);
  await page.close();
  assert.deepEqual(saved.bindings.thinking.params, { offset_deg: 10, span_deg: 20 },
    `round-tripped to ${JSON.stringify(saved.bindings.thinking)}`);
});

await check("Iris no longer draws its two specular highlight blobs", async () => {
  // Iris drew a wet-eye catchlight as two opaque white shapes on top of
  // everything else - a big ellipse at roughly 10-11 o'clock and a small
  // dot at roughly 4-5 o'clock. Both were removed; check the pixels where
  // they used to sit rather than just the source, since a live render is
  // what actually proves nothing else still paints white there.
  const page = await open();
  await page.waitForTimeout(1500);
  await page.locator('.card:has(.nm:text-is("Iris")) canvas').click();
  await page.waitForTimeout(400);
  const px = await page.evaluate(() => {
    const cv = document.getElementById("solo-canvas");
    const ctx = cv.getContext("2d");
    const R = Math.min(cv.width, cv.height) * 0.44;
    const cx = cv.width / 2, cy = cv.height / 2;
    const at = (x, y) => Array.from(ctx.getImageData(Math.round(x), Math.round(y), 1, 1).data);
    return {
      bigHighlight: at(cx - R * 0.30, cy - R * 0.34),
      smallHighlight: at(cx + R * 0.26, cy + R * 0.30),
    };
  });
  await page.close();
  const nearWhite = ([r, g, b, a]) => r > 235 && g > 235 && b > 235 && a > 150;
  assert.ok(!nearWhite(px.bigHighlight), `big highlight still there: ${px.bigHighlight}`);
  assert.ok(!nearWhite(px.smallHighlight), `small highlight still there: ${px.smallHighlight}`);
});

await check("Membrane no longer draws the outer rim circle", async () => {
  // The rim was one stroked circle drawn identically after either render
  // path (GPU mesh or CPU quads) - a live pixel test would have to account
  // for perspective, rotation and which path this environment falls back
  // to, none of which the fix touches. What the fix actually changed is
  // that `rim()` and both of its call sites are gone; check that directly.
  for (const src of [read("src/faces.html"), read("../docs/reference/jarvis-reactor-kit.html")]) {
    assert.ok(!src.includes("this.rim("), "a call to the removed rim() method is still present");
    assert.ok(!/\brim\(g, w, h, mid,/.test(src), "the removed rim() method definition is still present");
  }
});

/* ── The red panda, the first animal face ────────────────────────────────── */

await check("the animals' generated shaders, phone copies and pose fixture are up to date", async () => {
  // One .sksl source feeds both apps, and the phone's pose maths is checked
  // against answers this page's critter-pose.js gave. If this fails, someone
  // edited a generated file, or changed the source without re-running it.
  if (!PY.have) return PY.skip("the animals' generated shaders, phone copies and pose fixture are up to date");
  try {
    execFileSync(PY.cmd, [join(ROOT, "..", "tools", "gen_critters.py"), "--check"],
      { cwd: join(ROOT, ".."), stdio: "pipe" });
  } catch (e) {
    assert.fail(String(e.stdout || e.message));
  }
});

await check("every animal's shader is within the size Android's compiler accepts", async () => {
  // Android refuses a shader whose flattened size is over 100,000 and the
  // phone app crashes when the face is drawn; this page's WebGL accepts it
  // regardless. tools/shader_size.py measures it the way Skia does.
  //
  // It needs glslangValidator. CI's backend job installs it and runs this
  // same check; the frontend job, which runs this file, does not have it -
  // so without it this says so and stops, rather than failing a job whose
  // real check lives elsewhere.
  if (!HAVE_GLSLANG || !PY.have) {
    return PY.skip("every animal's shader is within the size Android's compiler accepts",
      !HAVE_GLSLANG
        ? "no glslangValidator here - CI's backend job runs this check"
        : "no Python here - CI's backend job runs this check");
  }
  try {
    execFileSync(PY.cmd, [join(ROOT, "..", "tools", "shader_size.py"), "--check"],
      { cwd: join(ROOT, ".."), stdio: "pipe" });
  } catch (e) {
    assert.fail(String(e.stdout || "") + String(e.stderr || e.message));
  }
});

const ANIMALS = ["redpanda", "pygmyowl", "seaotter", "monkey", "robot"];

await check("every animal is handed every real state, not a borrowed movement", async () => {
  // Most faces have four motion tables and the shell borrows for the other
  // four states. A character cannot borrow: asleep has to look asleep, not
  // idle with a grey tint. drawSurface() passes the real state to any face
  // whose `st` declares it, so each animal must declare all eight - and its
  // pose must actually differ where it matters.
  const spec = JSON.parse(read("src/jarvis-visual-spec.json"));
  const page = await open();
  await page.waitForTimeout(1000);
  const got = await page.evaluate((ids) => ids.map((id) => {
    const th = THEME[id], api = CritterPose.species[id];
    const pose = (st, t = 3) => api.uniforms(api.pose(st, st, 9, t, 0, {}));
    // The animals' eyes are uFace's first two; the robot's (no fur, no
    // mouth) are uEyes' first two, in the same units.
    const eyes = (U) => (U.uFace || U.uEyes).slice(0, 2);
    // Waiting on you: attentive and STILL - eyes wide open on you, and
    // nothing moving but the breath. (It used to wave; the owner's call,
    // 2026-09-28: no wave at what may be a serious moment.)
    let moved = 0;
    const first = pose("approval", 3);
    for (let t = 3.1; t < 6; t += 0.1) {
      const now = pose("approval", t);
      for (const k of ["uPawL", "uPawR", "uWingL0", "uWingR0", "uHandL", "uHandR", "uHeadR0"]) {
        if (first[k]) first[k].forEach((v, i) => { moved = Math.max(moved, Math.abs(v - now[k][i])); });
      }
    }
    const waitEyes = Math.max(...[3, 3.5, 4, 4.5, 5].map((t) => eyes(pose("approval", t))[0]));
    return {
      id,
      states: th ? Object.keys(th.st) : null,
      standbyEyes: eyes(pose("standby")),
      idleEyes: eyes(pose("idle")),
      moved, waitEyes,
    };
  }), ANIMALS);
  await page.close();
  for (const a of got) {
    assert.deepEqual(a.states, spec.states.map((s) => s.id), `${a.id}: not all eight states`);
    assert.deepEqual(a.standbyEyes, [0, 0], `${a.id}: asleep, but its eyes are open`);
    assert.ok(a.idleEyes[0] > 0.5, `${a.id}: idle, but its eyes are shut`);
    assert.ok(a.moved < 0.05, `${a.id}: waiting on you, but moving (${a.moved})`);
    // A little wide, not staring: the owl's are 1.05 (its brows are level
    // now - wide eyes under its V-shaped brows read as a glare).
    assert.ok(a.waitEyes > 1.02, `${a.id}: waiting on you, but its eyes are not wide open (${a.waitEyes})`);
  }
});

await check("every animal's 3D shader builds in WebGL", async () => {
  // A shader that does not compile makes the face quietly fall back to its
  // flat drawing - easy to miss by eye. Asked directly: one small frame each,
  // through the GPU path.
  const page = await open();
  await page.waitForTimeout(1000);
  const got = await page.evaluate((ids) => {
    const out = {};
    const saveOk = GPUOK, savePx = GPUPX, saveView = VIEW;
    GPUOK = true; GPUPX = 64; VIEW = { yaw: 0, pitch: 0, zoom: 1 };
    try {
      for (const id of ids) {
        const th = THEME[id];
        const c = document.createElement("canvas"); c.width = c.height = 64;
        const P = th.pose(2, "idle", 0);
        out[id] = GPU.dead ? "no WebGL here" : th.gpu(c.getContext("2d"), 64, 64, 2, "idle", 0, P);
      }
    } finally { GPUOK = saveOk; GPUPX = savePx; VIEW = saveView; }
    return out;
  }, ANIMALS);
  await page.close();
  for (const id of ANIMALS) {
    if (got[id] === "no WebGL here") { console.log("      (skipped: this browser has no WebGL)"); return; }
    assert.equal(got[id], true, `${id}: its shader did not build or draw`);
  }
});

await check("without a GPU every animal is still drawn, in every state", async () => {
  // The flat fallback: what the owner sees on a PC whose WebGL is blocked or
  // slower than the canvas (the GPU watchdog hands it back). It must draw
  // something in each state and must not throw.
  const page = await open();
  await page.waitForTimeout(1000);
  const got = await page.evaluate((ids) => {
    const out = {};
    const saveOk = GPUOK, saveView = VIEW;
    GPUOK = false; VIEW = { yaw: 0, pitch: 0, zoom: 1 };
    try {
      for (const id of ids) {
        const th = THEME[id];
        for (const st of Object.keys(th.st)) {
          const c = document.createElement("canvas"); c.width = c.height = 160;
          const g = c.getContext("2d");
          g.fillStyle = "#000"; g.fillRect(0, 0, 160, 160);
          try { th.draw(g, 160, 160, 2, st, 0.3); } catch (e) { out[id + " " + st] = "threw: " + e.message; continue; }
          const d = g.getImageData(0, 0, 160, 160).data;
          let lit = 0;
          for (let i = 0; i < d.length; i += 4) if (d[i] + d[i + 1] + d[i + 2] > 60) lit++;
          out[id + " " + st] = lit;
        }
      }
    } finally { GPUOK = saveOk; VIEW = saveView; }
    return out;
  }, ANIMALS);
  await page.close();
  assert.equal(Object.keys(got).length, ANIMALS.length * 8);
  for (const [key, lit] of Object.entries(got)) {
    assert.ok(typeof lit === "number", `${key}: ${lit}`);
    assert.ok(lit > 160 * 160 * 0.15, `${key}: only ${lit} pixels drawn`);
  }
});

await check("solo view can cycle through every state slowly, and stop", async () => {
  const page = await open();
  await page.waitForTimeout(1500);
  await page.locator('.card:has(.nm:text-is("Iris")) canvas').click();
  await page.waitForTimeout(400);
  assert.equal(await page.locator("#solo-cycle").count(), 1, "no cycle-states control in the solo toolbar");
  const pressedState = () => page.evaluate(() =>
    [...document.querySelectorAll("#states .chip")]
      .find((b) => b.getAttribute("aria-pressed") === "true")?.dataset.s);
  const first = await pressedState();
  await page.locator("#solo-cycle").click();
  assert.equal(await page.locator("#solo-cycle").getAttribute("aria-pressed"), "true",
    "the button does not show itself as on");
  await page.waitForTimeout(4300);
  const second = await pressedState();
  assert.notEqual(second, first, "cycling did not move to a different state");
  await page.locator("#solo-cycle").click();
  assert.equal(await page.locator("#solo-cycle").getAttribute("aria-pressed"), "false",
    "the button does not show itself as off");
  const atOff = await pressedState();
  await page.waitForTimeout(4300);
  const afterOff = await pressedState();
  await page.close();
  assert.equal(afterOff, atOff, "the state kept advancing after cycling was turned off");
});

/**
 * The Widget's live face, read once it has DRAWN at the tier it is set to.
 *
 * Two things on a busy machine made the sharpness check below measure load
 * instead of sharpness. The tier: "Auto adjust" (on by default) steps down
 * when frames are slow, so it is pinned off here, which leaves the tier as
 * configured. And the first frame: the pixel size the shader draws at
 * (GPUPX) is only worked out when a frame is drawn, and the check used to
 * read it as soon as the tier was set - so when the machine was too busy to
 * paint yet, it read the starting value (512) and failed with
 * "512 !== 240". It now waits until three more frames have run after the
 * tier is High. `lateFramesMs` holds the page's frames back that long after
 * load, the way a loaded machine does, to prove the wait.
 */
async function widgetFace({ lateFramesMs = 0 } = {}) {
  const tuning = await import(new URL("../src/face-tuning.js", import.meta.url).href);
  assert.equal(tuning.FACE_TUNING_DEFAULT.quality, "high", "the face no longer defaults to High");
  const page = await openPage(base, "faces.html?mode=display&face=nucleus", {},
                            { width: 120, height: 120 });
  await page.evaluate(([key, value]) => localStorage.setItem(key, value),
    [tuning.FACE_TUNING_KEY, JSON.stringify({ ...tuning.FACE_TUNING_DEFAULT, autoAdjust: false })]);
  await page.addInitScript((late) => {
    const raf = window.requestAnimationFrame.bind(window);
    const t0 = performance.now();
    window.__frames = 0;
    window.requestAnimationFrame = (cb) => {
      const run = (t) => { window.__frames += 1; cb(t); };
      const wait = late - (performance.now() - t0);
      return wait > 0 ? setTimeout(() => raf(run), wait) : raf(run);
    };
  }, lateFramesMs);
  await page.reload();
  await page.waitForFunction(
    () => document.documentElement.getAttribute("data-face-quality") === "high"
          && document.getElementById("display-canvas"),
    null, { timeout: 30000 }).catch(() => { /* the asserts below say what is wrong */ });
  const settled = await page.evaluate(() => window.__frames);
  await page.waitForFunction((n) => window.__frames >= n + 3, settled, { timeout: 30000 })
    .catch(() => { /* the asserts below say what is wrong */ });
  const got = await page.evaluate(() => ({
    canvases: document.querySelectorAll("canvas").length,
    grid: Boolean(document.getElementById("grid")),
    css: Math.round(document.getElementById("display-canvas").getBoundingClientRect().width),
    dpr: window.devicePixelRatio, tier: QNAME, gpu: Q.gpu, gpupx: GPUPX, detail: QUALITY,
    frames: window.__frames,
  }));
  await page.close();
  return got;
}

await check("the Widget's face draws at full sharpness, like the kit's solo view", async () => {
  // Display mode (the Widget's live face) runs its own frame loop and never
  // calls budget(), so it used to stay on the "medium" tier the editor only
  // STARTS on: shader faces ray-marched 80% of the device pixels and were
  // stretched to fit, and every face drew with less geometry (detail 1.6)
  // than the same face in the solo view (1.9). Nucleus is a shader face, so
  // it is the one that shows the gap.
  //
  // What is checked is the tier the face is CONFIGURED to draw at, not
  // whatever the frame-time governor has picked since. "Face on this
  // computer" defaults to High with Auto adjust on (face-tuning.js), and
  // Auto adjust steps down to Medium when frames are slow - which on a busy
  // test machine they are, so this failed with 'medium' !== 'high' on a
  // page that was right. So: the default is asserted to be High, and the
  // page is then loaded with that same default except Auto adjust off,
  // which pins the governor and leaves the tier exactly as configured.
  // It is then read only after frames have run at that tier (widgetFace).
  const got = await widgetFace();
  assert.equal(got.canvases, 1, "display mode should draw exactly one face");
  assert.equal(got.grid, false, "display mode built the editor's grid");
  assert.equal(got.tier, "high");
  assert.equal(got.gpu, 1, `the shader is asked for ${got.gpu * 100}% of the device pixels`);
  assert.equal(got.gpupx, Math.round(got.css * Math.min(got.dpr, 3)),
    `shader renders ${got.gpupx}px into a ${got.css}px box at ${got.dpr}x`);
  assert.ok(got.detail >= 1.9, `geometry detail ${got.detail}, the solo view uses 1.9`);
});

await check("CONTROL: the sharpness check still holds when the first frames come late, as on a busy machine", async () => {
  // Frames held back 2 s after load: the old check read the starting pixel
  // size (512) here and failed with "512 !== 240".
  const got = await widgetFace({ lateFramesMs: 2000 });
  assert.equal(got.tier, "high");
  assert.ok(got.frames >= 3, `only ${got.frames} frames ran`);
  assert.equal(got.gpupx, Math.round(got.css * Math.min(got.dpr, 3)),
    `shader renders ${got.gpupx}px into a ${got.css}px box at ${got.dpr}x`);
});

await check("display mode marks the document, which is how the HUD knows the real face arrived", async () => {
  // 2026-10-25: a plain browser's HUD asks the web server for this page and
  // uses this class as its success test - the orb stays up for anything that
  // is not the real page (a 404 body, an error page, about:blank), and this
  // marker is what tells the two apart. `bootDisplay` adds it before the
  // frame's load event, which is exactly when the HUD looks.
  const page = await browser.newPage({ viewport: { width: 420, height: 420 } });
  await page.goto(`${base}/faces.html?mode=display&feed=parent`, { waitUntil: "commit" });
  await page.waitForFunction(
    () => document.documentElement.classList.contains("display-mode"),
    null, { timeout: 30000 });
  const state = await page.evaluate(() => ({
    marked: document.documentElement.classList.contains("display-mode"),
    face: document.documentElement.dataset.hudFace || "",
    canvas: Boolean(document.getElementById("display-canvas")),
  }));
  await page.close();
  assert.equal(state.marked, true, "display mode did not mark the document");
  assert.equal(state.face, "ready", "display mode did not finish booting");
  assert.equal(state.canvas, true, "display mode did not build the face canvas");
});

await check("the Widget's face slows to 10 redraws a second under reduced motion", async () => {
  // The editor paces itself to CALM_HZ when the OS asks for less motion;
  // display mode (the Widget's face, and the HUD's) used to run at the
  // panel's full rate regardless. Counted at drawSurface, so a frame that
  // happens to look like the last one still counts.
  const page = await openPage(base, "faces.html?mode=display&face=arc", {},
                            { width: 120, height: 120 });
  await page.waitForTimeout(500);
  const rate = () => page.evaluate(() => new Promise((done) => {
    let n = 0;
    const real = drawSurface;
    drawSurface = function (...a) { n++; return real.apply(this, a); };
    setTimeout(() => { drawSurface = real; done(n / 1.5); }, 1500);
  }));
  const normal = await rate();
  await page.emulateMedia({ reducedMotion: "reduce" });
  const calm = await rate();
  await page.close();
  assert.ok(normal > 20, `${normal} draws a second with no reduced-motion setting`);
  assert.ok(calm > 0, "the face stopped drawing altogether - reduce means reduce, not remove");
  assert.ok(calm <= 12, `${calm} draws a second under prefers-reduced-motion`);
});

await browser.close();
close();
console.log(PY.summary());
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nthe faces window holds");
process.exit(fails.length ? 1 : 0);
