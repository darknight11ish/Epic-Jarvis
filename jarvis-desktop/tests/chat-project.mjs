// "Chat about this project" on the desktop (src/chat-project.js, 2026-12-11).
// Run: node tests/chat-project.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  matchProjectOffer, OFFER_STOPLIST, OFFER_MIN_LEN, createProjectOffer,
  parseProjects, routeProject, answeredNote, createProjectChat, projectAnswered,
  PROJECT_INCOGNITO, PROJECT_NONE,
} from "../src/chat-project.js";

const A = "0123456789abcdef0123456789abcdef";
const B = "fedcba9876543210fedcba9876543210";

// The list: only well-formed ids with a name.
assert.deepEqual(
  parseProjects({ projects: [{ id: A, name: " Atlas " }, { id: "x", name: "bad" }, { id: B, name: "" }, null] }),
  [{ id: A, name: "Atlas" }],
);
assert.deepEqual(parseProjects(null), []);

// "Answered inside the project" only when the PC's route names the same one.
const sent = { id: A, name: "Atlas" };
assert.equal(answeredNote(sent, { project: { id: A, name: "Atlas" } }), projectAnswered("Atlas"));
assert.equal(answeredNote(sent, { project: { id: B, name: "Other" } }), "");
assert.equal(answeredNote(sent, {}), "");
assert.equal(answeredNote(null, { project: { id: A } }), "");
assert.equal(routeProject({ project: { id: "" } }), null);

// A tiny DOM stand-in.
function el() {
  const e = { hidden: true, dataset: {}, children: [], attrs: {}, textContent: "", listeners: {},
    setAttribute(k, v) { this.attrs[k] = v; },
    replaceChildren(...c) { this.children = c; },
    appendChild(c) { this.children.push(c); },
    addEventListener(t, f) { this.listeners[t] = f; },
    ownerDocument: null };
  return e;
}
function build({ projects, incognito = false, fail = false }) {
  const doc = { createElement: () => el() };
  const button = el(); button.ownerDocument = doc; button.hidden = false;
  const menu = el(), strip = el(), line = el(), root = el();
  const said = []; let restarts = 0; let inc = incognito;
  const pc = createProjectChat({
    button, menu, strip, line, root,
    load: async () => { if (fail) throw new Error("no link"); return { projects }; },
    restart: () => { restarts += 1; },
    busy: () => false,
    incognito: () => inc,
    announce: (t) => said.push(t),
    onChange: () => {},
  });
  return { pc, menu, strip, line, said, restarts: () => restarts, setInc: (v) => { inc = v; }, button };
}

{
  const t = build({ projects: [{ id: A, name: "Atlas" }] });
  assert.equal(t.pc.sent(), null, "no project: nothing is sent");
  await t.pc.toggle();
  assert.equal(t.menu.hidden, false);
  assert.equal(t.menu.children.length, 1);
  t.menu.children[0].listeners.click();
  assert.deepEqual(t.pc.sent(), { id: A, name: "Atlas" });
  assert.equal(t.restarts(), 1, "choosing starts a new conversation");
  assert.match(t.line.textContent, /Project chat: Atlas/);
  t.setInc(true);
  assert.equal(t.pc.sent(), null, "never sent beside Incognito");
  t.setInc(false);
  t.pc.confirmed({ project: { id: A, name: "Atlas" } });
  assert.match(t.line.textContent, /Answered inside the project "Atlas"/);
  await t.pc.toggle();
  assert.equal(t.pc.sent(), null, "pressing again leaves the project");
  assert.equal(t.restarts(), 2);
  assert.equal(t.strip.hidden, true);
}
{
  const t = build({ projects: [{ id: A, name: "Atlas" }], incognito: true });
  await t.pc.toggle();
  assert.equal(t.line.textContent, PROJECT_INCOGNITO);
  assert.equal(t.menu.hidden, true);
}
{
  const t = build({ projects: [] });
  await t.pc.toggle();
  assert.equal(t.line.textContent, PROJECT_NONE);
}
{
  const t = build({ projects: [], fail: true });
  await t.pc.toggle();
  assert.match(t.line.textContent, /no link/);
  assert.equal(t.pc.sent(), null);
}
{
  const t = build({ projects: [{ id: A, name: "Atlas" }] });
  await t.pc.toggle();
  t.menu.children[0].listeners.click();
  t.pc.offQuietly();
  assert.equal(t.pc.sent(), null);
  assert.equal(t.restarts(), 1, "a quiet end does not restart again");
}

