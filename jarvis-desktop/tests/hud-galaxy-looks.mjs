/**
 * hud-galaxy-looks.mjs - the Galaxy's look switcher in the HUD, and the ONE
 * order the owner asked the dock's icons and the stage's words to share.
 *
 *     node tests/hud-galaxy-looks.mjs
 *
 * THE TWO THINGS THIS SUITE EXISTS FOR (the owner, 2026-10-27)
 *
 *   1. "id like an easy way to change the appearance of the jarvis galaxy to
 *      the other models" - and by galaxy they meant "the matrix of ideas and
 *      all sorts of things, not the jarvis face model". So the HUD's own Galaxy
 *      (the #brain view, the one with the Memory / Neural / Unified lenses) has
 *      a look switcher in its ONE Galaxy options panel, beside those lenses. It
 *      lists every look `galaxy-presets.js` builds - never a planned one, never
 *      one it does not build - and choosing one lays the SAME names out in that
 *      look, remembers the choice on this device under the module's own storage
 *      key, and brings it back on the next load. A stored value that is unknown,
 *      stale or nonsense is the constellation, not a broken picture.
 *   2. "the icons on the left column dontt match the order of teh horizontal
 *      words in the jarvis hud (reminder is out of place for example)" - the
 *      #studio-dock icons and the #stage-tabs words were two different orders.
 *      They are pinned to each other here, in both directions: reorder one and
 *      this fails until the other follows, and a dock icon whose own title no
 *      longer names the word above it fails too.
 *      WAVE 15 (2026-11-10): #stage-tabs was RETIRED (one authoritative
 *      navigation, spec section 2.1). The dock's order is now pinned to the
 *      page's own `var TABS`, its plain-words labels to the design's words, and
 *      the header to the five plain-word stage tabs (#hud-stage-nav) - the tests
 *      still fail if any of the three drifts alone.
 *   3. The owner's same-day Galaxy options work: "i would to simplify all the
 *      galaxy options ... to have it under Galaxy options", "have that as a new
 *      icon on the left column of the jarvis hud", "and an option next to the
 *      word telemetry", "also add presets as a word in the right order next to
 *      the galaxy, approvals, reminders and other menu options", and "also, add
 *      an option to hide the galaxy under the Galaxy Options menu". The one
 *      panel holds every galaxy-only control, the dock's new icon and the two
 *      words open it, "Presets" is the last word the row reads, and the hide
 *      toggle hides the picture, remembers it on this device and comes back.
 *
 * WHAT "APPLIED" MEANS, MEASURED RATHER THAN TRUSTED. For every look the suite
 * reads the page's own layout (`galaxy.lookInfo()`, the seam that exists for
 * this - the same spirit as `budgetInfo()`), the real positions of the dot
 * buttons, and then checks that the picture on screen IS that layout: a
 * least-squares similarity (scale + offset) between the layout's coordinates
 * and the dots' screen centres has to fit to a fraction of a pixel. A label
 * change would not survive that, and neither would a layout that was computed
 * and then not drawn.
 *
 * It also proves the picture is STATIONARY (a flat look must not run the
 * physics) and that the dots cannot overlap once drawn (the layout's own gap,
 * scaled by the camera, still exceeds the drawn dot).
 *
 * The three byte-identical copies of the page are checked here too: this file
 * must never pass against a HUD where only one copy has the switcher.
 */
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import * as K from "./uikit.mjs";
import {
  BUILT_PRESETS,
  DEFAULT_PRESET,
  PLANNED_PRESETS,
  PRESET_STORAGE_KEY,
  layoutIsUsable,
  lookGroups,
} from "../src/galaxy-presets.js";
import { COSMOS_DEFAULT_LOOK } from "../src/galaxy-cosmos.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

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

/* ── The page, and the two copies of it that must be identical ──────────── */

const HUD_COPIES = ["src/jarvis_hud.html", "../backend/jarvis_hud.html",
                    "../jarvis-backend/jarvis_hud.html"];
const HUD = read("src/jarvis_hud.html");
const sha = (text) => createHash("sha256").update(text, "utf8").digest("hex");

/** Every `data-hud-tab-choice` in a named element, in the order written. */
function choicesIn(html, id, closeTag) {
  const at = html.indexOf(`id="${id}"`);
  assert.ok(at > -1, `jarvis_hud.html has no #${id}`);
  const end = html.indexOf(closeTag, at);
  assert.ok(end > at, `#${id} has no ${closeTag}`);
  return [...html.slice(at, end).matchAll(/data-hud-tab-choice="([a-z]+)"/g)].map((m) => m[1]);
}

/** The ONE stage header's five plain-word tabs as `{ id, word }`, in order.
 *  Wave 15 (2026-11-10): the legacy `#stage-tabs` strip was RETIRED, so this
 *  reads the authoritative switcher (`#hud-stage-nav`, spec §2.1 Zone A). The
 *  words are the button's own text with the icon span and the count badge
 *  stripped out - the (N) badge is a number, not part of the tab's name. */
function navTabs(html) {
  const at = html.indexOf('id="hud-stage-nav"');
  assert.ok(at > -1, "jarvis_hud.html has no #hud-stage-nav");
  const end = html.indexOf("</nav>", at);
  assert.ok(end > at, "#hud-stage-nav has no closing </nav>");
  return [...html.slice(at, end).matchAll(
    /<button\b[^>]*?data-hud-nav="([a-z]+)"[^>]*>([\s\S]*?)<\/button>/g)]
    .map((m) => ({
      id: m[1],
      word: m[2]
        .replace(/<span class="hud-nav-count"[\s\S]*?<\/span>/g, "")
        .replace(/<[^>]+>/g, " ")
        .replace(/&amp;/g, "&")
        .replace(/\s+/g, " ").trim(),
    }));
}

