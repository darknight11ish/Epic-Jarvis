/**
 * Settings -> Devices (docs/PAIRING-DESIGN.md, phase 1, sections 7.1 and
 * 10): pairing a phone by QR code, with a key per device.
 *
 * What must hold:
 * - a PC whose backend has no pairing says so, and the old "Show the token
 *   for my phone" stays where it always was;
 * - the device list: This PC with no Remove, each phone with Name and
 *   Remove, Remove asking the design's "are you sure?" first and removing
 *   ONE device; naming a device (docs/MULTI-DEVICE-DESIGN.md, the first
 *   slice) asking with a box that starts at the name it has now, sending
 *   nothing on Cancel and nothing unchanged, and clearing it by leaving the
 *   box empty;
 * - the old shared key's row in its three states, the warning naming the
 *   address that still uses it, Retire at once, Bring it back as a card;
 *   the old reveal moves under that row, renamed, and hides once retired;
 * - the pairing panel: the QR picture exactly as Rust drew it, the typed
 *   code, the countdown, the PC's own sentence for each state, the four
 *   words as given; the code leaves the page when the session ends;
 *   Cancel; the address remembered or found - including a name proved on
 *   this PC's own mesh address, which is how a PC on NordVPN Meshnet fills
 *   it in without the owner typing;
 * - rule 4: Pair a phone and Bring it back wait for a live link; Remove,
 *   Retire and naming a device only take access away (or change nothing at
 *   all) and never wait;
 * - CONTROL (the Rust): settings window only; the window hidden from
 *   screen capture before the code is handed over; the QR text never
 *   handed over at all.
 *
 * The approval card itself is not tested here: it is an ordinary card,
 * answered in the Jarvis bar or the widget (decide.mjs, card-words.mjs).
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import {
  countdown,
  removeQuestion,
  sessionLine,
  SHARED_FIRST_PAIR_ROW,
  SHARED_PROMPT_RETIRE,
  sharedSignedLine,
  sharedView,
  signedLine,
  wordsLine,
} from "../src/devices-words.js";
import * as K from "./uikit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const NOW = Math.floor(Date.now() / 1000);

/** GET /api/devices as the design (6.4) gives it. */
function list({ shared = {}, pairing = {}, extra = [], mint } = {}) {
  return {
    ...(mint ? { mint } : {}),
    you: "pc",
    devices: [
      { id: "pc", name: "This PC", shown: "This PC", label: null, kind: "pc", removable: false },
      { id: "d3f9a1c2e", name: "Pixel 9", shown: "Pixel 9", label: null, kind: "phone",
        created: 1790000000, last_seen: NOW - 120, this_device: false, removable: true,
        approval_key: false },
      ...extra,
    ],
    shared: { retired: false, retired_at: null, last_other_seen: null,
              last_other_address: null, can_bring_back_here: true, ...shared },
    pairing: { available: true, why_not: null, ...pairing },
  };
}

// A tiny, real SVG picture standing in for the one Rust draws.
const SVG = "data:image/svg+xml;base64," + Buffer.from(
  '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="#ffffff"/></svg>',
).toString("base64");
const START = { ok: true, qr_svg: SVG, code: "K7QM-4TXD", expires_in: 600, tries_left: 3 };
const WORDS = ["tulip", "anchor", "mellow", "crane"];

/* ── The words, without a page ─────────────────────────────────────────── */

await check("the words: the PC's own sentence wins, the design's otherwise", async () => {
  assert.equal(sessionLine({ state: "burnt", message: "Three wrong tries - this code no longer works. Start again." }),
    "Three wrong tries - this code no longer works. Start again.");
  assert.equal(sessionLine({ state: "waiting_for_phone" }), "Waiting for your phone…");
  assert.equal(sessionLine({ state: "done", device_name: "Pixel 9" }), "Pixel 9 is connected.");
  assert.equal(sessionLine({ state: "something_new" }), "");
  assert.equal(countdown(581), "Works for 9:41 more");
  assert.equal(countdown(600), "Works for 10:00 more");
  assert.equal(countdown(0), "This code has run out of time.");
  assert.equal(wordsLine(WORDS), "tulip · anchor · mellow · crane");
  assert.equal(removeQuestion("Pixel 9"),
    "Remove Pixel 9? It stops reaching Jarvis at once. To use it again, pair it again with the QR code.");
  const recent = sharedView({ retired: false, last_other_seen: NOW - 7200, last_other_address: "100.101.2.3" });
  assert.match(recent.line, /^Last used from another device \(100\.101\.2\.3\) 2 hours ago\. Pair that device first\.$/);
  assert.match(recent.retireQuestion, /100\.101\.2\.3/);
  assert.equal(recent.retire, true);
  const unused = sharedView({ retired: false, last_other_seen: null });
  assert.equal(unused.line, "No other device has used it.");
  assert.equal(unused.retireQuestion, null);
  const old = sharedView({ retired: false, last_other_seen: NOW - 40 * 86400 });
  assert.match(old.line, /^No other device has used it since \d{1,2} \w{3}\.$/);
  const retired = sharedView({ retired: true, retired_at: 1790000000, can_bring_back_here: true });
  assert.match(retired.line, /^Retired on \d{1,2} \w{3} - it now works on this PC only\.$/);
  assert.equal(retired.retire, false);
  assert.equal(retired.bringBack, true);
  assert.equal(sharedView({ retired: true, can_bring_back_here: false }).bringBack, false);
  // The first pairing is done: a device holds a key of its own, so the shared
  // key now works from this PC only - even though nobody pressed Retire
  // (backend, 2026-10-05). Neither button is offered: Retire would change
  // nothing, and Bring it back could not work.
  const firstOnly = sharedView({ retired: false, first_pair_only: true, can_bring_back_here: true });
  assert.equal(firstOnly.line, SHARED_FIRST_PAIR_ROW);
  assert.equal(firstOnly.retire, false);
  assert.equal(firstOnly.retireQuestion, null);
  assert.equal(firstOnly.bringBack, false);
});

await check("a device key is taken out of an error's Details (design 8.6)", async () => {
  const { scrubDetails } = await import("../src/plain-errors.js");
  const key = `jdk1.d3f9a1c2e.${"Ab9_-".repeat(8)}xyz`;
  assert.equal(key.length, 58);
  const out = scrubDetails(`HTTP 401 for ${key} at 100.101.2.3`);
  assert.ok(!out.includes("Ab9_-"), out);
  assert.ok(out.includes("100.101.2.3"), "an address stays - a bug report needs it");
});

await check("signed approvals: the words for on, waiting, off and absent; nothing on the PC row or an older backend", async () => {
  assert.equal(signedLine({ kind: "phone", approval_key: true }, true), "Signed approvals: on");
  assert.equal(signedLine({ kind: "phone", approval_key: "waiting" }, true),
    "Signed approvals: waiting for your yes (approve the card)");
  const off = "Signed approvals: off - risky approvals from this phone are refused until it turns them on";
  assert.equal(signedLine({ kind: "phone", approval_key: false }, true), off);
  assert.equal(signedLine({ kind: "phone" }, true), off, "absent counts as off");
  assert.equal(signedLine({ kind: "pc" }, true), "");
  assert.equal(signedLine({ kind: "phone", approval_key: true }, false), "");
  const seen = { retired: false, last_other_seen: NOW - 60 };
  assert.equal(sharedSignedLine(seen, true),
    "Risky approvals from this device are not yet signed - pair it and turn on signed approvals.");
  assert.equal(sharedSignedLine(seen, true, true), SHARED_PROMPT_RETIRE);
  assert.equal(sharedSignedLine(seen, false), "");
  assert.equal(sharedSignedLine({ retired: true, last_other_seen: NOW }, true), "");
  assert.equal(sharedSignedLine({ retired: true, last_other_seen: NOW }, true, true), "");
  assert.equal(sharedSignedLine({ retired: false, last_other_seen: null }, true), "");
  // Nothing left to retire once the first device has its own key: the prompt
  // would ask the owner to press a button that changes nothing.
  assert.equal(sharedSignedLine({ retired: false, first_pair_only: true }, true, true), "");
});

