// Reminder offers for a promise in chat (src/promise-offer.js; the PC's
// jarvis_promise.py; JARVIS-API.md "Reminder offers for a promise in chat"). Plain Node, no browser:
// the helpers, the offer line driven with stand-in elements, and the wiring
// from the bar and the Brain to the Rust commands and the permission sets.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import {
  PROMISE_NO,
  PROMISE_SWITCH,
  PROMISE_YES,
  createPromiseOffer,
  mayAsk,
  readOffer,
  switchLine,
} from "../src/promise-offer.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..");
const read = (p) => readFileSync(join(ROOT, p), "utf8");
let n = 0;
const ok = (name, fn) => {
  return Promise.resolve()
    .then(fn)
    .then(() => {
      n += 1;
      console.log(`ok    ${name}`);
    });
};

function el() {
  const handlers = {};
  return {
    hidden: true,
    textContent: "",
    addEventListener: (k, f) => {
      handlers[k] = f;
    },
    click: () => handlers.click && handlers.click(),
  };
}

const OFFER = {
  title: "send Sam the file",
  date: "2026-12-18",
  time: "09:00",
  question: "Want a reminder at 09:00 on Friday to send Sam the file?",
};

await ok("only a typed line, outside Incognito and temporary chats, is asked about", () => {
  assert.equal(mayAsk({ provenance: "typed", text: "I'll call Sam Friday" }), true);
  for (const p of ["voice", "pasted", "picture_caption", "clipboard", null]) {
    assert.equal(mayAsk({ provenance: p, text: "I'll call Sam Friday" }), false, String(p));
  }
  assert.equal(mayAsk({ provenance: "typed", incognito: true, text: "x" }), false);
  assert.equal(mayAsk({ provenance: "typed", temporary: true, text: "x" }), false);
  assert.equal(mayAsk({ provenance: "typed", text: "  " }), false);
});

await ok("only a whole offer from the PC is read", () => {
  assert.deepEqual(readOffer({ ...OFFER, extra: 1 }), OFFER);
  assert.equal(readOffer(null), null);
  assert.equal(readOffer({ title: "x" }), null);
  assert.equal(readOffer({ ...OFFER, date: 3 }), null);
});

await ok("the switch's line says on, off, quiet or why", () => {
  assert.equal(switchLine({ on: true }), "On.");
  assert.equal(switchLine({ on: false }), "Off.");
  assert.match(switchLine({ on: true, quiet_until: 5, quiet_words: "Tuesday 15 December" }), /Tuesday 15 December/);
  assert.equal(switchLine({ on: false, why: "could not be read" }), "could not be read");
});

await ok("Remind me sets ONE reminder with the PC's date, time and title, and says so", async () => {
  const [box, line, yes, no] = [el(), el(), el(), el()];
  const calls = [];
  const said = [];
  const o = createPromiseOffer({
    box, line, yes, no,
    ask: async () => ({ ok: true, ...OFFER }),
    remind: async (p) => { calls.push(p); return { said: "Reminder set for 09:00 on Friday: send Sam the file." }; },
    notNow: async () => { throw new Error("not this one"); },
    say: (t) => said.push(t),
    onChange: () => {},
  });
  await o.consider("I'll send Sam the file Friday", { provenance: "typed" });
  assert.equal(box.hidden, false);
  assert.equal(line.textContent, OFFER.question);
  await yes.click();
  await new Promise((r) => setTimeout(r, 0));
  assert.deepEqual(calls.map((c) => [c.date, c.time, c.title]), [["2026-12-18", "09:00", "send Sam the file"]]);
  assert.equal(line.textContent, "Reminder set for 09:00 on Friday: send Sam the file.");
  assert.equal(yes.hidden, true);
  assert.equal(said.length, 1);
  await yes.click();
  assert.equal(calls.length, 1, "a second tap sets nothing more");
});

await ok("Not now tells the PC and says until when; a failed read offers nothing", async () => {
  const [box, line, yes, no] = [el(), el(), el(), el()];
  let nos = 0;
  const o = createPromiseOffer({
    box, line, yes, no,
    ask: async (t) => (t === "boom" ? Promise.reject(new Error("unreachable")) : OFFER),
    remind: async () => ({}),
    notNow: async () => { nos += 1; return { said: "OK. Atlas will not offer ... until Tuesday 15 December." }; },
    say: () => {},
    onChange: () => {},
  });
  await o.consider("boom", { provenance: "typed" });
  assert.equal(box.hidden, true);
  await o.consider("I'll send Sam the file Friday", { provenance: "voice" });
  assert.equal(box.hidden, true, "a spoken line is never sent");
  await o.consider("I'll send Sam the file Friday", { provenance: "typed" });
  await no.click();
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(nos, 1);
  assert.match(line.textContent, /Tuesday 15 December/);
});

await ok("the bar, the Brain, the commands and the permissions agree", () => {
  const main = read("src/main.js");
  const brain = read("src/brain.js");
  const html = read("src/index.html");
  const brainHtml = read("src/brain.html");
  const rs = read("src-tauri/src/brain/promise.rs");
  const lib = read("src-tauri/src/lib.rs");
  const build = read("src-tauri/build.rs");
  const surfaces = read("src-tauri/permissions/surfaces.toml");
  const quickbar = JSON.parse(read("src-tauri/capabilities/quickbar.json"));
  const brainCap = JSON.parse(read("src-tauri/capabilities/brain.json"));
  for (const c of ["promise_offer", "promise_remind", "promise_not_now"]) {
    assert.ok(main.includes(`"${c}"`), `main.js invokes ${c}`);
  }
  for (const c of ["promise_status", "set_promise_offers"]) {
    assert.ok(brain.includes(`"${c}"`), `brain.js invokes ${c}`);
  }
  for (const c of ["promise_offer", "promise_remind", "promise_not_now", "promise_status", "set_promise_offers"]) {
    assert.ok(rs.includes(`pub async fn ${c}(`), `promise.rs has ${c}`);
    assert.ok(lib.includes(`brain::promise::${c},`), `lib.rs registers ${c}`);
    assert.ok(build.includes(`"${c}",`), `build.rs lists ${c}`);
    assert.ok(surfaces.includes(`"allow-${c.replaceAll("_", "-")}"`), `a set allows ${c}`);
  }
  assert.ok(rs.includes('"/api/promise"') && rs.includes('"/api/schedule/add"'));
  assert.ok(quickbar.permissions.includes("promise-offer"));
  assert.ok(brainCap.permissions.includes("promise-switch"));
  assert.ok(html.includes(`id="promise-offer-yes">${PROMISE_YES}<`) && html.includes(`id="promise-offer-no">${PROMISE_NO}<`));
  assert.ok(brainHtml.includes(PROMISE_SWITCH));
});

await ok("the phone says the same words", () => {
  const kt = readFileSync(join(ROOT, "..", "jarvis-client/app/src/main/java/com/jarvis/client/net/PromiseOffer.kt"), "utf8");
  for (const w of [PROMISE_YES, PROMISE_NO, PROMISE_SWITCH]) {
    assert.ok(kt.includes(`"${w}"`), w);
  }
});

console.log(`\nall passed (${n})`);