/** The dock buttons as `{ id, title, label }`, in the order written. */
function dockIcons(html) {
  const at = html.indexOf('id="studio-dock"');
  assert.ok(at > -1, "jarvis_hud.html has no #studio-dock");
  const end = html.indexOf("</nav>", at);
  const block = html.slice(at, end);
  return [...block.matchAll(
    /<button\b[^>]*?data-hud-tab-choice="([a-z]+)"[^>]*?title="([^"]*)"([\s\S]*?)<\/button>/g)]
    .map((m) => ({
      id: m[1],
      title: m[2],
      label: ((m[3].match(/<span class="dock-label">([^<]+)<\/span>/) || [])[1] || "")
        .replace(/&amp;/g, "&"),
    }));
}

/** The stage words row as plain words, in the order written. These are the
 *  MENU words beside the five section tabs (2026-10-27), not tabs: they open
 *  the Galaxy options panel and the Presets menu. */
function stageWords(html) {
  const at = html.indexOf('id="stage-words"');
  assert.ok(at > -1, "jarvis_hud.html has no #stage-words");
  const end = html.indexOf("</div>", at);
  assert.ok(end > at, "#stage-words has no closing </div>");
  return [...html.slice(at, end).matchAll(/<button\b[^>]*>([^<]+)<\/button>/g)]
    .map((m) => m[1].trim());
}

/** The layout script's own tab order (`var TABS = [...]`). */
function scriptTabs(html) {
  const m = html.match(/var TABS = \[([^\]]*)\]/);
  assert.ok(m, "the HUD's layout script has no TABS list");
  return [...m[1].matchAll(/"([a-z]+)"/g)].map((x) => x[1]);
}

/* ── 1. the one stage header, and the dock's own order ───────────────────── */

const DOCK = dockIcons(HUD);
const NAV = navTabs(HUD);

/** The five plain-word tabs the stage header must read, in order (spec §2.1
 *  Zone A). These words are the design's, not the dock's: "Memory Map" is the
 *  Galaxy and "Waiting for You" is the approvals queue. */
const WANT_NAV = [
  ["talk", "Talk"],
  ["galaxy", "Memory Map"],
  ["today", "Waiting for You"],
  ["reminders", "Today & Reminders"],
  ["telemetry", "Speed"],
];

/** The dock's plain-words labels, by section id (spec §2.1: "if a rail is
 *  shown, every item must render [ Icon + Plain Label ]"). */
const WANT_DOCK_LABEL = {
  galaxy: "Memory Map",
  today: "Waiting for You",
  reminders: "Today & Reminders",
  memory: "Memory",
  telemetry: "Speed",
};

await check("the three copies of the HUD page are byte-identical", async () => {
  const first = sha(HUD);
  for (const path of HUD_COPIES.slice(1)) {
    assert.equal(sha(read(path)), first,
      `${path} is not byte-identical to src/jarvis_hud.html - the page is ` +
      "vendored from one file, and backend/test_base_matches_repo.py fails when they drift");
  }
});

await check("the dock's icons are in the layout script's own tab order", async () => {
  assert.ok(DOCK.length >= 5, `only ${DOCK.length} dock icons were read`);
  assert.deepEqual(DOCK.map((b) => b.id), scriptTabs(HUD),
    `the dock draws ${DOCK.map((b) => b.id).join(" > ")} but the layout script's TABS list ` +
    `reads ${scriptTabs(HUD).join(" > ")} - the dock and the shell would choose different panes`);
});

await check("the five plain-word stage tabs are the design's five, in order, each with an icon", async () => {
  assert.deepEqual(NAV, WANT_NAV.map(([id, word]) => ({ id, word })),
    "the stage header no longer reads Talk / Memory Map / Waiting for You / " +
    "Today & Reminders / Speed, in that order");
  const navAt = HUD.indexOf('id="hud-stage-nav"');
  const navBlock = HUD.slice(navAt, HUD.indexOf("</nav>", navAt));
  assert.equal((navBlock.match(/class="hud-nav-icon"/g) || []).length,
    WANT_NAV.length, "every plain-word tab must carry the page's own inline icon");
  assert.equal((navBlock.match(/data-hud-nav=/g) || []).length, WANT_NAV.length,
    "the header carries a sixth tab - the design's Zone A holds five");
  // The (N) badge is a real count and is not part of the tab's name.
  assert.match(navBlock, /id="hud-nav-waiting-count"/,
    "the Waiting for You tab lost its count badge");
});

await check("the retired #stage-tabs strip is gone: one navigation, not two", async () => {
  assert.equal(HUD.includes('id="stage-tabs"'), false,
    "#stage-tabs is back - the legacy Galaxy/Approvals/Reminders/Memory/Telemetry " +
    "strip is the second navigation spec section 2.1 retires");
  assert.equal(HUD.includes('aria-label="Inspector stage"'), false,
    "the old Inspector stage tablist is still declared somewhere");
  const ids = DOCK.map((b) => b.id);
  assert.equal(new Set(ids).size, ids.length, "a tab choice is named twice in the dock");
});

await check("every dock icon draws icon + plain words, and the Jarvis bar button is kept", async () => {
  for (const button of DOCK) {
    assert.equal(button.label, WANT_DOCK_LABEL[button.id] || button.label,
      `the ${button.id} dock icon reads "${button.label}" - the design's plain word is ` +
      `"${WANT_DOCK_LABEL[button.id]}"`);
    assert.ok(button.label, `the ${button.id} dock icon is a bare symbol with no plain words`);
    assert.ok(button.label.length > 3, `the ${button.id} dock icon's label is not a plain word`);
  }
  assert.match(HUD, /id="dock-quickbar"/, "the dock's Jarvis bar button was lost");
  // The icons themselves are the page's own glyphs, not new ones.
  for (const glyph of ["&#10022;", "&#10003;", "&#9200;&#xFE0E;", "&#9672;", "&#9637;"]) {
    assert.ok(HUD.includes(glyph), `the dock glyph ${glyph} is gone`);
  }
});