/* ── The page ─────────────────────────────────────────────────────────── */

const { base, close } = await K.serve();
const browser = await K.launch();
const VIEW = { width: 760, height: 1600 };
const open = (data = {}) => K.open(browser, base, "settings.html", data, VIEW);
const calls = (page, name) =>
  page.evaluate((n) => window.__calls.filter((c) => c[0] === n).map((c) => c[1] || null), name);

await check("a PC without pairing says so, and the old token stays in Connection", async () => {
  const page = await open();
  await page.waitForTimeout(400);
  const state = await page.locator("#dv-state").innerText();
  const bodyHidden = await page.locator("#dv-body").isHidden();
  const home = await page.evaluate(() => document.getElementById("pairing").closest("section").id);
  const button = await page.locator("#reveal-token").innerText();
  const errors = page.__errors;
  await page.close();
  assert.match(state, /cannot pair phones by QR code yet/);
  assert.ok(bodyHidden);
  assert.equal(home, "connection");
  assert.equal(button, "Show the token for my phone");
  assert.deepEqual(errors || [], []);
});

await check("the list: This PC cannot be removed, a phone can, with its dates", async () => {
  const page = await open({ devices: { list: list() } });
  await page.waitForTimeout(400);
  const rows = await page.locator("#dv-list li").allInnerTexts();
  const removes = await page.locator("#dv-list li button.dv-remove").count();
  const html = await page.content();
  await page.close();
  assert.equal(rows.length, 2);
  assert.match(rows[0], /This PC/);
  assert.match(rows[0], /cannot be removed/);
  assert.match(rows[1], /Pixel 9/);
  assert.match(rows[1], /paired \d{1,2} \w{3}/);
  assert.match(rows[1], /last used 2 minutes ago/);
  assert.equal(removes, 1, "only the phone has Remove");
  assert.ok(!/jdk1\.|token_sha256/.test(html), "no key on the page");
});

await check("Devices page: each phone's signed-approvals state, the shared-key sentence, and nothing on an older backend", async () => {
  const extra = [
    { id: "aaa111111", name: "Tablet", kind: "phone", created: 1790000000, last_seen: NOW - 60,
      removable: true, approval_key: true },
    { id: "bbb222222", name: "Fold", kind: "phone", created: 1790000000, last_seen: NOW - 60,
      removable: true, approval_key: "waiting" },
  ];
  const seen = { last_other_seen: NOW - 7200, last_other_address: "100.101.2.3" };
  const page = await open({ devices: { list: { ...list({ extra, shared: seen }), signed_approvals: true } } });
  await page.waitForTimeout(400);
  const rows = await page.locator("#dv-list li").allInnerTexts();
  const shared = await page.locator("#dv-shared-signed").innerText();
  const sharedShown = await page.locator("#dv-shared-signed").isVisible();
  await page.close();
  assert.ok(!/Signed approvals/.test(rows[0]), "the PC's own row says nothing");
  assert.match(rows[1], /Signed approvals: off - risky approvals from this phone are refused until it turns them on/);
  assert.match(rows[2], /Signed approvals: on/);
  assert.match(rows[3], /Signed approvals: waiting for your yes \(approve the card\)/);
  assert.ok(sharedShown);
  assert.equal(shared, SHARED_PROMPT_RETIRE);

  const unsignedPage = await open({
    devices: {
      list: {
        ...list({
          extra: [
            { id: "bbb222222", name: "Fold", kind: "phone", created: 1790000000, last_seen: NOW - 60,
              removable: true, approval_key: false },
          ],
          shared: seen,
        }),
        signed_approvals: true,
      },
    },
  });
  await unsignedPage.waitForTimeout(400);
  const unsignedShared = await unsignedPage.locator("#dv-shared-signed").innerText();
  await unsignedPage.close();
  assert.equal(unsignedShared, "Risky approvals from this device are not yet signed - pair it and turn on signed approvals.");

  const older = await open({ devices: { list: list({ extra, shared: seen }) } });
  await older.waitForTimeout(400);
  const oldRows = await older.locator("#dv-list li").allInnerTexts();
  const oldShared = await older.locator("#dv-shared-signed").isVisible();
  await older.close();
  assert.ok(oldRows.every((r) => !/Signed approvals/.test(r)), "an older backend shows nothing extra");
  assert.equal(oldShared, false);
});

await check("Remove asks the design's question first; No changes nothing, Yes removes one", async () => {
  const page = await open({ devices: { list: list() } });
  await page.waitForTimeout(400);
  const asked = [];
  page.once("dialog", (d) => { asked.push(d.message()); d.dismiss(); });
  await page.locator("#dv-list li button.dv-remove").click();
  await page.waitForTimeout(250);
  const none = await calls(page, "devices_remove");
  page.once("dialog", (d) => { asked.push(d.message()); d.accept(); });
  await page.locator("#dv-list li button.dv-remove").click();
  await page.waitForTimeout(400);
  const sent = await calls(page, "devices_remove");
  const rows = await page.locator("#dv-list li").count();
  const said = await page.locator("#dv-status").innerText();
  await page.close();
  assert.equal(asked[0], removeQuestion("Pixel 9"));
  assert.equal(none.length, 0, "a No still removed it");
  assert.deepEqual(sent, [{ id: "d3f9a1c2e" }], "exactly one id, never a list");
  assert.equal(rows, 1);
  assert.equal(said, "Pixel 9 was removed.");
});

await check("naming a device: the box starts at what it is called now, and one label goes to the PC", async () => {
  const page = await open({ devices: { list: list() } });
  await page.waitForTimeout(400);
  // This page's call log is per-page in the stub, but the earlier Remove test
  // may have left entries behind; count only what THIS check does.
  await page.evaluate(() => { window.__calls.length = 0; });
  const button = await page.locator("#dv-list li button.dv-label").innerText();
  const words = await import("../src/devices-words.js");
  const prompts = [];
  // Cancel sends nothing at all.
  page.once("dialog", (d) => { prompts.push([d.type(), d.message(), d.defaultValue()]); d.dismiss(); });
  await page.locator("#dv-list li button.dv-label").click();
  await page.waitForTimeout(250);
  const cancelled = await calls(page, "devices_label");
  // A label the owner typed.
  page.once("dialog", (d) => { prompts.push([d.type(), d.message(), d.defaultValue()]); d.accept("Garden phone"); });
  await page.locator("#dv-list li button.dv-label").click();
  await page.waitForTimeout(400);
  const sent = await calls(page, "devices_label");
  const said = await page.locator("#dv-status").innerText();
  // Typing the same thing again sends nothing either.
  page.once("dialog", (d) => { d.accept("Garden phone"); });
  await page.locator("#dv-list li button.dv-label").click();
  await page.waitForTimeout(250);
  const again = await calls(page, "devices_label");
  const html = await page.content();
  await page.close();
  assert.equal(button, words.LABEL_BUTTON);
  assert.equal(prompts[0][0], "prompt", "naming must ask with a box, not a confirm");
  assert.equal(prompts[0][1], words.LABEL_PROMPT);
  assert.equal(prompts[0][2], "", "a device with no label starts empty");
  assert.deepEqual(cancelled, [], "Cancel still sent a label");
  assert.deepEqual(sent, [{ id: "d3f9a1c2e", label: "Garden phone" }],
    "one id and one label, never a whole list");
  assert.equal(said, words.labelDone("Garden phone"));
  assert.equal(again.length, 1, "an unchanged label was sent again");
  assert.ok(!/jdk1\.|token_sha256/.test(html), "no key on the page");
});

