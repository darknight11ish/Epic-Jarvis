/**
 * One card on every screen: the same words, the same button order, the same
 * spoken lines - held to tests/fixtures/card-words-cases.json, which
 * tools/gen_card_words_cases.py makes from backend/jarvis_card_words.py and
 * the real notice_for. The phone's CardWordsContractTest reads the same file.
 *
 *     node tests/card-words.mjs
 *
 * No browser: the pages are read as text, and the HUD's own functions are
 * lifted out of jarvis_hud.html and run as they are.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import {
  CARD_BUTTONS,
  CARD_KICKER,
  CARD_NO_ACTION,
  CARD_NO_DETAIL,
  CARD_REFRESH,
  CARD_TIMED_OUT,
  CARD_TIMED_OUT_NEXT,
  CARD_VOICE,
  cardTitle,
  createCardVoice,
  fallbackTitle,
  isCardLine,
} from "../src/card-words.js";
import { normaliseApproval } from "../src/jarvis-link.js";
import { cardLinkView, OPEN_CARD } from "../src/card-link.js";
import * as BRIEF from "../src/briefing.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const SRC = join(HERE, "..", "src");
const CASES = JSON.parse(readFileSync(join(HERE, "fixtures", "card-words-cases.json"), "utf8"));
const page = (name) => readFileSync(join(SRC, name), "utf8");
const HUD = page("jarvis_hud.html");

const fails = [];
const check = (name, fn) => {
  try { fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const lift = (name) => {
  const m = HUD.match(new RegExp(`function ${name}\\([^)]*\\)\\{[\\s\\S]*?\\n\\}\\n`));
  assert.ok(m, `jarvis_hud.html has no function ${name}`);
  return m[0];
};
// apprCardHtml() (lifted below) now also builds the "REPLACES CURRENT DATA"
// heading for the state-replacing cards, so the guard block and its three
// constants are lifted with the functions. The block is marked in the page
// for exactly this (review ruling 8.2).
const replaceGuard = HUD.slice(
  HUD.indexOf("/* == replace-confirm guard begin =="),
  HUD.indexOf("/* == replace-confirm guard end =="));
assert.ok(replaceGuard.length > 100, "jarvis_hud.html lost its replace-confirm block markers");
// The page cannot import this module, so its blank-cheque sentences are its own
// copies; they are injected here from the module and the page's literals are
// checked below.
const hudConsts = `const APPR_NO_DETAIL = ${JSON.stringify(CARD_NO_DETAIL)};\n`
  + `const APPR_REFRESH = ${JSON.stringify(CARD_REFRESH)};`;
const hud = new Function(
  `${hudConsts}\n${replaceGuard}\n${["apprEscape", "apprDescribe", "apprDetailWords",
      "apprFieldWords", "apprLabel", "apprObjectWords", "apprListWords",
      "apprCardHtml", "apprRaised", "apprRiskLine", "apprCutOff",
      "apprTitle", "apprRatingHtml", "apprStaysOpen", "apprOption"].map(lift).join("\n")}; return { apprCardHtml, apprTitle };`)();

check("the label, the button order and the no-action title are the PC's", () => {
  assert.equal(CARD_KICKER, CASES.kicker);
  assert.deepEqual([...CARD_BUTTONS], CASES.buttons);
  assert.equal(CARD_NO_ACTION, CASES.no_action);
});

check("the spoken card lines are the PC's, word for word", () => {
  assert.deepEqual({ ...CARD_VOICE }, CASES.voice);
  for (const line of Object.values(CASES.voice)) assert.ok(isCardLine(line), line);
  assert.equal(isCardLine("It's on your screen."), false);
});

check("an expired card says the PC's words, and the phone's advice is the PC's too", () => {
  // 2026-10-28, the owner's ruling that the phone's cards must match the
  // desktop's. `timed_out` is the FACT both apps draw; `timed_out_next` is the
  // phone's own second sentence (the PC never shows it).
  assert.equal(CARD_TIMED_OUT, CASES.timed_out);
  assert.equal(CARD_TIMED_OUT_NEXT, CASES.timed_out_next);
  assert.match(CARD_TIMED_OUT, /^Timed out/);
  // The HUD page's own copy of the sentence is the same words - it cannot
  // import the module, so this is what holds the two together.
  const hudCopy = HUD.match(/const APPR_TIMED_OUT = "([^"]+)";/);
  assert.ok(hudCopy, "jarvis_hud.html no longer declares APPR_TIMED_OUT");
  assert.equal(hudCopy[1], CARD_TIMED_OUT);
  // And no desktop surface re-types the sentence somewhere else.
  for (const name of ["main.js", "widget.js", "jarvis-link.js"]) {
    assert.equal(page(name).split(CARD_TIMED_OUT).length - 1, 0,
      `${name} types the timed-out sentence out instead of importing it`);
  }
});

check("every action's title, as the PC serves it, is what every surface shows", () => {
  for (const { action, title } of CASES.titles) {
    const row = { id: "x", action, notice: { title, body: "", weight: "normal" } };
    assert.equal(normaliseApproval(row).title, title, action);
    assert.equal(cardTitle(normaliseApproval(row)), title, action);
    assert.equal(hud.apprTitle(row), title, `HUD: ${action}`);
    assert.doesNotMatch(title, /_/, `a code name in ${title}`);
  }
});

check("a row with no notice gets the PC's own fallback, on every surface", () => {
  for (const { action, title } of CASES.fallback) {
    assert.equal(fallbackTitle(action), title, JSON.stringify(action));
    assert.equal(normaliseApproval({ id: "x", action }).title, title, JSON.stringify(action));
    assert.equal(hud.apprTitle({ id: "x", action }), title, `HUD: ${JSON.stringify(action)}`);
  }
  assert.equal(normaliseApproval({ id: "x" }).title, CARD_NO_ACTION);
});

check("a spoken question hears the same card lines as on the phone", () => {
  for (const { words, says } of CASES.voice_script) {
    const v = createCardVoice();
    const got = words.map((w) => v.onStatus(w)).filter(Boolean);
    assert.deepEqual(got, says, JSON.stringify(words));
  }
  const v = createCardVoice();
  v.onStatus("approval");
  v.reset();
  assert.equal(v.onStatus("approved"), null, "a new question starts with nothing waiting");
});

check("a card with no readable detail says the PC's words and offers the PC's Refresh", () => {
  // 2026-11-18, the blank cheque measured on the owner's phone: a card that
  // cannot say what it would change draws this sentence and a Refresh where
  // Approve was, keeping Deny - and the phone draws the same two
  // (net/CardDetail.kt holds them against the same fixture).
  assert.equal(CARD_NO_DETAIL, CASES.no_detail);
  assert.equal(CARD_REFRESH, CASES.refresh);
  assert.match(CARD_NO_DETAIL, /^Atlas did not describe this change\./);
  // The HUD page's own copies are the same words - it cannot import the module.
  const detailCopy = HUD.match(/const APPR_NO_DETAIL = "([^"]+)";/);
  assert.ok(detailCopy, "jarvis_hud.html no longer declares APPR_NO_DETAIL");
  assert.equal(detailCopy[1], CARD_NO_DETAIL);
  const refreshCopy = HUD.match(/const APPR_REFRESH = "([^"]+)";/);
  assert.ok(refreshCopy, "jarvis_hud.html no longer declares APPR_REFRESH");
  assert.equal(refreshCopy[1], CARD_REFRESH);
  // And the card REALLY draws them: no Approve, a Refresh and a Deny.
  const blank = hud.apprCardHtml({ id: "n", action: "change_own_config", tier: "ask" }, 0);
  assert.ok(blank.includes(CARD_NO_DETAIL));
  assert.match(blank, /class="refresh"/);
  assert.match(blank, /class="no"/);
  assert.doesNotMatch(blank, /class="yes"/);
  // No other desktop surface re-types these sentences out.
  for (const name of ["main.js", "widget.js", "jarvis-link.js", "hud-safety.js"]) {
    assert.equal(page(name).split(CARD_NO_DETAIL).length - 1, 0,
      `${name} types the empty-detail sentence out instead of importing it`);
  }
});

check("Deny is left of Approve on every desktop surface", () => {
  const bar = page("index.html");
  assert.ok(bar.indexOf('id="approval-deny"') < bar.indexOf('id="approval-approve"'), "Atlas bar");
  const widget = page("widget.html");
  assert.ok(widget.indexOf('id="btn-appr-no"') < widget.indexOf('id="btn-appr-yes"'), "widget");
  const html = hud.apprCardHtml({ id: "h", action: "send_email", tier: "ask",
    detail: "To: doctor@clinic.example" }, 0);
  assert.ok(html.indexOf('class="no"') < html.indexOf('class="yes"'), "HUD");
  assert.deepEqual([...CARD_BUTTONS], ["Deny", "Approve"]);
});

check("the label is on every desktop surface, and the code name is not the heading", () => {
  assert.match(page("index.html"), />Needs your yes</);
  assert.match(page("widget.html"), />Needs your yes</);
  assert.doesNotMatch(page("widget.html"), /APPROVAL REQUIRED/);
  const html = hud.apprCardHtml({ id: "h", action: "switch_model", tier: "ask",
    notice: { title: "Jarvis wants to switch to a different AI model" } }, 0);
  assert.match(html, /Needs your yes/);
  assert.match(html, /Jarvis wants to switch to a different AI model/);
  assert.doesNotMatch(html, /switch_model|>ask</);
  assert.doesNotMatch(page("main.js"), /Approval required: \$\{approval\.action\}/);
  assert.doesNotMatch(page("widget.js"), /: approval\.action\}/);
});

check("\"Open the card\" names the newest card, says how many more, and opens by id", () => {
  assert.equal(cardLinkView([]), null);
  assert.equal(cardLinkView(null), null);
  const items = [normaliseApproval({ id: "old", action: "switch_model", created: 5,
    notice: { title: "Jarvis wants to switch to a different AI model" } }),
  normaliseApproval({ id: "new", action: "learning_auto_enable", created: 9,
    notice: { title: "Jarvis wants to turn on automatic learning" } })];
  const v = cardLinkView(items);
  assert.equal(v.id, "new");
  assert.equal(v.title, "Jarvis wants to turn on automatic learning");
  assert.equal(v.kicker, CARD_KICKER);
  assert.equal(v.more, "and 1 more waiting");
  assert.equal(v.button, OPEN_CARD);
  assert.equal(cardLinkView([items[0]]).more, "");
  for (const name of ["settings.html", "brain.html"]) {
    assert.match(page(name), /id="card-link"/, `${name} has the line`);
  }
});

check("no sentence invites a spoken \"yes\" for a card (the briefing's set-up words)", () => {
  assert.doesNotMatch(BRIEF.SETUP_DETAIL, /say yes/);
  assert.match(BRIEF.SETUP_DETAIL, /approve the card/);
  assert.doesNotMatch(page("settings.html"), /until you say yes/);
});

if (fails.length) {
  console.log(`\n${fails.length} failed: ${fails.join("; ")}`);
  process.exit(1);
}
console.log("\nall card-word checks passed");