/* ── 1b. The owner's Galaxy options surface and the two new words ───────── */

await check("the stage words read Galaxy options, then Presets, after the five tabs", async () => {
  // "Brain" is the Wave-9 owner-asked menu word (2026-11-07, Q5: the Brain
// window reachable from BOTH the stage words and the left column); it is a
// window door, not a sixth stage tab, so it sits after the five tabs' words.
assert.deepEqual(stageWords(HUD), ["Galaxy options", "Presets", "Brain"],
    "the menu words are missing or out of order - the owner asked for Presets " +
    "\"in the right order next to the galaxy, approvals, reminders and other menu options\"");
  // The words come AFTER the stage header's telemetry tab in the source, which
  // is the owner's one placement rule: "an option next to the word telemetry".
  const tabsAt = HUD.indexOf('id="hud-stage-nav"');
  const wordsAt = HUD.indexOf('id="stage-words"');
  const telemetryAt = HUD.indexOf('data-hud-nav="telemetry"');
  assert.ok(tabsAt > -1 && wordsAt > tabsAt && telemetryAt > -1 && telemetryAt < wordsAt,
    "the menu words do not sit after the five tabs, beside Telemetry");
  // They are NOT tabs: a tablist holds only tabs, and clicking one opens a
  // menu instead of changing the stage.
  const wordsBlock = HUD.slice(wordsAt, HUD.indexOf("</div>", wordsAt));
  assert.doesNotMatch(wordsBlock, /data-hud-tab-choice/,
    "a menu word is wired as a stage tab - it must open its menu, not a panel");
  assert.doesNotMatch(wordsBlock, /role="tab"/,
    "a menu word claims to be a tab outside the tablist");
});

await check("the new left-column icon is in the Studio dock, after the five sections", async () => {
  const dockAt = HUD.indexOf('id="studio-dock"');
  const dockEnd = HUD.indexOf("</nav>", dockAt);
  const dock = HUD.slice(dockAt, dockEnd);
  assert.match(dock, /id="dock-galaxy-options"/,
    "the Studio dock has no Galaxy options icon");
  assert.ok(dock.indexOf('id="dock-galaxy-options"') > dock.indexOf('data-hud-tab-choice="telemetry"'),
    "the new icon is not in the left column's own order (it belongs after the five sections)");
  assert.doesNotMatch(dock.slice(dock.indexOf('id="dock-galaxy-options"') - 400,
    dock.indexOf('id="dock-galaxy-options"') + 500), /data-hud-tab-choice="galaxy-options"/,
    "the new icon must not become a sixth section tab");
  // The same word is its own door in the stage bar, beside Telemetry, in the
  // shells whose stage has no word row (the Studio shell hides that one).
  assert.match(HUD, /id="stage-bar-galaxy-options"[\s\S]{0,200}>Galaxy options</,
    "the stage bar has no Galaxy options word beside Telemetry");
  assert.match(HUD, /html\[data-hud-shell="split-stage"\] #stage-bar-galaxy-options\{display:none;\}/,
    "the Studio shell would show the Galaxy options word twice");
});