await check("naming a device: the box opens at the label it already has, and clearing it goes back", async () => {
  const extra = [{ id: "d3f9a1c2e", name: "Pixel 9", shown: "Garden phone", label: "Garden phone",
                   kind: "phone", created: 1790000000, last_seen: NOW - 120,
                   this_device: false, removable: true, approval_key: false }];
  const page = await open({ devices: { list: { ...list(), devices: [
    { id: "pc", name: "This PC", shown: "This PC", label: null, kind: "pc", removable: false },
    ...extra,
  ] } } });
  await page.waitForTimeout(400);
  const rows = await page.locator("#dv-list li").allInnerTexts();
  const title = await page.locator("#dv-list li button.dv-label").getAttribute("title");
  const source = await page.locator("#dv-list li").nth(1).getAttribute("data-dv-source");
  const starts = [];
  page.once("dialog", (d) => { starts.push(d.defaultValue()); d.accept(""); });
  await page.locator("#dv-list li button.dv-label").click();
  await page.waitForTimeout(400);
  const sent = await calls(page, "devices_label");
  await page.close();
  assert.match(rows[1], /Garden phone/, "the list shows the owner's own name");
  assert.match(rows[1], /Pixel 9/, "and the name the phone gave itself is still there to go back to");
  assert.equal(source, "Pixel 9");
  assert.equal(title, "Currently called Garden phone");
  assert.deepEqual(starts, ["Garden phone"], "the box must start at the name it has now");
  assert.deepEqual(sent, [{ id: "d3f9a1c2e", label: "" }],
    "clearing must send an empty label, which is how the PC goes back");
});

await check("abilities: each phone shows its switches, and one switch sends one id, one ability, one value", async () => {
  const abilities = [
    { id: "media", what: "Control the PC's music and video (play, pause, next)", on: true },
    { id: "upload", what: "Send files and photos to this PC", on: true },
  ];
  const extra = [{ id: "d3f9a1c2e", name: "Pixel 9", shown: "Pixel 9", label: null, kind: "phone",
                   created: 1790000000, last_seen: NOW - 120, this_device: false, removable: true,
                   approval_key: false, abilities }];
  const page = await open({ devices: { list: { ...list(), can_set_abilities: true, devices: [
    { id: "pc", name: "This PC", shown: "This PC", label: null, kind: "pc", removable: false },
    ...extra,
  ] } } });
  await page.waitForTimeout(400);
  const words = await import("../src/devices-words.js");
  const text = await page.locator("#dv-list li").nth(1).innerText();
  const boxes = await page.locator("#dv-list li input[data-ability]").count();
  const pcBoxes = await page.locator("#dv-list li").nth(0).locator("input").count();
  await page.evaluate(() => { window.__calls.length = 0; });
  await page.locator("#dv-list li input[data-ability=media]").uncheck();
  await page.waitForTimeout(400);
  const sent = await calls(page, "devices_abilities");
  const nowOn = await page.locator("#dv-list li input[data-ability=media]").isChecked();
  const otherOn = await page.locator("#dv-list li input[data-ability=upload]").isChecked();
  await page.close();
  assert.match(text, new RegExp(words.ABILITIES_TITLE));
  assert.equal(boxes, 2, "one switch per ability");
  assert.equal(pcBoxes, 0, "this PC has no switches");
  assert.deepEqual(sent, [{ id: "d3f9a1c2e", ability: "media", on: false }]);
  assert.equal(nowOn, false, "the list is re-read, so the switch shows what the PC holds");
  assert.equal(otherOn, true, "the other switch is untouched");
});

await check("battery: a phone's charge is on its row, and a phone that has not said shows nothing", async () => {
  const mk = (id, extra) => ({ id, name: id, shown: id, label: null, kind: "phone", created: 1790000000,
                               last_seen: NOW - 60, this_device: false, removable: true, approval_key: false, ...extra });
  const page = await open({ devices: { list: { ...list(), devices: [
    { id: "pc", name: "This PC", shown: "This PC", label: null, kind: "pc", removable: false },
    mk("d00000001", { battery: { percent: 83, charging: true, at: Math.floor(Date.now() / 1000) - 30 } }),
    mk("d00000002", {}),
  ] } } });
  await page.waitForTimeout(400);
  const shown = await page.locator("#dv-list li .dv-battery").allInnerTexts();
  const rows = await page.locator("#dv-list li").count();
  await page.close();
  const words = await import("../src/devices-words.js");
  assert.equal(rows, 3);
  assert.deepEqual(shown, ["Battery 83% and charging, just now"]);
  assert.equal(words.batteryLine(null, 0), "");
  assert.equal(words.batteryLine({ percent: "9" }, 0), "", "a non-number is never printed");
  assert.equal(words.batteryLine({ percent: 9, charging: false, at: 0 }, 600), "Battery 9%, 10 minutes ago");
});

await check("clipboard: nothing is sent or copied by itself, and each button does exactly one thing", async () => {
  const page = await open({ devices: { list: list(), clip: { held: { from: "Garden phone", text: "hello" }, sent: 0, copied: 0, cleared: 0 } } });
  await page.waitForTimeout(500);
  const words = await import("../src/devices-words.js");
  const quiet = await page.evaluate(() => ({ ...window.__devices.clip }));
  const line = await page.locator("#dv-clip-held-words").innerText();
  const textHiddenAtFirst = await page.locator("#dv-clip-text").isHidden();
  await page.locator("#dv-clip-show").click();
  await page.waitForTimeout(300);
  const shown = await page.locator("#dv-clip-text").innerText();
  await page.locator("#dv-clip-send").click();
  await page.waitForTimeout(300);
  const sentSaid = await page.locator("#dv-clip-status").innerText();
  await page.locator("#dv-clip-copy").click();
  await page.waitForTimeout(300);
  await page.locator("#dv-clip-clear").click();
  await page.waitForTimeout(400);
  const end = await page.evaluate(() => ({ ...window.__devices.clip, heldGone: window.__devices.clip.held === null }));
  const heldHidden = await page.locator("#dv-clip-held").isHidden();
  await page.close();
  assert.equal(quiet.sent + quiet.copied + quiet.cleared, 0, "opening the page must send, copy and clear nothing");
  assert.equal(line, words.clipHeldLine({ has: true, chars: 5, from: "Garden phone" }));
  assert.ok(textHiddenAtFirst, "the text is hidden until Show");
  assert.equal(shown, "hello");
  assert.equal(sentSaid, words.CLIP_SENT);
  assert.equal(end.sent, 1);
  assert.equal(end.copied, 1);
  assert.equal(end.cleared, 1);
  assert.ok(heldHidden && end.heldGone, "after Forget it nothing is shown");
  assert.equal(words.clipHeldLine({ has: false }), "");
});

await check("naming a device: a refusal is the PC's own sentence, and no page error", async () => {
  const page = await open({ devices: { list: list() } });
  await page.waitForTimeout(400);
  // The Rust command refuses this before it ever reaches the PC; the page only
  // ever shows what it is handed.
  await page.evaluate(() => {
    const real = window.__TAURI__.core.invoke;
    window.__TAURI__.core.invoke = (name, args) => (name === "devices_label"
      ? Promise.reject(new Error("Use a shorter label, with letters, numbers, spaces and - _ . ' ( ) only. Leave it empty to go back to the name the device gave itself."))
      : real(name, args));
  });
  page.once("dialog", (d) => d.accept("A".repeat(80)));
  await page.locator("#dv-list li button.dv-label").click();
  await page.waitForTimeout(400);
  const said = await page.locator("#dv-status").innerText();
  const errors = page.__errors;
  await page.close();
  assert.match(said, /Use a shorter label/);
  assert.deepEqual(errors || [], [], "a refusal is words, never a page error");
});