// The offer rule is the phone's too: both read ONE table of cases.
const cases = JSON.parse(readFileSync(new URL(
  "../../jarvis-client/app/src/test/resources/contract/project-offer-cases.json", import.meta.url), "utf8"));
assert.equal(OFFER_MIN_LEN, cases.min_len);
assert.deepEqual([...OFFER_STOPLIST].sort(), cases.stoplist);
cases.cases.forEach((c, i) => {
  const projects = c.projects.map((name, n) => ({ id: String(n), name }));
  const got = matchProjectOffer(c.text, projects);
  assert.equal(got ? got.name : null, c.expect, `case ${i}: ${JSON.stringify(c.text)}`);
});

// The HUD page carries a byte-identical copy of the matcher.
const hud = readFileSync(new URL("../src/jarvis_hud.html", import.meta.url), "utf8");
const src = readFileSync(new URL("../src/chat-project.js", import.meta.url), "utf8");
const grab = (t) => /BEGIN project-offer-matcher[^\n]*\n([\s\S]*?)\/\/ END project-offer-matcher/.exec(t);
assert.ok(grab(hud), "the HUD page has the matcher block");
const plain = (t) => grab(t)[1].replace(/^export /gm, "").trim();
assert.equal(plain(hud), plain(src), "HUD matcher drifted from src/chat-project.js");

// The offer: asks, never switches; Not now is remembered for the chat.
{
  const mk = () => { const e = { hidden: true, textContent: "", l: {}, addEventListener(t, f) { this.l[t] = f; } }; return e; };
  const box = mk(), line = mk(), yes = mk(), no = mk();
  let accepted = null; let isBlocked = false;
  const offer = createProjectOffer({ box, line, yes, no,
    load: async () => ({ projects: [{ id: "0123456789abcdef0123456789abcdef", name: "Atlas" }] }),
    blocked: () => isBlocked, accept: (p) => { accepted = p; }, onChange() {} });
  await offer.consider("how is the atlas project going");
  assert.equal(box.hidden, false);
  assert.match(line.textContent, /Atlas/);
  assert.equal(accepted, null, "an offer never switches by itself");
  no.l.click();
  assert.equal(box.hidden, true);
  await offer.consider("atlas again");
  assert.equal(box.hidden, true, "turned down: not offered again in this chat");
  offer.reset();
  await offer.consider("atlas again");
  assert.equal(box.hidden, false);
  yes.l.click();
  assert.equal(accepted.name, "Atlas");
  assert.equal(box.hidden, true);
  isBlocked = true;
  await offer.consider("atlas");
  assert.equal(box.hidden, true, "no offer while a project is chosen or Incognito is on");
}
// It is one of the day's offers (offers.js): the PC may say not today, and is
// only asked when there is something to show.
{
  const box = { hidden: true }, line = {}, b = { addEventListener() {} };
  let asked = 0, may = false;
  const offer = createProjectOffer({ box, line, yes: b, no: b, may: async () => { asked += 1; return may; },
    load: async () => ({ projects: [{ id: A, name: "Atlas" }] }), blocked: () => false, accept() {}, onChange() {} });
  await offer.consider("what is the weather");
  assert.equal(asked, 0, "no match: nothing is counted");
  await offer.consider("atlas again");
  assert.equal(box.hidden, true, "not today");
  may = true;
  await offer.consider("atlas again");
  assert.equal(box.hidden, false);
}
console.log("chat-project: all checks passed");