await check("the Galaxy options panel exists once, after the shell, and holds every galaxy control", async () => {
  assert.equal((HUD.match(/id="galaxy-options"/g) || []).length, 1,
    "the page declares more than one Galaxy options panel");
  const at = HUD.indexOf('id="galaxy-options"');
  const panel = HUD.slice(at, HUD.indexOf("</section>", at));
  for (const id of ["galaxy-options-title", "galaxy-options-close", "gsearch",
    "g-reset", "g-spin", "galaxy-look-pick", "galaxy-look", "galaxy-counts",
    "galaxy-hide", "galaxy-hide-note", "galaxy-show"]) {
    assert.ok(panel.includes(`id="${id}"`), `the panel does not hold #${id}`);
  }
  assert.match(panel, /<input type="checkbox" id="galaxy-hide">/,
    "the panel has no Hide the galaxy checkbox");
  assert.equal((panel.match(/data-galaxy-lens=/g) || []).length, 3,
    "the three lenses are not in the one panel");
  // Every one of them is GONE from the picture itself: the stage keeps the
  // canvas, the dot buttons and the hidden place holder, and no control bar.
  const brainAt = HUD.indexOf('id="brain"');
  const brain = HUD.slice(brainAt, HUD.indexOf("</section>", brainAt));
  for (const id of ["gsearch", "g-reset", "g-spin", "galaxy-look", "galaxy-counts"]) {
    assert.ok(!brain.includes(`id="${id}"`),
      `#${id} is still loose on the Galaxy stage as well as in the panel`);
  }
  assert.doesNotMatch(brain, /class="brain-search"/,
    "the old floating galaxy bar is still in the picture");
  assert.match(brain, /id="galaxy-hidden"/, "the hidden galaxy has no place holder");
  // The preference is a device-local view choice, not a route or a card.
  assert.match(HUD, /jarvis\.galaxy\.hidden/, "the hide choice has no storage key");
  assert.match(HUD, /data-galaxy-hidden/, "nothing marks the galaxy as hidden");
  assert.doesNotMatch(panel, /fetch\(/, "the panel reaches the network itself");
});

/* ── 2. the switcher, in the real HUD ───────────────────────────────────── */


const { base, close } = await K.serve();
const browser = await K.launch();

/** Everything the page logged that is NOT the harness's own 404 noise. The HUD
 *  asks its backend for a dozen routes and this harness has no backend, so
 *  404/REQFAIL lines are the harness, not the page. */
const realErrors = (page) => (page.__errors || [])
  .filter((line) => !/^(HTTP \d{3}|REQFAIL) /.test(line));

const LOOK_LABEL = new Map([[DEFAULT_PRESET, "Constellation"],
  ...BUILT_PRESETS.map((p) => [p.id, p.label])]);

/** Open the ONE Galaxy options panel through whichever door this shell shows:
 *  the Studio dock's icon (#dock-galaxy-options), the word in the stage's
 *  words row (#stage-galaxy-options), or - in every shell whose stage bar
 *  shows the Telemetry toggle - the word beside it
 *  (#stage-bar-galaxy-options). Returns the door's id so a caller can assert
 *  what focus came back to.
 */
async function openGalaxyOptions(page) {
  const opened = await page.evaluate(() => {
    const panel = document.getElementById("galaxy-options");
    if (panel && !panel.hidden) return { id: "already-open", shown: true };
    const ids = ["dock-galaxy-options", "stage-galaxy-options", "rail-galaxy-options", "stage-bar-galaxy-options"];
    const door = ids.map((id) => document.getElementById(id))
      .find((b) => b && b.getClientRects().length > 0);
    if (!door) return null;
    door.click();
    return { id: door.id, shown: Boolean(panel && !panel.hidden) };
  });
  assert.ok(opened, "no Galaxy options door is on screen in this shell");
  assert.equal(opened.shown, true, `${opened.id} did not open the Galaxy options panel`);
  await page.waitForTimeout(150);
  return opened.id;
}

/** Open the HUD, show the Brain view (the Galaxy), open its options panel and
 *  stop the spin so a flat look's picture is stationary and square-on before
 *  anything is measured.
 *
 *  `flat` (the default) asks for REDUCED MOTION, which is the page's own flat
 *  path: since 2026-10-27 the eight looks are drawn in 3D when the machine can
 *  draw them, and this suite's layout measurements are about the flat picture
 *  the page falls back to. Driving that path deliberately means these checks do
 *  not depend on whether three.js happens to sit beside the page - and the 3D
 *  path gets its own check at the end of this file. */
async function openGalaxy(pageOptions = {}, { flat = true } = {}) {
  const page = await K.open(browser, base, "jarvis_hud.html",
    { pending: [] }, { width: 1200, height: 900, ...pageOptions });
  if(flat){
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.reload();
  }
  await page.waitForFunction(() =>
    document.querySelectorAll(".galaxy-node-btn").length > 0, null, { timeout: 15000 });
  await page.locator('[data-view="brain"]').click();
  await page.waitForFunction(() =>
    document.getElementById("galaxy-look").options.length > 0, null, { timeout: 10000 });
  await openGalaxyOptions(page);
  await page.locator("#g-spin").click();          // Pause spin: a still picture
  await page.waitForTimeout(200);
  return page;
}

/** The picture as the page itself knows it: which look, the layout behind it,
 *  and where each dot button really is on screen. */
const picture = (page) => page.evaluate(() => {
  const info = galaxy.lookInfo();
  const dots = [...document.querySelectorAll(".galaxy-node-btn")]
    .filter((b) => !b.hidden)
    .map((b) => {
      const r = b.getBoundingClientRect();
      return {
        id: b.getAttribute("data-galaxy-node"),
        x: r.left + r.width / 2,
        y: r.top + r.height / 2,
      };
    });
  return {
    look: info.look,
    layout: info.layout,
    dots,
    data: document.getElementById("galaxy-counts").getAttribute("data-galaxy-look"),
    switcher: document.getElementById("galaxy-look").value,
    stored: localStorage.getItem("jarvis.galaxy.preset"),
  };
});

/** How well the layout's coordinates explain the dots' screen positions, as a
 *  similarity (screen = k * world + offset): the scale, the worst node's
 *  leftover error in pixels, and the closest two dots on screen. */
function fit(pic) {
  const byId = new Map(pic.dots.map((d) => [d.id, d]));
  const pairs = (pic.layout ? pic.layout.nodes : []).filter((p) => byId.has(p.id));
  let mwx = 0, mwy = 0, msx = 0, msy = 0;
  for (const p of pairs) {
    const d = byId.get(p.id);
    mwx += p.x; mwy += p.y; msx += d.x; msy += d.y;
  }
  mwx /= pairs.length; mwy /= pairs.length;
  msx /= pairs.length; msy /= pairs.length;
  let num = 0, den = 0;
  for (const p of pairs) {
    const d = byId.get(p.id);
    num += (p.x - mwx) * (d.x - msx) + (p.y - mwy) * (d.y - msy);
    den += (p.x - mwx) ** 2 + (p.y - mwy) ** 2;
  }
  const k = den ? num / den : 0;
  let worst = 0;
  for (const p of pairs) {
    const d = byId.get(p.id);
    worst = Math.max(worst, Math.hypot(
      d.x - (msx + k * (p.x - mwx)), d.y - (msy + k * (p.y - mwy))));
  }
  let closest = Infinity;
  for (let i = 0; i < pic.dots.length; i++) {
    for (let j = i + 1; j < pic.dots.length; j++) {
      closest = Math.min(closest, Math.hypot(
        pic.dots[i].x - pic.dots[j].x, pic.dots[i].y - pic.dots[j].y));
    }
  }
  return { pairs: pairs.length, k, worst, closest };
}

async function choose(page, id) {
  await page.selectOption("#galaxy-look", id);
  await page.waitForFunction((want) =>
    document.getElementById("galaxy-counts").getAttribute("data-galaxy-look") === want,
  id, { timeout: 5000 });
  await page.waitForTimeout(200);                 // the overlay follows the canvas
  return picture(page);
}

await check("the Galaxy view has ONE options panel, and every picker lives inside it", async () => {
  const page = await openGalaxy();
  const where = await page.evaluate(() => {
    const panel = document.getElementById("galaxy-options");
    const pick = document.getElementById("galaxy-look-pick");
    const select = document.getElementById("galaxy-look");
    const inPanel = (id) => Boolean(panel && panel.contains(document.getElementById(id)));
    return {
      exists: Boolean(panel),
      shown: Boolean(panel) && !panel.hidden,
      panels: document.querySelectorAll("#galaxy-options").length,
      role: panel ? panel.getAttribute("role") : null,
      title: panel && panel.querySelector("#galaxy-options-title")
        ? panel.querySelector("#galaxy-options-title").textContent.trim() : null,
      controls: ["gsearch", "g-reset", "g-spin", "galaxy-look", "galaxy-counts"].map(inPanel),
      lenses: panel ? panel.querySelectorAll("button[data-galaxy-lens]").length : 0,
      hide: Boolean(panel && panel.querySelector('#galaxy-hide[type="checkbox"]')),
      inBar: Boolean(document.querySelector(".brain-search")),
      shownPick: Boolean(pick) && !pick.hidden,
      label: select ? select.getAttribute("aria-label") : null,
      canvas: Boolean(document.getElementById("galaxy")),
      overlay: Boolean(document.getElementById("galaxy-overlay")),
    };
  });
  assert.equal(where.exists, true, "the page has no Galaxy options panel");
  assert.equal(where.panels, 1, "the page has more than one Galaxy options panel");
  assert.equal(where.shown, true, "the panel did not stay open");
  assert.equal(where.role, "dialog", "the panel is not a dialog for assistive technology");
  assert.equal(where.title, "Galaxy options", "the panel has no plain accessible name");
  assert.deepEqual(where.controls, [true, true, true, true, true],
    "a galaxy control is still loose outside the one panel");
  assert.equal(where.inBar, false, "the old floating galaxy bar is still on the stage");
  assert.equal(where.lenses, 3, "the Memory / Neural / Unified lenses are no longer three");
  assert.equal(where.hide, true, "the panel carries no Hide the galaxy checkbox");
  assert.equal(where.shownPick, true, "the switcher stayed hidden even though the module loaded");
  assert.equal(where.label, "Galaxy look", "the switcher has no accessible name");
  assert.equal(where.canvas, true, "the Galaxy canvas is gone");
  assert.equal(where.overlay, true, "the Galaxy's dot buttons are gone");
  assert.deepEqual(realErrors(page), [], `the page logged: ${realErrors(page).join("; ")}`);
  await page.close();
});

await check("Hide the galaxy hides the picture, remembers it, and comes back", async () => {
  const page = await openGalaxy();
  const before = await page.evaluate(() => ({
    attr: document.documentElement.hasAttribute("data-galaxy-hidden"),
    canvas: getComputedStyle(document.getElementById("galaxy")).display,
    placeholder: getComputedStyle(document.getElementById("galaxy-hidden")).display,
    checked: document.getElementById("galaxy-hide").checked,
    stored: localStorage.getItem("jarvis.galaxy.hidden"),
  }));
  assert.equal(before.attr, false, "the galaxy starts hidden");
  assert.notEqual(before.canvas, "none", "the galaxy canvas is not drawn at first");
  assert.equal(before.placeholder, "none", "the hidden place holder is on screen at first");
  assert.equal(before.checked, false, "the hide box starts ticked");

  await page.locator("#galaxy-hide").check();
  await page.waitForTimeout(200);
  const hidden = await page.evaluate(() => ({
    attr: document.documentElement.hasAttribute("data-galaxy-hidden"),
    canvas: getComputedStyle(document.getElementById("galaxy")).display,
    overlay: getComputedStyle(document.getElementById("galaxy-overlay")).display,
    placeholder: getComputedStyle(document.getElementById("galaxy-hidden")).display,
    checked: document.getElementById("galaxy-hide").checked,
    stored: localStorage.getItem("jarvis.galaxy.hidden"),
    showShown: !document.getElementById("galaxy-show").hidden,
    placeholderButton: Boolean(document.getElementById("galaxy-show-placeholder")),
  }));
  assert.equal(hidden.attr, true, "ticking Hide the galaxy did not mark the map hidden");
  assert.equal(hidden.canvas, "none", "the canvas is still drawn after Hide the galaxy");
  assert.equal(hidden.overlay, "none", "the dot buttons are still drawn after Hide the galaxy");
  assert.notEqual(hidden.placeholder, "none", "the hidden place holder did not appear");
  assert.equal(hidden.checked, true, "the box does not say the galaxy is hidden");
  assert.equal(hidden.stored, "1", "the hide choice was not remembered on this device");
  assert.equal(hidden.showShown, true, "the panel offers no way back");
  assert.equal(hidden.placeholderButton, true, "the picture's place holder offers no way back");

  // It survives a reload, and the place holder is the way back from there.
  await page.reload();
  await page.waitForTimeout(1500);
  await page.locator('[data-view="brain"]').click();
  await page.waitForTimeout(400);
  const afterReload = await page.evaluate(() => ({
    attr: document.documentElement.hasAttribute("data-galaxy-hidden"),
    canvas: getComputedStyle(document.getElementById("galaxy")).display,
    placeholder: getComputedStyle(document.getElementById("galaxy-hidden")).display,
    stored: localStorage.getItem("jarvis.galaxy.hidden"),
  }));
  assert.equal(afterReload.attr, true, "the hidden choice did not survive a reload");
  assert.equal(afterReload.canvas, "none", "the canvas came back after a reload anyway");
  assert.notEqual(afterReload.placeholder, "none", "the place holder is gone after a reload");
  assert.equal(afterReload.stored, "1", "the stored hide choice changed on reload");

  await page.locator("#galaxy-show-placeholder").click();
  await page.waitForTimeout(300);
  const shown = await page.evaluate(() => ({
    attr: document.documentElement.hasAttribute("data-galaxy-hidden"),
    canvas: getComputedStyle(document.getElementById("galaxy")).display,
    placeholder: getComputedStyle(document.getElementById("galaxy-hidden")).display,
    stored: localStorage.getItem("jarvis.galaxy.hidden"),
  }));
  assert.equal(shown.attr, false, "Show the galaxy did not mark the map shown");
  assert.notEqual(shown.canvas, "none", "Show the galaxy did not bring the canvas back");
  assert.equal(shown.placeholder, "none", "the place holder stayed after Show the galaxy");
  assert.equal(shown.stored, null, "the hide key was not cleared when the galaxy came back");
  assert.deepEqual(realErrors(page), [], `the page logged: ${realErrors(page).join("; ")}`);
  await page.close();
});

await check("it lists every built look and no planned one: three first, then More looks", async () => {
  const page = await openGalaxy();
  const options = await page.evaluate(() =>
    [...document.getElementById("galaxy-look").options]
      .map((o) => ({ value: o.value, label: o.textContent })));
  const { featured, more } = lookGroups();
  const want = [...featured, ...more].map((p) => p.id);
  assert.deepEqual(options.map((o) => o.value), want,
    "the switcher's list is not the module's own list of looks, featured first");
  assert.deepEqual([...want].sort(),
    [DEFAULT_PRESET, ...BUILT_PRESETS.map((p) => p.id)].sort(),
    "a look is missing from, or doubled in, the switcher");
  assert.deepEqual(options.map((o) => o.label), want.map((id) => LOOK_LABEL.get(id)),
    "the switcher's words are not the looks' plain names");
  // The three chosen looks stand on their own; the rest sit under one heading.
  const shape = await page.evaluate(() => {
    const select = document.getElementById("galaxy-look");
    return {
      top: [...select.children].filter((c) => c.tagName === "OPTION").map((c) => c.value),
      groups: [...select.querySelectorAll("optgroup")].map((g) => ({
        label: g.label, values: [...g.children].map((o) => o.value),
      })),
    };
  });
  assert.deepEqual(shape.top, featured.map((p) => p.id));
  assert.deepEqual(shape.groups,
    [{ label: "More looks", values: more.map((p) => p.id) }]);
  // Nothing may advertise a look that is not built - the five rich ones used to
  // read "not built yet" in the Brain window, and the HUD must not say it either.
  for (const planned of PLANNED_PRESETS) {
    assert.ok(!options.some((o) => o.value === planned.id),
      `the switcher offers "${planned.id}", which the module does not build`);
  }
  const text = await page.locator("#galaxy-look-pick").innerText();
  assert.doesNotMatch(text, /not built/i, `the switcher still says "${text}"`);
  assert.deepEqual(realErrors(page), [], `the page logged: ${realErrors(page).join("; ")}`);
  await page.close();
});

await check("choosing each look really applies that layout to the names on screen", async () => {
  const page = await openGalaxy();
  const before = await picture(page);
  // Since 2026-10-27 the window opens on the owner's default look, the
  // Planetary Orrery, and with reduced motion that is the flat layout of the
  // SAME id - which is exactly what this check then measures for all eight.
  assert.equal(before.look, COSMOS_DEFAULT_LOOK,
    "the window did not open on the owner's default look");
  assert.ok(before.layout && before.layout.id === COSMOS_DEFAULT_LOOK,
    "the default look came back without its flat layout");
  assert.equal(await page.evaluate(() =>
    document.getElementById("galaxy-counts").getAttribute("data-galaxy-engine")), "flat",
  "reduced motion must draw the flat picture, not a 3D scene");
  for (const meta of BUILT_PRESETS) {
    const pic = await choose(page, meta.id);
    assert.equal(pic.look, meta.id, `${meta.id}: the page does not think that look is on`);
    assert.equal(pic.data, meta.id, `${meta.id}: the counts line disagrees`);
    assert.equal(pic.switcher, meta.id, `${meta.id}: the switcher's own value disagrees`);
    assert.ok(pic.layout, `${meta.id}: no layout was placed`);
    assert.equal(pic.layout.id, meta.id, `${meta.id}: the layout says it is ${pic.layout.id}`);
    assert.equal(layoutIsUsable(pic.layout, pic.layout.nodes), true,
      `${meta.id}: the page drew a layout the module's own guard rejects`);
    const shape = fit(pic);
    assert.equal(shape.pairs, pic.layout.nodes.length, `${meta.id}: a name in the layout is not on screen`);
    assert.ok(shape.k > 0.2, `${meta.id}: the picture is not scaled sensibly (k=${shape.k})`);
    // THE POINT: the dots are exactly the layout, up to scale and offset.
    assert.ok(shape.worst < 1.5,
      `${meta.id}: the dots on screen are not the layout (worst node is ${shape.worst.toFixed(2)} px off)`);
    // The layout's own gap survives the camera: the drawn dot is 20 units
    // across, so the centres can never be closer than the gap once scaled.
    assert.ok(shape.closest >= pic.layout.minGap * shape.k * 0.98,
      `${meta.id}: two dots are ${shape.closest.toFixed(1)} px apart, closer than the ` +
      `layout's ${pic.layout.minGap}-unit gap (${(pic.layout.minGap * shape.k).toFixed(1)} px)`);
    // A flat look is a stationary diagram: the physics must not be running.
    const again = await picture(page);
    const moved = again.dots.filter((dot) => {
      const was = pic.dots.find((d) => d.id === dot.id);
      return !was || Math.hypot(dot.x - was.x, dot.y - was.y) > 0.5;
    });
    assert.deepEqual(moved.map((d) => d.id), [],
      `${meta.id}: the picture is still being simulated (${moved.length} of ${pic.dots.length} moved)`);
    console.log(`      ${meta.id}: ${pic.dots.length} names, closest ${shape.closest.toFixed(1)} px, `
      + `fit ${shape.worst.toFixed(2)} px`);
  }
  // Back to the constellation: the physics picture returns, and it moves again.
  const back = await choose(page, DEFAULT_PRESET);
  assert.equal(back.look, DEFAULT_PRESET, "choosing the constellation did not go back");
  assert.equal(back.layout, null, "the constellation kept a flat layout");
  const first = await picture(page);
  await page.waitForTimeout(400);
  const later = await picture(page);
  const still = first.dots.filter((dot) => {
    const was = later.dots.find((d) => d.id === dot.id);
    return was && Math.hypot(dot.x - was.x, dot.y - was.y) > 0.5;
  });
  assert.ok(still.length > 0, "the constellation is not moving again - the physics stayed stopped");
  assert.deepEqual(realErrors(page), [], `the page logged: ${realErrors(page).join("; ")}`);
  await page.close();
});

await check("the choice is remembered on this device and comes back on the next load", async () => {
  const page = await openGalaxy();
  const pic = await choose(page, "radar-dome");
  const stored = await page.evaluate((key) => localStorage.getItem(key), PRESET_STORAGE_KEY);
  assert.equal(stored, "radar-dome", "the choice was not remembered under the module's own key");
  const before = fit(pic);
  await page.reload();
  await page.waitForFunction(() =>
    document.querySelectorAll(".galaxy-node-btn").length > 0, null, { timeout: 15000 });
  await page.locator('[data-view="brain"]').click();
  await page.waitForFunction(() =>
    document.getElementById("galaxy-counts").getAttribute("data-galaxy-look") === "radar-dome",
  null, { timeout: 10000 });
  await openGalaxyOptions(page);
  await page.locator("#g-spin").click();
  await page.waitForTimeout(250);
  const after = await picture(page);
  assert.equal(after.look, "radar-dome", "the saved look did not come back after a reload");
  assert.equal(after.switcher, "radar-dome", "the switcher did not come back on the saved look");
  assert.equal(after.layout.id, "radar-dome", "the saved look came back without its layout");
  const shape = fit(after);
  assert.ok(shape.worst < 1.5, `the restored picture is not the layout (${shape.worst.toFixed(2)} px off)`);
  assert.ok(Math.abs(shape.k - before.k) < 0.2,
    `the restored picture is framed differently (${shape.k.toFixed(2)} vs ${before.k.toFixed(2)})`);
  // The constellation forgets the key, the way the Brain window's does.
  await choose(page, DEFAULT_PRESET);
  assert.equal(await page.evaluate((key) => localStorage.getItem(key), PRESET_STORAGE_KEY), null,
    "the constellation should clear the stored look");
  assert.deepEqual(realErrors(page), [], `the page logged: ${realErrors(page).join("; ")}`);
  await page.close();
});

await check("a stored value that is not a look is the constellation, not a broken page", async () => {
  const page = await openGalaxy();
  for (const junk of ["no-such-look-from-an-older-build", "", "{\"id\":\"nebula\"}"]) {
    await page.evaluate(([key, value]) => localStorage.setItem(key, value),
      [PRESET_STORAGE_KEY, junk]);
    await page.reload();
    await page.waitForFunction(() =>
      document.querySelectorAll(".galaxy-node-btn").length > 0, null, { timeout: 15000 });
    await page.locator('[data-view="brain"]').click();
    await page.waitForTimeout(400);
    const pic = await page.evaluate(() => ({
      look: galaxy.look(),
      data: document.getElementById("galaxy-counts").getAttribute("data-galaxy-look"),
      switcher: document.getElementById("galaxy-look").value,
      layout: galaxy.lookInfo().layout,
      dots: document.querySelectorAll(".galaxy-node-btn").length,
    }));
    assert.equal(pic.look, DEFAULT_PRESET, `stored ${JSON.stringify(junk)} did not fall back`);
    assert.equal(pic.data, DEFAULT_PRESET, `stored ${JSON.stringify(junk)}: the counts line disagrees`);
    assert.equal(pic.switcher, DEFAULT_PRESET, `stored ${JSON.stringify(junk)}: the switcher disagrees`);
    assert.equal(pic.layout, null, `stored ${JSON.stringify(junk)}: a layout was drawn anyway`);
    assert.ok(pic.dots > 0, `stored ${JSON.stringify(junk)}: the picture is empty`);
    const shape = await page.evaluate(() => document.getElementById("galaxy").width > 0);
    assert.equal(shape, true, `stored ${JSON.stringify(junk)}: the canvas has no size`);
    assert.deepEqual(realErrors(page), [], `stored ${JSON.stringify(junk)}: ${realErrors(page).join("; ")}`);
  }
  await page.close();
});

await check("the switcher is one keyboard stop and does not steal the page's keys", async () => {
  const page = await openGalaxy();
  const focused = await page.evaluate(() => {
    const select = document.getElementById("galaxy-look");
    select.focus();
    return {
      isIt: document.activeElement === select,
      tabIndex: select.tabIndex,
      // The page's own Space-to-talk rule must stay on the mic: the HUD has no
      // view-scoped key handler, so a digit hotkey here would fire while the
      // owner is typing in the chat box. The switcher is the keyboard path.
      space: document.getElementById("mic").getAttribute("aria-pressed"),
    };
  });
  assert.equal(focused.isIt, true, "the look switcher cannot take the focus");
  assert.ok(focused.tabIndex >= 0, "the look switcher is not in the tab order");
  assert.equal(focused.space, "false", "the microphone's own state changed");
  // One step down the list from whatever is showing. The list's own order is
  // the page's, so this cannot go stale when the default look changes.
  const was = await page.evaluate(() => document.getElementById("galaxy-look").value);
  await page.keyboard.press("ArrowDown");
  await page.waitForTimeout(150);
  const next = await page.evaluate((from) => {
    const values = [...document.getElementById("galaxy-look").options].map((o) => o.value);
    return values[values.indexOf(from) + 1];
  }, was);
  const look = await page.evaluate(() => galaxy.look());
  assert.equal(look, next,
    `the arrow keys on the switcher did not choose the next look (was ${was}, got ${look})`);
  assert.deepEqual(realErrors(page), [], `the page logged: ${realErrors(page).join("; ")}`);
  await page.close();
});

/* ── 3. the 3D engine, when the page can draw it ─────────────────────────── */

await check("the 3D engine draws the eight looks when the page can, and the buttons ride its camera",
  async () => {
    const page = await openGalaxy({}, { flat: false });
    const first = await page.evaluate(() => galaxy.engineInfo());
    assert.equal(first.module, true, "galaxy-cosmos.js did not load beside the page");
    assert.equal(first.look, COSMOS_DEFAULT_LOOK, "the 3D page did not open on the default look");

    if(first.failed || !first.ready){
      // /three.min.js is not in this tree yet - it is vendored by its own pull
      // request. The page must then be on the flat picture of the same look,
      // with no error, no empty canvas and no button that does nothing.
      assert.equal(first.engine, "flat", "no three.js, but the page claims a 3D engine");
      assert.deepEqual(first.actions, [], "controls appeared with no engine to drive them");
      assert.deepEqual(realErrors(page), [],
        `without three.js the page logged: ${realErrors(page).join("; ")}`);
      console.log("      /three.min.js is not beside the page yet (the vendoring PR owns it): "
        + "the flat picture drew, and the page said so");
      await page.close();
      return;
    }

    assert.equal(first.engine, "webgl", "the engine is ready but the page says it is not drawing");
    assert.equal(first.actions.length, 2, "the look's own two controls are missing");

    for(const meta of BUILT_PRESETS){
      await page.selectOption("#galaxy-look", meta.id);
      await page.waitForFunction((want) => {
        const at = document.getElementById("galaxy-counts");
        return at.getAttribute("data-galaxy-look") === want
          && at.getAttribute("data-galaxy-engine") === "webgl";
      }, meta.id, { timeout: 20000 });
      const now = await page.evaluate(() => ({
        info: galaxy.engineInfo(),
        controls: [...document.querySelectorAll("#galaxy-look-actions button")].map((b) => ({
          key: b.getAttribute("data-galaxy-action"), text: b.textContent,
        })),
      }));
      assert.equal(now.info.preset, meta.id, `${meta.id}: the engine is drawing ${now.info.preset}`);
      assert.ok(now.info.info && now.info.info.draws > 0, `${meta.id}: the engine never drew a frame`);
      assert.equal(now.controls.length, 2, `${meta.id}: the look lost its two controls`);
      for(const control of now.controls){
        assert.ok(control.key && control.text && control.text.length > 3,
          `${meta.id}: a control has no plain name (${JSON.stringify(control)})`);
      }
    }

    // THE CAMERA IS THE ENGINE'S. Dragging orbits the 3D camera, and every node
    // button is projected from it, so the buttons must move with the picture.
    await page.selectOption("#galaxy-look", "planetary-orbit");
    await page.waitForFunction(() =>
      document.getElementById("galaxy-counts").getAttribute("data-galaxy-engine") === "webgl",
    null, { timeout: 20000 });
    const before = await picture(page);
    const box = await page.locator("#galaxy").boundingBox();
    // A drag has to start on the CANVAS: the stage bar floats over it and every
    // node is a real button on top of it, so the test looks for a pixel where
    // the canvas itself is what the pointer would hit.
    const grab = await page.evaluate(() => {
      const canvas = document.getElementById("galaxy");
      const r = canvas.getBoundingClientRect();
      for (let fy = 0.32; fy <= 0.72; fy += 0.04) {
        for (let fx = 0.32; fx <= 0.72; fx += 0.04) {
          const x = r.left + r.width * fx;
          const y = r.top + r.height * fy;
          if (document.elementFromPoint(x, y) === canvas) return { x, y };
        }
      }
      return null;
    });
    assert.ok(grab, "the canvas has no free pixel to drag from");
    await page.mouse.move(grab.x, grab.y);
    await page.mouse.down();
    await page.mouse.move(grab.x + 170, grab.y + 50, { steps: 10 });
    await page.mouse.up();
    await page.waitForTimeout(500);
    const after = await picture(page);
    const moved = after.dots.filter((dot) => {
      const was = before.dots.find((d) => d.id === dot.id);
      return !was || Math.hypot(dot.x - was.x, dot.y - was.y) > 3;
    });
    assert.ok(moved.length > before.dots.length / 2,
      `dragging the 3D camera moved only ${moved.length} of ${before.dots.length} buttons - `
      + "the buttons are not riding the engine's projection");
    for(const dot of after.dots){
      assert.ok(dot.x > box.x - 40 && dot.x < box.x + box.width + 40
        && dot.y > box.y - 40 && dot.y < box.y + box.height + 40,
      `a node button landed outside the canvas (${Math.round(dot.x)}, ${Math.round(dot.y)})`);
    }

    // THE IDLE RULE. A Galaxy that is not on screen must not keep drawing.
    // The view switch itself takes a few frames, so the count is taken once it
    // has settled and then watched: a stopped loop cannot draw at all.
    await page.locator('[data-view="talk"]').click();
    await page.waitForTimeout(300);
    const settled = (await page.evaluate(() => galaxy.engineInfo())).info.draws;
    await page.waitForTimeout(600);
    const idle = (await page.evaluate(() => galaxy.engineInfo())).info.draws;
    assert.ok(idle - settled <= 1,
      `the engine drew ${idle - settled} frames with the Galaxy off screen`);
    await page.locator('[data-view="brain"]').click();
    await page.waitForTimeout(400);
    const awake = (await page.evaluate(() => galaxy.engineInfo())).info.draws;
    assert.ok(awake > idle, "the engine did not start again when the Galaxy came back");

    assert.deepEqual(realErrors(page), [], `the page logged: ${realErrors(page).join("; ")}`);
    await page.close();
  });

await browser.close();
await close();

console.log();
if (fails.length) {
  console.log(`${fails.length} FAILED:`);
  for (const name of fails) console.log(`  - ${name}`);
  process.exit(1);
}
console.log("Every HUD Galaxy look and dock-order check passed.");