await check("a lost phone: asks first, and nothing is sent on No", async () => {
  const page = await open({ devices: { list: list() } });
  await page.waitForTimeout(400);
  const asked = [];
  page.once("dialog", (d) => { asked.push(d.message()); d.dismiss(); });
  await page.locator("#dv-cut-off").click();
  await page.waitForTimeout(300);
  const before = await calls(page, "devices_cut_off");
  page.once("dialog", (d) => d.accept());
  await page.locator("#dv-cut-off").click();
  await page.waitForTimeout(400);
  const after = await calls(page, "devices_cut_off");
  const said = await page.locator("#dv-status").innerText();
  await page.close();
  assert.match(asked[0] || "", /^Cut off .+\? It stops reaching Atlas at once/);
  assert.equal(before.length, 0);
  assert.equal(after.length, 1);
  assert.match(said, /can no longer reach Atlas/);
});

await check("the old key: used elsewhere lately - named, Retire asks, then it is retired", async () => {
  const page = await open({ devices: { list: list({ shared: {
    last_other_seen: NOW - 7200, last_other_address: "100.101.2.3" } }) } });
  await page.waitForTimeout(400);
  const line = await page.locator("#dv-shared-line").innerText();
  const slot = await page.evaluate(() => document.getElementById("pairing").parentElement.id);
  const button = await page.locator("#reveal-token").innerText();
  const asked = [];
  page.once("dialog", (d) => { asked.push(d.message()); d.accept(); });
  await page.locator("#dv-retire").click();
  await page.waitForTimeout(400);
  const sent = await calls(page, "devices_shared");
  const after = await page.locator("#dv-shared-line").innerText();
  const oldKeyHidden = await page.locator("#pairing").isHidden();
  const bringBack = await page.locator("#dv-bring-back").isVisible();
  await page.close();
  assert.match(line, /100\.101\.2\.3/);
  assert.match(line, /Pair that device first\./);
  assert.equal(slot, "dv-old-key-slot", "the old reveal moved under the shared key");
  assert.equal(button, "Show the old shared key (not needed with QR pairing)");
  assert.match(asked[0] || "", /100\.101\.2\.3/, "the confirm names the address");
  assert.deepEqual(sent, [{ retired: true }]);
  assert.match(after, /^Retired on .* - it now works on this PC only\.$/);
  assert.ok(oldKeyHidden, "the old reveal is hidden once retired");
  assert.ok(bringBack);
});

await check("the old key: unused elsewhere - Retire needs no second question", async () => {
  const page = await open({ devices: { list: list() } });
  await page.waitForTimeout(400);
  const line = await page.locator("#dv-shared-line").innerText();
  let dialogs = 0;
  page.on("dialog", (d) => { dialogs += 1; d.dismiss(); });
  await page.locator("#dv-retire").click();
  await page.waitForTimeout(400);
  const sent = await calls(page, "devices_shared");
  await page.close();
  assert.equal(line, "No other device has used it.");
  assert.equal(dialogs, 0);
  assert.deepEqual(sent, [{ retired: true }]);
});

await check("the old key: retired - Bring it back raises a card, and says so", async () => {
  const page = await open({ devices: { list: list({ shared: { retired: true, retired_at: 1790000000 } }) } });
  await page.waitForTimeout(400);
  const retireShown = await page.locator("#dv-retire").isVisible();
  await page.locator("#dv-bring-back").click();
  await page.waitForTimeout(400);
  const sent = await calls(page, "devices_shared");
  const said = await page.locator("#dv-shared-status").innerText();
  await page.close();
  assert.ok(!retireShown);
  assert.deepEqual(sent, [{ retired: false }]);
  assert.match(said, /Waiting for your approval on the card, with Windows Hello/);
});

await check("rule 4: on a stale link Pair and Bring it back wait; Remove and Retire do not", async () => {
  const page = await open({ link: { stale: true },
                            devices: { list: list({ shared: { retired: true, retired_at: 1790000000 } }) } });
  await page.waitForTimeout(400);
  const pair = await page.locator("#dv-pair").isEnabled();
  const why = await page.locator("#dv-pair-why").innerText();
  const back = await page.locator("#dv-bring-back").isEnabled();
  const remove = await page.locator("#dv-list li button.dv-remove").isEnabled();
  const label = await page.locator("#dv-list li button.dv-label").isEnabled();
  await page.close();
  assert.ok(!pair, "Pair a phone offered on a stale link");
  assert.match(why, /catching up/);
  assert.ok(!back, "Bring it back offered on a stale link");
  assert.ok(remove, "Remove held on a stale link - it only takes access away");
  assert.ok(label, "Naming a device held on a stale link - it grants and revokes nothing");
  const page2 = await open({ link: { stale: true }, devices: { list: list() } });
  await page2.waitForTimeout(400);
  const retire = await page2.locator("#dv-retire").isEnabled();
  await page2.close();
  assert.ok(retire, "Retire held on a stale link - it only takes access away");
});

await check("pairing not possible on this PC: Pair is off, with the PC's reason", async () => {
  const why = "Windows Hello is not set up on this PC, so a new device cannot be approved. Set it up in Windows Settings, Accounts, Sign-in options.";
  const page = await open({ devices: { list: list({ pairing: { available: false, why_not: why } }) } });
  await page.waitForTimeout(400);
  const pair = await page.locator("#dv-pair").isEnabled();
  const said = await page.locator("#dv-pair-why").innerText();
  await page.close();
  assert.ok(!pair);
  assert.equal(said, why);
});

await check("Pair a phone: the picture as drawn, the code, the countdown, then the words, then connected", async () => {
  const page = await open({ devices: {
    list: list(),
    address: { address: "jarvis-pc.tail1234.ts.net", source: "tailscale" },
    start: START,
    sessions: [
      { state: "waiting_for_phone", expires_in: 598, tries_left: 3, device_name: null, words: null,
        wrong_tries_from: [], message: "Waiting for your phone..." },
      { state: "waiting_for_card", expires_in: 590, tries_left: 3, device_name: "Pixel 9", words: WORDS,
        wrong_tries_from: [], message: "Your phone asked. Check the card - the words must match: tulip · anchor · mellow · crane" },
      { state: "done", expires_in: 0, tries_left: 3, device_name: "Pixel 9", words: WORDS,
        wrong_tries_from: [], message: "Pixel 9 is connected." },
    ],
  } });
  await page.waitForTimeout(500);
  const prefilled = await page.locator("#dv-address").inputValue();
  await page.locator("#dv-pair").click();
  await page.waitForTimeout(300);
  const sent = await calls(page, "pair_start");
  const src = await page.locator("#dv-qr").getAttribute("src");
  const code = await page.locator("#dv-code").innerText();
  const count = await page.locator("#dv-countdown").innerText();
  const first = await page.locator("#dv-session").innerText();
  const pairOff = await page.locator("#dv-pair").isDisabled();
  await page.waitForTimeout(4300); // two reads, 2 s apart
  const words = await page.locator("#dv-words").innerText();
  const second = await page.locator("#dv-session").innerText();
  await page.waitForTimeout(2200);
  const last = await page.locator("#dv-session").innerText();
  const srcAfter = await page.locator("#dv-qr").getAttribute("src");
  const codeAfter = await page.locator("#dv-code").textContent();
  const boxHidden = await page.locator("#dv-code-box").isHidden();
  const closeShown = await page.locator("#dv-close").isVisible();
  const reads = await calls(page, "devices_list");
  const html = await page.content();
  const errors = page.__errors;
  await page.close();
  assert.equal(prefilled, "jarvis-pc.tail1234.ts.net", "the Tailscale name is offered");
  assert.deepEqual(sent, [{ address: "jarvis-pc.tail1234.ts.net" }]);
  assert.equal(src, SVG, "the picture exactly as Rust drew it");
  assert.equal(code, "K7QM-4TXD");
  assert.match(count, /^Works for (10:00|9:5\d) more$/);
  assert.match(first, /^Waiting for your phone/);
  assert.ok(pairOff, "a second Pair while a code is on screen");
  assert.equal(words, "tulip · anchor · mellow · crane", "the words as given");
  assert.match(second, /the words must match/);
  assert.equal(last, "Pixel 9 is connected.");
  assert.equal(srcAfter, null, "the picture left the page");
  assert.equal(codeAfter, "", "the code left the page");
  assert.ok(boxHidden && closeShown);
  assert.ok(reads.length >= 2, "the list was read again after connecting");
  assert.ok(!html.includes("jarvis-pair:"), "the QR text is never on the page");
  assert.deepEqual(errors || [], []);
});

await check("Sign in a browser: asked for as a browser, the camera words and the address", async () => {
  const page = await open({ devices: {
    list: list({ mint: { button: true, terminal: true, scan: true } }),
    address: { address: "jarvis-pc.tail1234.ts.net", source: "remembered" },
    start: { ...START, page: "http://jarvis-pc.tail1234.ts.net:4719/sign-in" },
    sessions: [{ state: "waiting_for_phone", browser: true, expires_in: 598, tries_left: 3,
                 device_name: null, words: null, wrong_tries_from: [],
                 message: "Waiting for the browser to open the link..." }],
  } });
  await page.waitForTimeout(400);
  await page.locator("#dv-browser").click();
  await page.waitForTimeout(300);
  const sent = await calls(page, "pair_start");
  const say = await page.locator("#dv-code-say").innerText();
  const alt = await page.locator("#dv-qr").getAttribute("alt");
  await page.close();
  assert.deepEqual(sent, [{ address: "jarvis-pc.tail1234.ts.net", browser: true }]);
  assert.match(say, /Point the iPad's camera at it/);
  assert.match(say, /http:\/\/jarvis-pc\.tail1234\.ts\.net:4719\/sign-in/);
  assert.match(alt, /sign-in code/);
});

await check("Sign in a browser: off when switched off, and not shown by a PC without it", async () => {
  const off = await open({ devices: {
    list: list({ mint: { button: true, terminal: true, scan: false } }),
    address: { address: "jarvis-pc.tail1234.ts.net", source: "remembered" }, start: START } });
  await off.waitForTimeout(400);
  const disabled = await off.locator("#dv-browser").isDisabled();
  await off.close();
  const old = await open({ devices: {
    list: list(), address: { address: "jarvis-pc.tail1234.ts.net", source: "remembered" },
    start: START } });
  await old.waitForTimeout(400);
  const hidden = await old.locator("#dv-browser").isHidden();
  await old.close();
  assert.ok(disabled && hidden);
});

await check("a burnt code: the PC's sentence, and where the wrong tries came from", async () => {
  const page = await open({ devices: {
    list: list(), address: { address: "jarvis-pc.tail1234.ts.net", source: "remembered" }, start: START,
    sessions: [{ state: "burnt", expires_in: 0, tries_left: 0, device_name: null, words: null,
                 wrong_tries_from: ["100.88.1.2"],
                 message: "Three wrong tries - this code no longer works. Start again." }],
  } });
  await page.waitForTimeout(400);
  const known = await page.locator("#dv-address-known").innerText();
  await page.locator("#dv-pair").click();
  await page.waitForTimeout(2600);
  const said = await page.locator("#dv-session").innerText();
  const from = await page.locator("#dv-wrong-tries").innerText();
  const code = await page.locator("#dv-code").textContent();
  const sent = await calls(page, "pair_start");
  await page.close();
  assert.match(known, /jarvis-pc\.tail1234\.ts\.net/, "a remembered name is shown, not asked again");
  assert.deepEqual(sent, [{ address: "jarvis-pc.tail1234.ts.net" }]);
  assert.equal(said, "Three wrong tries - this code no longer works. Start again.");
  assert.match(from, /100\.88\.1\.2/);
  assert.equal(code, "");
});

await check("a name proved on this PC's own mesh address is offered, not asked for", async () => {
  // The owner's own PC: NordVPN Meshnet, Tailscale logged out. Rust proves
  // the name by this PC's own address (a reverse lookup, checked forwards
  // again - devices.rs) and answers with its own source. The page must treat
  // it exactly like the Tailscale name: shown, still editable, and the name
  // it sends is the one that was proved.
  const page = await open({ devices: {
    list: list(), address: { address: "example-pc.nord", source: "mesh" }, start: START,
  } });
  await page.waitForTimeout(400);
  const prefilled = await page.locator("#dv-address").inputValue();
  const asked = await page.locator("#dv-pair-status").innerText();
  await page.locator("#dv-pair").click();
  await page.waitForTimeout(300);
  const sent = await calls(page, "pair_start");
  await page.close();
  assert.equal(prefilled, "example-pc.nord", "the proved mesh name is offered");
  assert.equal(asked, "", "nothing is asked for when a name was proved");
  assert.deepEqual(sent, [{ address: "example-pc.nord" }]);
});

await check("Cancel ends it on the PC and takes the code away", async () => {
  const page = await open({ devices: {
    list: list(), address: { address: "jarvis-pc.tail1234.ts.net", source: "remembered" }, start: START,
  } });
  await page.waitForTimeout(400);
  await page.locator("#dv-pair").click();
  await page.waitForTimeout(300);
  await page.locator("#dv-cancel").click();
  await page.waitForTimeout(300);
  const cancelled = await page.evaluate(() => window.__devices.cancelled);
  const panelHidden = await page.locator("#dv-panel").isHidden();
  const code = await page.locator("#dv-code").textContent();
  const pairOn = await page.locator("#dv-pair").isEnabled();
  await page.close();
  assert.equal(cancelled, 1);
  assert.ok(panelHidden);
  assert.equal(code, "");
  assert.ok(pairOn);
});

await check("no name yet: it is asked for, and a refusal is shown in the PC's words", async () => {
  const refusal = "Pairing only works over Tailscale (a name ending in .ts.net) or NordVPN Meshnet (a name ending in .nord).";
  const page = await open({ devices: { list: list(), startFails: refusal } });
  await page.waitForTimeout(400);
  const fieldShown = await page.locator("#dv-address").isVisible();
  await page.locator("#dv-pair").click();
  await page.waitForTimeout(200);
  const first = await page.locator("#dv-pair-status").innerText();
  const none = await calls(page, "pair_start");
  await page.locator("#dv-address").fill("192.168.1.10");
  await page.locator("#dv-pair").click();
  await page.waitForTimeout(300);
  const second = await page.locator("#dv-pair-status").innerText();
  const panelHidden = await page.locator("#dv-panel").isHidden();
  await page.close();
  assert.ok(fieldShown);
  assert.match(first, /Type the name your phone reaches this PC at first/);
  assert.equal(none.length, 0);
  assert.equal(second, refusal);
  assert.ok(panelHidden);
});

await check("a devices event from the other app re-reads the list", async () => {
  const page = await open({ devices: { list: list() } });
  await page.waitForTimeout(400);
  const before = (await calls(page, "devices_list")).length;
  await page.evaluate(() => window.__emit("jarvis-event", { kind: "devices", id: 9, data: {} }));
  await page.waitForTimeout(300);
  const after = (await calls(page, "devices_list")).length;
  await page.close();
  assert.equal(after, before + 1);
});

await check("CONTROL: the 2-second pairing poll is gone - the event and an ageing wait carry the page", async () => {
  // The 2026-10-08 cohesion audit, finding 1: `POLL_MS = 2000` in a flat
  // `setInterval` for the whole life of a pairing, against the 15-20 s the
  // rest of the app polls at. The LIST is not polled either way - the check
  // above proves the event is what re-reads it - so what is pinned here is the
  // cadence decision itself, in `devices-pair-poll.js`.
  const { POLL_MS_COOL, POLL_MS_HOT, HOT_WINDOW_MS, pairWaitMs } =
    await import("../src/devices-pair-poll.js");
  assert.equal(POLL_MS_HOT, 2000, "the QR moment keeps the old fast read");
  assert.equal(POLL_MS_COOL, 15000, "after it, the cadence brain.js polls its own panels at");
  assert.equal(HOT_WINDOW_MS, 60000);
  const t0 = 1_700_000_000_000;
  assert.equal(pairWaitMs(t0, t0 + 1000), 2000, "the first minute stays fast");
  assert.equal(pairWaitMs(t0, t0 + 60000), 15000, "and then it backs off");
  assert.equal(pairWaitMs(t0, t0 + 600000), 15000, "for the rest of the code's life");
  assert.equal(pairWaitMs(0, t0), 2000, "a session we just learned about is not made to wait");

  const src = read("src/devices.js");
  assert.ok(!/setInterval\(poll, POLL_MS\)/.test(src), "the flat 2 s poll is back");
  assert.ok(!/\bPOLL_MS\b\s*=\s*2000/.test(src), "the old POLL_MS constant is back");
  assert.match(src, /pairWaitMs\(codeShownAt/, "the wait must come from the session's age");
  assert.match(src, /onEvent\(\(frame\) => \{[\s\S]{0,80}loadList\(\)/,
    "the devices event must still re-read the list");
});

await check("the pairing poll really does read 30 times in the first minute, then 4", async () => {
  // Measured, not assumed: two minutes of stepped time with a code on screen.
  // Before this change it was 30 and 30 (tests/timers.mjs reports the same
  // numbers for the two source sets).
  const page = await open({ devices: {
    list: list(), address: { address: "jarvis-pc.tail1234.ts.net", source: "tailscale" },
    start: START,
    sessions: [{ state: "waiting_for_phone", expires_in: 2900, tries_left: 3, device_name: null,
                 words: null, wrong_tries_from: [], message: "Waiting for your phone..." }],
  } });
  await page.clock.install();
  await page.waitForTimeout(400);
  await page.locator("#dv-pair").click();
  await page.waitForTimeout(300);
  const reads = () => calls(page, "pair_session").then((c) => c.length);
  await page.clock.pauseAt(new Date(await page.evaluate(() => Date.now() + 500)));
  const first0 = await reads();
  for (let i = 0; i < 60; i++) { await page.clock.runFor(1000); await page.waitForTimeout(1); }
  const first1 = await reads();
  for (let i = 0; i < 60; i++) { await page.clock.runFor(1000); await page.waitForTimeout(1); }
  const second1 = await reads();
  await page.close();
  const first = first1 - first0;
  const second = second1 - first1;
  assert.ok(first >= 25 && first <= 32, `the first minute read ${first} times`);
  assert.ok(second <= 6, `the second minute read ${second} times`);
  assert.ok(second < first / 3, `the cadence did not back off: ${first} then ${second}`);
});

await check("a reloaded window with a pairing open shows its state, never its code", async () => {
  const page = await open({ devices: {
    list: list(), openAtLoad: true,
    sessions: [{ state: "waiting_for_phone", expires_in: 400, tries_left: 3, words: null,
                 wrong_tries_from: [], message: "Waiting for your phone..." }],
  } });
  await page.waitForTimeout(600);
  const panel = await page.locator("#dv-panel").isVisible();
  const box = await page.locator("#dv-code-box").isHidden();
  const said = await page.locator("#dv-session").innerText();
  await page.close();
  assert.ok(panel && box);
  assert.match(said, /no longer shown here/);
});

/* ── "Clean up duplicate/inactive devices" (Gemini ruling 5.6, 2026-11-21) ──
 *
 * The owner's housekeeping ask, owner-first: press once to see WHAT WOULD be
 * removed (names and how long ago each was last seen), anything active within
 * 30 days preserved, nothing pruned on load or on a timer, and only the confirm
 * applies it - ending in the PC's own `devices_cleanup` approval card. The
 * contract is `POST /api/devices/cleanup` (dry run -> the would-remove list;
 * confirm -> 202 while the card waits, 200 {removed, kept} after approval).
 *
 * A card that was DENIED, a card nobody answered and a refusal all come back
 * 200 `{ok: false, removed: 0, kept: N, denied|timed_out|refused: true,
 * error: "<the PC's own sentence>"}`. None of them removed anything, so none
 * of them may be painted as a success.
 */

/** The PC's dry-run answer, exactly the contract's shape. */
function cleanupDry({ total = 4, keep = 2, rows = [
  { name: "Old phone", last_seen_days: 42 },
  { name: "Tablet", last_seen_days: 91 },
] } = {}) {
  return {
    ok: true, dry_run: true, total, keep_active_30d: keep,
    would_remove: rows, kept_last_active: true,
  };
}

/** Press the cleanup button, confirm it, and read what the page said back.
 *  `cleanupApply` is the PC's confirm answer, exactly as the route gives it. */
async function confirmCleanup(cleanupApply) {
  const page = await open({
    devices: { list: list(), cleanupDry: cleanupDry(), cleanupApply },
  });
  await page.waitForTimeout(400);
  await page.locator("#dv-clean").click();
  await page.waitForTimeout(350);
  await page.locator("#dv-clean-apply").click();
  await page.waitForTimeout(450);
  const seen = await page.evaluate(() => ({
    said: document.getElementById("dv-clean-status").textContent,
    tone: document.getElementById("dv-clean-status").dataset.tone || "",
  }));
  await page.close();
  return seen;
}

await check("clean up asks what WOULD be removed first, and removes nothing on its own", async () => {
  const commandNames = (p) => p.evaluate(() => window.__calls.map((c) => c[0]));
  const page = await open({
    devices: {
      list: list({ extra: [
        { id: "aaa111111", name: "Old phone", kind: "phone", created: 1700000000,
          last_seen: NOW - 42 * 86400, removable: true, approval_key: false },
        { id: "bbb222222", name: "Tablet", kind: "phone", created: 1700000000,
          last_seen: NOW - 91 * 86400, removable: true, approval_key: false },
      ] }),
      cleanupDry: cleanupDry(),
    },
  });
  await page.waitForTimeout(400);
  // Nothing happens by itself: no dry run, no apply, no per-device removal.
  const onLoad = await commandNames(page);
  await page.locator("#dv-clean").click();
  await page.waitForTimeout(400);
  const out = await page.evaluate(() => ({
    words: document.getElementById("dv-clean-words").textContent,
    rows: [...document.querySelectorAll("#dv-clean-list li")].map((li) => li.textContent),
    panelHidden: document.getElementById("dv-clean-panel").hidden,
    applyHidden: document.getElementById("dv-clean-apply").hidden,
    applyWords: document.getElementById("dv-clean-apply").textContent,
  }));
  const seen = await commandNames(page);
  await page.close();
  assert.deepEqual(
    onLoad.filter((c) => c === "__cleanupDry" || c === "__cleanupApply" || c === "devices_remove"),
    [], `something ran on load: ${onLoad.join(", ")}`);
  assert.deepEqual(
    seen.filter((c) => c === "__cleanupApply" || c === "devices_remove"), [],
    "the dry run removed a device");
  assert.equal(seen.filter((c) => c === "__cleanupDry").length, 1,
    "the press was not exactly one read of what would be removed");
  // The PC's own would-remove list, in the owner's words: names and ages.
  assert.equal(out.panelHidden, false, "the would-remove panel never appeared");
  assert.equal(out.rows.length, 2, `the page showed ${out.rows.length} row(s)`);
  assert.match(out.rows[0], /Old phone - last seen 42 days ago/, out.rows[0]);
  assert.match(out.rows[1], /Tablet - last seen 91 days ago/, out.rows[1]);
  // Kept devices are the PC's own 30-day decision, said as a reason - and the
  // count that the confirm would remove is named, not left to be counted.
  assert.match(out.words, /4 devices paired/, out.words);
  assert.match(out.words, /2 active in the last 30 days are kept/, out.words);
  assert.match(out.words, /2 would be removed after you confirm/, out.words);
  assert.match(out.words, /asks on a card first/, out.words);
  assert.equal(out.applyHidden, false, "no confirm button was offered");
  assert.equal(out.applyWords, "Remove 2 devices…");
});

await check("only the confirm applies it, and a card that is still waiting removes nothing", async () => {
  const page = await open({
    devices: {
      list: list(),
      cleanupDry: cleanupDry({ total: 3, keep: 1,
        rows: [{ name: "Old phone", last_seen_days: 45 }] }),
      // The PC raises its own `devices_cleanup` approval card; 202 means it is
      // waiting and NOTHING has been removed yet.
      cleanupApply: { ok: true, waiting: true, http: 202 },
    },
  });
  await page.waitForTimeout(400);
  await page.locator("#dv-clean").click();
  await page.waitForTimeout(350);
  // Cancel puts the plan away and applies nothing.
  await page.locator("#dv-clean-cancel").click();
  await page.waitForTimeout(150);
  const afterCancel = await page.evaluate(() => ({
    panelHidden: document.getElementById("dv-clean-panel").hidden,
    status: document.getElementById("dv-clean-status").textContent,
  }));
  assert.deepEqual(await calls(page, "__cleanupApply"), [],
    "Cancel still applied the cleanup");
  assert.equal(afterCancel.panelHidden, true, "Cancel left the plan on screen");
  assert.equal(afterCancel.status, "", "Cancel left the old words behind");
  // Ask again, then confirm: the only press that changes anything.
  await page.locator("#dv-clean").click();
  await page.waitForTimeout(350);
  await page.locator("#dv-clean-apply").click();
  await page.waitForTimeout(400);
  const said = await page.locator("#dv-clean-status").innerText();
  const applied = await calls(page, "__cleanupApply");
  const removedOneByOne = await calls(page, "devices_remove");
  await page.close();
  assert.equal(applied.length, 1, "the confirm did not ask the PC exactly once");
  assert.deepEqual(applied[0], { dryRun: false }, "the confirm sent a dry run");
  assert.deepEqual(removedOneByOne, [], "the page removed devices one by one");
  assert.match(said, /Waiting for your approval on the card/i, `said "${said}"`);
  assert.match(said, /Nothing has been removed yet/i, `said "${said}"`);
});

await check("the approved cleanup says how many went and keeps the rest", async () => {
  const page = await open({
    devices: {
      list: list(),
      cleanupDry: cleanupDry({ total: 4, keep: 2 }),
      cleanupApply: { ok: true, removed: 2, kept: 2, http: 200 },
    },
  });
  await page.waitForTimeout(400);
  await page.evaluate(() => { window.__calls.length = 0; });
  await page.locator("#dv-clean").click();
  await page.waitForTimeout(350);
  await page.locator("#dv-clean-apply").click();
  await page.waitForTimeout(450);
  const said = await page.locator("#dv-clean-status").innerText();
  const after = await page.evaluate(() => window.__calls.map((c) => c[0]));
  await page.close();
  assert.match(said, /Removed 2 devices; kept 2\./, `said "${said}"`);
  assert.ok(after.filter((c) => c === "devices_list").length >= 1,
    "the device list was not re-read after the removal");
});

await check("rule 4: the cleanup's dry run reads on a stale link; its confirm waits", async () => {
  const page = await open({
    link: { stale: true },
    devices: { list: list(), cleanupDry: cleanupDry() },
  });
  await page.waitForTimeout(400);
  const cleanEnabled = await page.locator("#dv-clean").isEnabled();
  await page.locator("#dv-clean").click();
  await page.waitForTimeout(350);
  const seen = await page.evaluate(() => ({
    panelHidden: document.getElementById("dv-clean-panel").hidden,
    applyDisabled: document.getElementById("dv-clean-apply").disabled,
  }));
  await page.close();
  assert.equal(cleanEnabled, true, "the dry run was held on a stale link - it only reads");
  assert.equal(seen.panelHidden, false, "a stale link hid the would-remove list");
  assert.equal(seen.applyDisabled, true,
    "the confirm was offered on a stale link - it ends in a card");
});

await check("a cleanup the PC refuses is said in the PC's own words", async () => {
  const page = await open({
    devices: { list: list(), cleanFails: "The device list is busy right now." },
  });
  await page.waitForTimeout(400);
  await page.locator("#dv-clean").click();
  await page.waitForTimeout(350);
  const seen = await page.evaluate(() => ({
    said: document.getElementById("dv-clean-status").textContent,
    tone: document.getElementById("dv-clean-status").dataset.tone,
    panelHidden: document.getElementById("dv-clean-panel").hidden,
  }));
  await page.close();
  assert.match(seen.said, /busy right now/, `said "${seen.said}"`);
  assert.equal(seen.tone, "bad", "a refused read was painted as fine");
  assert.equal(seen.panelHidden, true, "a refusal left an empty plan on screen");
});

await check("a cleanup the owner DENIED is the card's own words, never a success", async () => {
  const seen = await confirmCleanup({
    ok: false, removed: 0, kept: 3, denied: true, http: 200,
    error: "You said no on the card, so nothing was removed. The device list is unchanged.",
  });
  assert.match(seen.said, /You said no on the card/, `said "${seen.said}"`);
  assert.match(seen.said, /nothing was removed/, `said "${seen.said}"`);
  assert.doesNotMatch(seen.said, /Removed \d+ device/, `a denied cleanup was painted as a success: "${seen.said}"`);
  assert.equal(seen.tone, "bad", "a denied cleanup was painted as fine (green)");
});

await check("a cleanup nobody ANSWERED changes nothing and says so", async () => {
  const seen = await confirmCleanup({
    ok: false, removed: 0, kept: 3, timed_out: true, http: 200,
    error: "Nobody answered the card in time, so nothing was removed. The device list is unchanged.",
  });
  assert.match(seen.said, /Nobody answered the card in time/, `said "${seen.said}"`);
  assert.doesNotMatch(seen.said, /Removed \d+ device/, `a timed-out cleanup was painted as a success: "${seen.said}"`);
  assert.equal(seen.tone, "bad", "a timed-out cleanup was painted as fine (green)");
});

await check("a REFUSED cleanup says nothing was removed and names the reason", async () => {
  // A refusal's `error` is the gate's bare reason, which does not carry the
  // "nothing was removed" half - the page has to say it itself.
  const seen = await confirmCleanup({
    ok: false, removed: 0, kept: 3, refused: true, http: 200,
    error: "the approval gate failed (TimeoutError)",
  });
  assert.match(seen.said, /Nothing was removed\./, `said "${seen.said}"`);
  assert.match(seen.said, /approval gate failed/, `the PC's reason was dropped: "${seen.said}"`);
  assert.doesNotMatch(seen.said, /Removed \d+ device/, `a refused cleanup was painted as a success: "${seen.said}"`);
  assert.equal(seen.tone, "bad", "a refused cleanup was painted as fine (green)");
});

await check("a cleanup with no reported count never invents one", async () => {
  // The old fallback was `rows.length`: the dry run's plan reported as if it
  // had been removed. The PC's answer here carries no `removed` at all.
  const seen = await confirmCleanup({ ok: true, kept: 1, http: 200 });
  assert.match(seen.said, /did not say how many devices were removed/, `said "${seen.said}"`);
  assert.doesNotMatch(seen.said, /Removed \d+ device/, `a made-up count was reported: "${seen.said}"`);
  assert.notEqual(seen.tone, "ok", "an unreported count was painted as a clean success");
});

await check("a real approved cleanup still shows its counts", async () => {
  const seen = await confirmCleanup({ ok: true, removed: 2, kept: 3, http: 200 });
  assert.equal(seen.said, "Removed 2 devices; kept 3.", `said "${seen.said}"`);
  assert.equal(seen.tone, "ok", "an approved cleanup was not painted as done");
});

await browser.close();
close();

/* ── CONTROL: the Rust ────────────────────────────────────────────────── */

const RUST = read("src-tauri/src/devices.rs");
const SURFACES = read("src-tauri/permissions/surfaces.toml");

function fnBody(src, name) {
  const at = src.indexOf(`pub async fn ${name}(`);
  assert.ok(at >= 0, `${name} not found`);
  const end = src.indexOf("\n}\n", at);
  return src.slice(at, end);
}

await check("CONTROL: the Devices commands are in the settings window's set only", async () => {
  const sets = SURFACES.split("[[set]]");
  for (const cmd of ["pair-phone-address", "pair-start", "pair-session", "pair-cancel",
    "devices-list", "devices-remove", "devices-cut-off", "devices-label", "devices-shared",
    "devices-cleanup"]) {
    const holders = sets.filter((s) => s.includes(`"allow-${cmd}"`));
    assert.equal(holders.length, 1, `${cmd} is in ${holders.length} sets`);
    assert.match(holders[0], /identifier = "settings-surface"/, cmd);
  }
});

await check("CONTROL: the cleanup door is dry-run-first, and only its confirm is held on a stale link", () => {
  // Gemini ruling 5.6 (2026-11-21): the owner saw the list of what WOULD go
  // before anything goes. The Rust door must therefore send the contract's own
  // body, never a device list, and must refuse the CONFIRM - never the dry run -
  // on a stale link. 202 is the PC's own "the card is waiting" answer, not a
  // failure, and Rust must pass it through like 200.
  const door = fnBody(RUST, "devices_cleanup");
  assert.match(door, /CLEANUP_PATH/, "the command does not call the cleanup route");
  assert.match(door, /serde_json::json!\(\{\s*"dry_run": dry_run\s*\}\)/,
    "the command does not send the contract's dry_run body");
  assert.match(door, /if !dry_run && stale\(&app\)/,
    "the confirm is not held on a stale link (or the dry run wrongly is)");
  assert.match(fnBody(RUST, "devices_cleanup") + RUST, /fn cleanup_answer\(/,
    "there is no single reader for the cleanup answer");
  assert.match(
    RUST.slice(RUST.indexOf("fn cleanup_answer("),
      RUST.indexOf("fn cleanup_answer(") + 700),
    /\(200\.\.300\)\.contains\(&status\)/,
    "a 202 waiting card is not accepted as an answer");
  // The one settings window holds its permission, and the command is registered.
  assert.equal((SURFACES.match(/"allow-devices-cleanup"/g) || []).length, 1,
    "devices-cleanup is not in exactly one permission set");
  assert.match(read("src-tauri/src/lib.rs"), /devices::devices_cleanup/,
    "the cleanup command is not registered with the window handler");
  // No page may prune: the only command it can call for this is the cleanup
  // door, and the dry run is the default - the apply only after the confirm.
  const JS = read("src/devices.js");
  assert.doesNotMatch(JS, /call\("devices_remove"[\s\S]{0,200}cleanupDryRun/,
    "the cleanup path removes devices one by one");
});

await check("CONTROL: the window is hidden from capture BEFORE the code is handed over", async () => {
  // The guard is toggled - on as the code is handed over, off when the session
  // ends or Cancel is pressed (PAIRING-DESIGN 7.1, "put back when the panel
  // closes"). It must NOT go through Tauri's `set_content_protected`: on Windows
  // that reaches `SetWindowDisplayAffinity`, which tao applies by RECREATING the
  // window, and that is what closed Settings the moment pairing succeeded (the
  // owner's report, 2026-10-07). The Win32 call sets an attribute on the window
  // this app already owns and rebuilds nothing.
  //
  // Nor is it a second writer of that attribute any more. The same attribute
  // keeps every window out of a capture while App lock is on (2026-10-11), and
  // the unlock sweep cleared it for every window - so a pairing code that was
  // still live became capturable (BUG-AUDIT-2026-10-24 RUST-1). A pairing code
  // is a reason inside `lock::capture_blocked` now, and `lock::sweep` is the
  // only thing that touches the attribute.
  const start = fnBody(RUST, "pair_start");
  const flag = start.indexOf("set_pairing_code_shown(true)");
  const answer = start.indexOf('"code": started.code');
  assert.ok(flag > 0 && answer > flag,
    "the capture guard must be on before the code is handed over");
  assert.ok(start.indexOf("lock::sweep(&app)") > flag,
    "the flag is set but nothing applies it to the window");
  assert.match(fnBody(RUST, "pair_cancel"), /set_pairing_code_shown\(false\)/);
  assert.match(fnBody(RUST, "pair_session"), /set_pairing_code_shown\(false\)/);
  // The second writer must not come back. The brackets are the call's own, so
  // a comment that names it while explaining where it went cannot satisfy or
  // break these.
  assert.ok(!/set_affinity\s*\(/.test(RUST),
    "devices.rs writes the capture attribute itself again - the second writer is back");
  assert.ok(!/fn guard_capture\s*\(/.test(RUST), "the second writer's helper is back");
  assert.match(read("src-tauri/src/lock.rs"), /SetWindowDisplayAffinity/);
  assert.ok(!/SetWindowDisplayAffinity\s*\(/.test(RUST),
    "a second copy of the Win32 capture call came back to devices.rs");
  // ...and never the call that rebuilt - and so closed - the window. The
  // pattern needs the call's own bracket, so the comments above that explain
  // why this call is not used do not satisfy the check.
  assert.ok(!/set_content_protected\s*\(/.test(RUST), "the recreating call must not come back");
  // And the window is not built with a permanent guard either: the owner chose
  // the toggle, on condition it cannot close the window.
  const WINDOWS = read("src-tauri/src/windows.rs");
  assert.ok(!/\.content_protected\s*\(/.test(WINDOWS),
    "the settings window must not carry a permanent capture guard");
  assert.ok(!/"qr"\s*:/.test(start), "the QR text must never be in the answer");
  assert.match(start, /if stale\(&app\)/, "starting a pairing is held on a stale link");
  // Still true, and now the only mechanism: the answer carries the drawn
  // picture, never the text the QR was drawn from.
  assert.match(start, /"qr_svg": picture/);
  // The lock's half, here as one shape: the pairing code's answer comes BEFORE
  // "the owner is here", or a code would be capturable while the owner sits at
  // the PC. `tests/lock-capture.mjs` checks the rule's own cases.
  assert.match(
    read("src-tauri/src/lock.rs"),
    /fn capture_blocked_from[\s\S]*?if pairing_shown[\s\S]*?let owner_here/,
    "the lock's rule does not block a pairing code before the owner-is-here answer",
  );
});

await check("CONTROL: only a loosening waits for a live link", async () => {
  assert.match(fnBody(RUST, "devices_shared"), /if !retired && stale\(&app\)/);
  assert.ok(!/stale/.test(fnBody(RUST, "devices_remove")), "Remove must not wait");
  assert.ok(!/stale/.test(fnBody(RUST, "pair_cancel")), "Cancel must not wait");
});

if (fails.length) {
  console.log(`\n${fails.length} failed: ${fails.join("; ")}`);
  process.exit(1);
}
console.log("\nDevices hold");
