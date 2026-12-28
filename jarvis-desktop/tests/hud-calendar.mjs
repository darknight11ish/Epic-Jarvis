/**
 * hud-calendar.mjs - the owner's own calendar in the desktop HUD (2026-10-29).
 *
 *   node tests/hud-calendar.mjs
 *
 * WHAT THIS IS. The owner asked for "a full fledged easy to use calendar built
 * into Atlas", local only, drawn in the HUD, with month / week / day views, an
 * add and an edit, ON by default and disableable. The store and the four
 * `/api/calendar*` routes are the backend slice's; THIS suite is the desktop
 * half: the card, the sheet, the three views, the one form, the two writes, and
 * the Edit HUD registration the owner made a standing rule ("every easily
 * accessible feature must be addable to the main screen from Edit HUD").
 *
 * HOW IT RUNS WITHOUT A BROWSER. The calendar's script is a block INSIDE
 * jarvis_hud.html (the page is vendored from the backend and must stay
 * byte-identical, so it cannot become a module). This suite therefore takes
 * that exact block out of the page and RUNS it against a tiny fake document -
 * not a copy of its logic, the real thing - so what is asserted here is what
 * the HUD really does. CI's `frontend` job runs this in its Node shards.
 *
 * WHAT IS PROVEN:
 *
 *   1. EVERY STATE IS SAID IN WORDS, never a blank: the feature switched off,
 *      an empty week, a day with nothing on it, a read that failed, and the
 *      locked read. There is no countdown anywhere - a time is a time.
 *   2. the three views really draw: a six-week month grid (Monday first), the
 *      week's seven columns, and the day's own list; a multi-day event is ONE
 *      bar across the days it covers, with a lane so two never overlap.
 *   3. the ONE form's values become the EXACT argument objects the two Rust
 *      commands take, and the repeat words are the STORE's own
 *      (none/daily/weekly/monthly) - not the schedule's five.
 *   4. the read asks for its window through the shell's allow-list, and the
 *      writes go through `hud_calendar_add` / `hud_calendar_act` only.
 *   5. the card is a real registry card: in CARD_REGISTRY, in MOVABLE_IDS, in
 *      CARD_DOM, in every built-in preset, mirrored in
 *      contract/hud-presets.json - and an owner who ALREADY saved a layout
 *      still gets it back (`withRegistryCards`), which is the half that makes
 *      "addable from Edit HUD" true for him rather than only for a fresh
 *      install.
 *   6. the Rust door: the two commands are in the handler, in build.rs's
 *      manifest, in the HUD's capability and its own permission set; the read
 *      is on hud_proxy's fixed list with its one bounded query; and App lock
 *      blanks the titles, places and notes while keeping the days.
 *   7. the page is still ONE page: the three vendored copies are byte
 *      identical, and no raw JSON is ever put on screen.
 *   8. FAIL CLOSED (2026-10-30): an answer this page does not understand -
 *      `?id=`'s `{"ok": true, "event": {...}}`, a bare event, an array, an
 *      empty body, `available` that is not a boolean, `events` that is not an
 *      array - is refused IN WORDS and draws nothing. It is never read as "an
 *      available calendar with no events", and a write the PC did not confirm
 *      with `{"ok": true}` is never reported as saved.
 *   9. THE DAYLIGHT-SAVING DAY (2026-11-01 and 2026-03-08, fixed dates with an
 *      explicit "now"): a timed event's state is right on a 23- or 25-hour
 *      local day, because its moment is built from the day's own calendar
 *      components and not from local midnight plus absolute milliseconds. The
 *      old arithmetic moved every event an hour on those two days - this PC
 *      read an event at 12:14 as 11:14 and called it "past" five minutes after
 *      it started - and used to hide, because the other cases are built from
 *      the real clock and only failed ON the transition day. All-day events,
 *      an hour-long event with no end time, one that crosses midnight and a
 *      multi-day event whose last day is the transition day are covered.
 *
 * NOT here: the real WebView2 window (a rebuild and install after merge), the
 * store itself (backend/test_local_calendar.py), and a real PC's events.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

import {
  CARD_REGISTRY,
  PRESETS,
  presetLayout,
  normalizeLayout,
} from "../src/hud-layout.js";
import {
  CARD_DOM,
  MOVABLE_IDS,
  withRegistryCards,
} from "../src/hud-edit.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const DESKTOP = join(HERE, "..");
const REPO = join(DESKTOP, "..");
const SRC = join(DESKTOP, "src");
const TAURI = join(DESKTOP, "src-tauri");
const read = (...parts) => readFileSync(join(...parts), "utf8");

const PAGE = read(SRC, "jarvis_hud.html");
const CONTRACT = JSON.parse(read(REPO, "contract", "hud-presets.json"));
const PROXY = read(TAURI, "src", "hud_proxy.rs");
const LOCK = read(TAURI, "src", "lock", "rules.rs");
const LIB = read(TAURI, "src", "lib.rs");
const BUILD_RS = read(TAURI, "build.rs");
const COMMAND = read(TAURI, "src", "hud_calendar.rs");
const BODY = read(TAURI, "src", "brain", "calendar.rs");
const CAP = JSON.parse(read(TAURI, "capabilities", "hud.json"));
const SURFACES = read(TAURI, "permissions", "surfaces.toml");
const PERM_ADD = read(TAURI, "permissions", "autogenerated", "hud_calendar_add.toml");
const PERM_ACT = read(TAURI, "permissions", "autogenerated", "hud_calendar_act.toml");

let passed = 0;
const fails = [];
async function check(name, fn) {
  try {
    await fn();
    passed += 1;
    console.log(`ok    ${name}`);
  } catch (error) {
    fails.push(name);
    console.log(`FAIL  ${name}\n      ${error.message}`);
  }
}

/* ── the calendar block, taken out of the real page ─────────────────────── */

const START = "  /* ── the calendar (2026-10-29) ──";
const at = PAGE.indexOf(START);
assert.ok(at > 0, "the calendar block's own heading is not in the page");
const tail = PAGE.indexOf("  }());", at);
assert.ok(tail > at, "the calendar block has no end");
const BLOCK = PAGE.slice(at, tail + "  }());".length);

/** Every `id="…"` the page's markup carries, so the fake document can answer
 *  `getElementById` honestly instead of for a hand-written list that drifts. */
const IDS = new Set();
for (const match of PAGE.matchAll(/\bid="([a-z0-9-]+)"/g)) IDS.add(match[1]);

function makeNode(tag) {
  return {
    tagName: String(tag || "div").toUpperCase(),
    className: "",
    id: "",
    hidden: false,
    disabled: false,
    checked: false,
    value: "",
    type: "",
    textContent: "",
    children: [],
    style: {},
    dataset: {},
    attrs: {},
    isConnected: true,
    appendChild(child) { this.children.push(child); child.parentNode = this; return child; },
    insertBefore(child, before) {
      const index = before ? this.children.indexOf(before) : -1;
      if (index < 0) this.children.push(child); else this.children.splice(index, 0, child);
      child.parentNode = this;
      return child;
    },
    replaceChildren(...kids) { this.children = []; kids.forEach((kid) => this.appendChild(kid)); },
    remove() {
      if (this.parentNode && this.parentNode.children) {
        const index = this.parentNode.children.indexOf(this);
        if (index >= 0) this.parentNode.children.splice(index, 1);
      }
      this.isConnected = false;
    },
    setAttribute(name, value) { this.attrs[name] = String(value); },
    getAttribute(name) { return name in this.attrs ? this.attrs[name] : null; },
    removeAttribute(name) { delete this.attrs[name]; },
    hasAttribute(name) { return name in this.attrs; },
    addEventListener() {},
    removeEventListener() {},
    focus() {},
    blur() {},
    querySelectorAll() { return []; },
    querySelector() { return null; },
    closest() { return makeNode("div"); },
    contains() { return false; },
  };
}

/** All the text one node holds, in order - what the owner actually reads. */
function words(node) {
  if (!node) return "";
  let out = String(node.textContent || "");
  for (const child of node.children || []) out += ` ${words(child)}`;
  return out.replace(/\s+/g, " ").trim();
}

/** The card's own words: its clock line, its error, its note, its list and the
 *  two buttons. The fake document has no tree, so the parts are named here -
 *  every one of them is a real element of the page's markup. */
const CARD_PARTS = ["cal-card-when", "cal-card-error", "cal-card-note",
  "cal-card-list", "cal-card-actions"];
const PANEL_PARTS = ["cal-banner", "cal-period", "cal-head-when", "cal-grid",
  "cal-week-band", "cal-week-cols", "cal-day-view", "cal-side-list",
  "cal-side-title", "cal-form"];
const textOf = (nodes, ids) => ids.map((id) => words(nodes.get(id)))
  .filter(Boolean).join(" ").replace(/\s+/g, " ").trim();

/** Build the page's calendar block, run it, and hand back its own hook. */
function runCalendar(answer) {
  const nodes = new Map();
  for (const id of IDS) {
    const node = makeNode("div");
    node.id = id;
    nodes.set(id, node);
  }
  // The two the markup carries `hidden` on.
  nodes.get("calendar-panel").hidden = true;
  nodes.get("rail-calendar").hidden = true;

  const document = {
    documentElement: makeNode("html"),
    activeElement: null,
    hidden: false,
    createElement: (tag) => makeNode(tag),
    createTextNode: (text) => ({ nodeType: 3, textContent: String(text), children: [] }),
    getElementById: (id) => nodes.get(id) || null,
    querySelectorAll: () => [],
    querySelector: () => null,
    addEventListener() {},
    removeEventListener() {},
  };
  const window = {
    fetch: () => Promise.resolve({
      ok: answer.ok !== false,
      status: answer.status || 200,
      json: () => Promise.resolve(answer.body),
    }),
    addEventListener() {},
    removeEventListener() {},
  };
  // A closed timer: the block's own 5-minute beat must not be scheduled, or
  // this process would never exit. `refresh` still runs once, immediately.
  const timers = [];
  const setTimeout = (fn, ms) => { timers.push(ms); return timers.length; };
  const clearTimeout = () => {};
  // eslint-disable-next-line no-new-func
  new Function("window", "document", "setTimeout", "clearTimeout", BLOCK)(
    window, document, setTimeout, clearTimeout,
  );
  const api = window.__hudCalendar;
  assert.ok(api, "the page did not expose its calendar hook");
  return { api, nodes, window, document, timers,
    card: () => textOf(nodes, CARD_PARTS),
    panel: () => textOf(nodes, PANEL_PARTS) };
}

/** Let the block's first read finish (it is one promise chain, two steps). */
async function settle(run) {
  for (let i = 0; i < 10; i += 1) await Promise.resolve();
  return run;
}

const pad = (n) => String(n).padStart(2, "0");
const iso = (d) => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
const NOW = new Date();
const midnight = new Date(NOW.getFullYear(), NOW.getMonth(), NOW.getDate());
const TODAY = iso(midnight);
const plus = (days) => {
  const d = new Date(midnight.getTime());
  d.setDate(d.getDate() + days);
  return iso(d);
};

/** A timed event that has NOT started yet, whatever time this suite runs at -
 *  a fixed "14:30 today" is in the past for anyone running it in the evening,
 *  and the card's whole job is to show what is still to come. */
/* "Soon" must be TODAY and still ahead - the card lists today's remaining
   events. The first version was `NOW + 90 min` with its 45-minute END on
   today's date too, and it broke twice over: from 21:45Z the end rolled to
   00:xx while its date stayed today, so the card (correctly) read the event as
   already ended and dropped it - and from 22:30Z the start itself was on
   tomorrow. Both are fixed: the start is clamped to today with a minute to
   spare, the end carries the END's own date, and the clamp is proved over every
   hour of a fake day so this cannot come back at one particular hour. */
const endOfToday = midnight.getTime() + 24 * 60 * 60000;
const SOON_MS = Math.min(NOW.getTime() + 90 * 60000, endOfToday - 60000);
const SOON = new Date(SOON_MS);
const SOON_DATE = iso(SOON);
const SOON_TIME = `${pad(SOON.getHours())}:${pad(SOON.getMinutes())}`;
const SOON_END = `${pad(new Date(SOON.getTime() + 45 * 60000).getHours())}:`
  + `${pad(new Date(SOON.getTime() + 45 * 60000).getMinutes())}`;
/* The END's own date, not the start's: an event that starts near midnight ends
   on the NEXT day, and the fixture has to say so - otherwise the card rightly
   reads its 00:xx end on today's date as already past and drops the event. */
const SOON_END_DATE = iso(new Date(SOON.getTime() + 45 * 60000));
for (let hour = 0; hour < 24; hour += 1) {
  const fakeNow = new Date(midnight.getTime() + hour * 60 * 60000 + 30 * 60000);
  const fakeMidnight = new Date(fakeNow.getFullYear(), fakeNow.getMonth(), fakeNow.getDate());
  const fakeEnd = fakeMidnight.getTime() + 24 * 60 * 60000;
  const fakeSoon = Math.min(fakeNow.getTime() + 90 * 60000, fakeEnd - 60000);
  if (iso(new Date(fakeSoon)) !== iso(fakeNow)) {
    throw new Error(`the "soon" fixture leaves today at ${hour}:30 - the card would `
      + "not list it, which is what CI hit at 22:00 UTC");
  }
}

/* The PC's own answer, in the contract's shape (jarvis_local_calendar.py). */
const READ_BODY = {
  available: true,
  on: true,
  days: 90,
  window: { start: TODAY, end: plus(90) },
  sources: {
    local: { state: "on", count: 2 },
    google: { state: "not_on_a_screen" },
    ical: { state: "not_on_a_screen" },
  },
  events: [
    {
      id: "c0123456789", title: "Dentist", date: SOON_DATE, time: SOON_TIME,
      end_date: SOON_END_DATE, end_time: SOON_END, all_day: false,
      place: "High Street", notes: "Bring the form", remind_minutes: 30,
      recurrence: "none", tz: "America/Los_Angeles", source: "local",
    },
    {
      id: "c012345678a", title: "Trip", date: plus(2), time: null,
      end_date: plus(4), end_time: null, all_day: true, place: "", notes: "",
      remind_minutes: null, recurrence: "weekly", tz: "America/Los_Angeles",
      source: "local",
    },
  ],
};

const event = (over) => ({
  id: "c012345678a", title: "Trip", date: plus(1), endDate: plus(3),
  allDay: true, time: "", endTime: "", place: "", notes: "", remind: null,
  repeat: "", tz: "", source: "local", hidden: false,
  ...over,
});

/* ── 1. every state in words ────────────────────────────────────────────── */

const live = await settle(runCalendar({ body: READ_BODY }));

await check("the switch being OFF is said in words, and nothing is deleted by it", async () => {
  const off = await settle(runCalendar({ body: { ...READ_BODY, on: false, events: [] } }));
  const card = off.card();
  assert.match(card, /The Atlas Calendar is off\./, card);
  assert.match(card, /Nothing was deleted/, card);
  assert.match(card, /Turn it on in Atlas Settings/, card);
  assert.equal(off.nodes.get("rail-calendar").hidden, false,
    "the card hid itself when the switch went off - a vanishing card reads as a fault");
  assert.equal(off.nodes.get("cal-card-actions").hidden, true,
    "the off card still offers an Add button that can only fail");
  // And the sheet says the same thing if it is open.
  off.api.open();
  assert.match(off.panel(), /The Atlas Calendar is off/);
  assert.equal(off.nodes.get("cal-form").hidden, true, "the form opened while off");
});

await check("an empty window is a sentence, not a blank card", async () => {
  const empty = await settle(runCalendar({
    body: { ...READ_BODY, events: [], sources: { local: { state: "on", count: 0 } } },
  }));
  assert.match(empty.card(), /Nothing in the next 7 days\./);
  assert.equal(empty.nodes.get("rail-calendar").hidden, false);
});

await check("a read that failed says what failed, and never invents an empty day", async () => {
  const failed = await settle(runCalendar({ ok: false, status: 404, body: { ok: false } }));
  const card = failed.card();
  assert.match(card, /does not have the calendar yet/, card);
  assert.match(card, /Nothing to show until it answers\./, card);
  assert.equal(failed.api.read({ available: false, error: "x" }).available, false);
});

await check("a 500 and a refused read are said differently from a missing calendar", () => {
  const { api } = live;
  assert.match(api.readFailure(404, ""), /does not have the calendar yet/);
  assert.match(api.readFailure(503, ""), /answered HTTP 503/);
  assert.match(api.readFailure(403, ""), /refused the read/);
  assert.equal(api.readFailure(500, "The PC said why."), "The PC said why.",
    "the PC's own sentence must win over our guess");
});

await check("the locked read keeps the days and takes every word away", async () => {
  const locked = await settle(runCalendar({
    body: {
      ...READ_BODY,
      hidden: true,
      hidden_count: 2,
      events: READ_BODY.events.map((ev) => ({ ...ev, title: "", place: "", notes: "" })),
    },
  }));
  const card = locked.card();
  assert.match(card, /2 events/, card);
  assert.match(card, /Hidden - open Atlas to see them\./, card);
  assert.doesNotMatch(card, /Dentist|Trip/, card);
});

/* DEF-026 (the desktop twin of the phone's DEF-025, field test 2026-10-31
 * pass 9 P8): a calendar WRITE's confirmation is the PC's own sentence,
 * `jarvis_local_calendar._said()`'s "<title>, Saturday 31 October at
 * 09:00." - it names the event. The banner drew it BEFORE the locked-read
 * sentence, so with App lock / "Hide memory lists" on the very title the grid
 * had just hidden appeared under the calendar. The guard is bannerSaid(): while
 * wordsHidden() it returns one fixed title-free line per kind (an unknown kind
 * fails closed to the Saved line); visible titles still get the PC's sentence.
 * The two states below are the same `state.said`/`state.saidKind` the real
 * write handlers set, drawn by the real paint(). */
const DEF_026_TITLE = "ZZ field test delete me, Saturday 31 October at 09:00.";

await check("DEF-026: a write's confirmation never names a title while titles are hidden", async () => {
  const locked = await settle(runCalendar({
    body: {
      ...READ_BODY,
      hidden: true,
      hidden_count: 2,
      events: READ_BODY.events.map((ev) => ({ ...ev, title: "", place: "", notes: "" })),
    },
  }));
  locked.api.open();
  locked.api.state.said = DEF_026_TITLE;
  locked.api.state.saidAt = Date.now();
  locked.api.state.saidKind = "saved";
  locked.api.paint();
  const hiddenSave = words(locked.nodes.get("cal-banner"));
  assert.equal(hiddenSave,
    "Saved. Its words stay hidden while your memory lists are hidden.");
  assert.doesNotMatch(hiddenSave, /ZZ field test|Saturday 31 October/,
    "the PC's title-bearing sentence still reached the banner");
  // The helper itself is the one place that decides, and it fails closed.
  assert.equal(locked.api.bannerSaid(), locked.api.hiddenSaid.saved);
  // A delete says Deleted; an unknown kind must NOT fall back to the PC's words.
  locked.api.state.saidKind = "deleted";
  locked.api.paint();
  assert.equal(words(locked.nodes.get("cal-banner")),
    "Deleted. Its words stay hidden while your memory lists are hidden.");
  locked.api.state.saidKind = "";
  locked.api.paint();
  assert.equal(words(locked.nodes.get("cal-banner")),
    "Saved. Its words stay hidden while your memory lists are hidden.",
    "an unknown write kind fell back to the PC's title-bearing sentence");
  // Visible titles: the PC's sentence, unchanged.
  locked.api.state.read.hidden = false;
  locked.api.state.saidKind = "saved";
  locked.api.paint();
  assert.equal(words(locked.nodes.get("cal-banner")), DEF_026_TITLE);
  // The old unconditional draw is gone; bannerSaid is the one guard.
  assert.doesNotMatch(BLOCK, /banner\.textContent = state\.said/);
  assert.match(BLOCK, /banner\.textContent = bannerSaid\(\)/);
});

await check("the drawn card lists today's events by time, and never a countdown", () => {
  const card = live.card();
  assert.ok(card.includes(SOON_TIME), `the card does not list ${SOON_TIME}: ${card}`);
  assert.match(card, /Dentist/, card);
  assert.doesNotMatch(card, /\bin \d+ (minute|hour|day)/i, card);
  assert.doesNotMatch(card, /\d+ (minute|hour)s? left/i, card);
});

await check("no raw JSON reaches the screen in any state", () => {
  for (const node of live.nodes.values()) {
    const text = words(node);
    assert.doesNotMatch(text, /\{"|"\w+":\s/, `${node.id} shows JSON: ${text}`);
  }
});

/* ── 1b. FAIL CLOSED: a shape nobody understands is never a calendar ─────── */

await check("an answer this page does not understand is refused, never drawn", async () => {
  // A REAL shape of the PC's that is NOT the list read: `?id=` answers one
  // event as `{"ok": true, "event": {...}}` (jarvis_local_calendar.get_one).
  // Before 2026-10-30 the read was `available !== false`, so this became "an
  // available calendar with no events" - the card drew "Nothing in the next
  // 7 days" over the owner's own day from an answer nobody had understood.
  const one = await settle(runCalendar({
    body: {
      ok: true,
      event: { id: "c0123456789", title: "Dentist", date: TODAY,
        time: "14:30", all_day: false },
    },
  }));
  const cardText = one.card();
  assert.match(cardText, /shape this window does not understand/, cardText);
  assert.doesNotMatch(cardText, /Nothing in the next 7 days/, cardText);
  assert.doesNotMatch(cardText, /Dentist/, cardText);
  assert.equal(one.nodes.get("rail-calendar").hidden, false,
    "the card hid itself: a blank card reads as a fault, a sentence does not");
  // The sheet says the same thing, and no day in it is invented.
  one.api.open();
  assert.match(one.panel(), /shape this window does not understand/);
  assert.doesNotMatch(one.panel(), /Dentist/);
  assert.equal(one.api.read({ ok: true, event: {} }).unknown, true);
  // Every other shape this page was not taught: a bare event, an array, an
  // empty body, no body, a non-array `events`, a non-boolean `available`, and
  // a list that never says `available` at all. None may become a calendar.
  for (const body of [
    { id: "c0123456789", date: TODAY, title: "Hostile" },
    [{ id: "c0123456789", date: TODAY, title: "Hostile" }],
    {},
    null,
    { available: true, events: { 0: { id: "c0123456789", date: TODAY } } },
    { available: "true", events: [] },
    { events: [READ_BODY.events[0]] },
  ]) {
    const read = one.api.read(body);
    assert.equal(read.available, false, `drawn as a calendar: ${JSON.stringify(body)}`);
    assert.equal(read.unknown, true, `not refused: ${JSON.stringify(body)}`);
    assert.equal(read.events.length, 0, `an event came out of ${JSON.stringify(body)}`);
    assert.equal(read.hidden, false, JSON.stringify(body));
    const painted = await settle(runCalendar({ body }));
    const text = painted.card();
    assert.match(text, /does not understand/, text);
    assert.doesNotMatch(text, /Nothing in the next 7 days/, text);
  }
});

await check("a write the PC did not confirm is never called a save", () => {
  const { api } = live;
  // The contract's own success, and only that.
  assert.equal(api.confirmed({ ok: true, event: {}, said: "Added." }), true);
  for (const reply of [
    null, undefined, {}, { event: {} }, { said: "Saved." }, { ok: false },
    { ok: "true" }, { ok: 1 }, [], "ok", 0,
  ]) {
    assert.equal(api.confirmed(reply), false, `accepted ${JSON.stringify(reply)}`);
  }
  // A refusal's own words are used when they are strings, and never when not.
  assert.equal(api.replyError({ ok: false, error: "The store is full." }, "fallback"),
    "The store is full.");
  assert.equal(api.replyError({ ok: false, reason: "full" }, "fallback"), "full");
  assert.equal(api.replyError({ ok: false }, "fallback"), "fallback");
  assert.equal(api.replyError({ error: { nested: "x" } }, "fallback"), "fallback");
  // Both write handlers go through it, so the old `reply.ok === false` test -
  // which read an answer with no `ok` at all as a save - cannot come back.
  assert.doesNotMatch(BLOCK, /reply\.ok === false/,
    "a write handler still accepts an unknown reply as a save");
  assert.match(BLOCK, /if \(!confirmed\(reply\)\)/);
});

/* ── 2. the three views really draw ─────────────────────────────────────── */

await check("the month grid is six full weeks and always starts on a Monday", () => {
  const { api } = live;
  for (const [year, month] of [[2026, 11], [2026, 2], [2024, 2], [2027, 1]]) {
    const weeks = api.monthGrid(year, month);
    assert.equal(weeks.length, 6, `${year}-${month} has ${weeks.length} weeks`);
    for (const week of weeks) {
      assert.equal(week.length, 7);
      assert.equal(new Date(`${week[0]}T12:00:00`).getDay(), 1,
        `${year}-${month} does not start on a Monday`);
    }
    const firstOfNext = new Date(year, month, 1, 12, 0, 0);
    assert.ok(new Date(`${weeks[5][6]}T12:00:00`) >= firstOfNext,
      `${year}-${month} does not reach into the next month`);
  }
});

await check("a week is the seven days around the chosen one, Monday first", () => {
  const week = live.api.weekOf("2026-11-03");
  assert.equal(week.length, 7);
  assert.equal(new Date(`${week[0]}T12:00:00`).getDay(), 1);
  assert.ok(week.includes("2026-11-03"), week.join(","));
});

await check("a multi-day event is ONE bar, clipped to the week, in its own lane", () => {
  const { api } = live;
  const week = api.weekOf("2026-11-04");
  const start = week[1], end = week[3];
  const bars = api.barsFor(week, [event({ date: start, endDate: end })]);
  assert.equal(bars.length, 1);
  assert.equal(bars[0].start, start);
  assert.equal(bars[0].end, end);
  assert.equal(bars[0].span, 3, "the bar does not cover the three days it spans");
  assert.equal(bars[0].col, 1);
  // A bar that runs off the week is CLIPPED and says which end continues.
  const clipped = api.barsFor(week, [event({ date: week[0], endDate: week[5] })]);
  assert.equal(clipped[0].span, 6);
  // Two spanning events on the same days never overlap: they take lanes.
  const two = api.barsFor(week, [
    event({ id: "c0000000001", date: start, endDate: end }),
    event({ id: "c0000000002", date: start, endDate: end }),
  ]);
  assert.equal(two.length, 2);
  assert.notEqual(two[0].lane, two[1].lane, "two bars were drawn in one lane");
});

await check("a timed event is past, now or upcoming - and that is the only state", () => {
  const { api } = live;
  const at = (minutes) => {
    const d = new Date(NOW.getTime() + minutes * 60000);
    return event({
      id: "c0123456789", title: "x", allDay: false, date: iso(d), endDate: iso(d),
      time: `${pad(d.getHours())}:${pad(d.getMinutes())}`, endTime: "",
    });
  };
  assert.equal(api.stateOf(at(-240)), "past");
  assert.equal(api.stateOf(at(120)), "upcoming");
  assert.equal(api.stateOf(at(-5)), "now");
  assert.deepEqual(["past", "now", "upcoming"].includes(api.stateOf(at(0))), true);
});

/* ── 2b. THE DAYLIGHT-SAVING DAY (2026-11-01, 2026-03-08) ────────────────────
 *
 * The HUD's event moment used to be LOCAL MIDNIGHT PLUS THE CLOCK TIME IN
 * ABSOLUTE MILLISECONDS (the page's old `dayStart()`), and a daylight-saving
 * day is 23 or 25 local hours long, so on the two transition days every event
 * read ONE HOUR OUT: on 2026-11-01 an event at 12:14 was computed as 11:14 and
 * said "past" five minutes after it began (the one failure this suite reported
 * on this PC), and on 2026-03-08 it was computed an hour late and said
 * "upcoming". The check above could not see it: it builds its fixtures from the
 * real clock, so it only failed ON the transition day itself, and CI (UTC, no
 * daylight saving) can never fail it.
 *
 * THESE CASES ARE FIXED DATES with an explicit "now", so they are identical on
 * every run of the year, and they drive the real page helper (`stateOf`) - no
 * copy of the arithmetic. Each "now" is the TRUE local instant, built from
 * local calendar components, which is the time the owner's clock shows.
 *
 * HONEST LIMIT: on a PC whose zone has no daylight saving (CI runs in UTC) the
 * old and the new arithmetic come out the same number, so nothing here can fail
 * there. What they fix is the hiding: on THIS PC they now fail on any day of
 * the year, not only on the two transition days. */
const onDay = (day, hhmm) => {
  const [y, m, d] = day.split("-").map(Number);
  const [h, min] = hhmm.split(":").map(Number);
  return new Date(y, m - 1, d, h, min, 0).getTime();
};
const timedOn = (day, time, endTime) => event({
  id: "c0123456789", title: "Dentist", allDay: false,
  date: day, endDate: day, time, endTime,
});
/* The two transition days, and two ordinary ones beside them so a case that
   would pass anywhere cannot hide a case that only the transition days expose. */
const DST_FALL_BACK = "2026-11-01";   // 25 local hours long
const DST_SPRING_FORWARD = "2026-03-08"; // 23 local hours long
const PLAIN_DAYS = ["2026-11-02", "2026-07-15"];

await check("an event keeps its clock time on a daylight-saving day", () => {
  const { api } = live;
  for (const day of [DST_FALL_BACK, DST_SPRING_FORWARD, ...PLAIN_DAYS]) {
    const ev = timedOn(day, "05:30", "06:00");
    assert.equal(api.stateOf(ev, onDay(day, "05:25")), "upcoming",
      `${day}: not yet started at 05:25, but said otherwise`);
    assert.equal(api.stateOf(ev, onDay(day, "05:30")), "now",
      `${day}: an event at 05:30 is not "now" at 05:30 - the moment is shifted`);
    assert.equal(api.stateOf(ev, onDay(day, "05:35")), "now",
      `${day}: five minutes after 05:30 the event is not "now" (the reported bug)`);
    assert.equal(api.stateOf(ev, onDay(day, "05:59")), "now", `${day}: 05:59`);
    assert.equal(api.stateOf(ev, onDay(day, "06:00")), "past", `${day}: 06:00`);
    assert.equal(api.stateOf(ev, onDay(day, "06:35")), "past", `${day}: 06:35`);
  }
});

await check("an event with no end time lasts one hour of the clock on a DST day", () => {
  const { api } = live;
  const fall = timedOn(DST_FALL_BACK, "12:14", "");
  assert.equal(api.stateOf(fall, onDay(DST_FALL_BACK, "12:19")), "now",
    "an event at 12:14 is not happening five minutes later on 2026-11-01");
  assert.equal(api.stateOf(fall, onDay(DST_FALL_BACK, "13:13")), "now");
  assert.equal(api.stateOf(fall, onDay(DST_FALL_BACK, "13:14")), "past",
    "the hour it lasts was measured in absolute milliseconds, not on the clock");
  const spring = timedOn(DST_SPRING_FORWARD, "12:14", "");
  assert.equal(api.stateOf(spring, onDay(DST_SPRING_FORWARD, "12:13")), "upcoming");
  assert.equal(api.stateOf(spring, onDay(DST_SPRING_FORWARD, "12:19")), "now");
  assert.equal(api.stateOf(spring, onDay(DST_SPRING_FORWARD, "13:14")), "past");
});

await check("an event that crosses midnight on a DST day still ends an hour later", () => {
  const { api } = live;
  const ev = timedOn(DST_FALL_BACK, "23:30", ""); // no end time: ends 00:30
  assert.equal(api.stateOf(ev, onDay(DST_FALL_BACK, "23:55")), "now",
    "an event at 23:30 on 2026-11-01 was read as already over at 23:55");
  assert.equal(api.stateOf(ev, onDay("2026-11-02", "00:00")), "now");
  assert.equal(api.stateOf(ev, onDay("2026-11-02", "00:29")), "now");
  assert.equal(api.stateOf(ev, onDay("2026-11-02", "00:30")), "past");
});

await check("an all-day event covers its whole local day, 23 or 25 hours long", () => {
  const { api } = live;
  const fall = event({ date: DST_FALL_BACK, endDate: DST_FALL_BACK, allDay: true });
  assert.equal(api.stateOf(fall, onDay(DST_FALL_BACK, "00:00")), "now");
  assert.equal(api.stateOf(fall, onDay(DST_FALL_BACK, "23:59")), "now",
    "the 25-hour day's last hour was already outside the event");
  assert.equal(api.stateOf(fall, onDay("2026-11-02", "00:00")), "past");
  const spring = event({ date: DST_SPRING_FORWARD, endDate: DST_SPRING_FORWARD, allDay: true });
  assert.equal(api.stateOf(spring, onDay(DST_SPRING_FORWARD, "22:00")), "now");
  assert.equal(api.stateOf(spring, onDay(DST_SPRING_FORWARD, "23:59")), "now");
  assert.equal(api.stateOf(spring, onDay("2026-03-09", "00:00")), "past");
});

await check("a multi-day event's last day is read on that day's own clock", () => {
  const { api } = live;
  // It began on 30 October, so its whole span is "now"; what the transition
  // can move is its END, on the last day.
  const ev = event({
    date: "2026-10-30", endDate: DST_FALL_BACK, allDay: false,
    time: "09:00", endTime: "10:00",
  });
  assert.equal(api.stateOf(ev, onDay(DST_FALL_BACK, "09:00")), "now");
  assert.equal(api.stateOf(ev, onDay(DST_FALL_BACK, "09:30")), "now",
    "a multi-day event was read as over an hour early on the transition day");
  assert.equal(api.stateOf(ev, onDay(DST_FALL_BACK, "09:59")), "now");
  assert.equal(api.stateOf(ev, onDay(DST_FALL_BACK, "10:00")), "past",
    "the end on the last day was shifted an hour by the transition");
});

await check("the day names over the month follow the week's first day, either setting", async () => {
  for (const [weekStart, names] of [
    ["monday", ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]],
    ["sunday", ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]],
  ]) {
    const run = await settle(runCalendar({ body: { ...READ_BODY, week_start: weekStart } }));
    run.api.state.month = { y: 2026, m: 12 };
    run.api.state.view = "month";
    run.api.open();
    const heads = run.nodes.get("cal-weekdays").children.map((n) => words(n).trim());
    assert.deepEqual(heads, names, weekStart);
    // ... and each name is the day of the column under it.
    const first = run.api.monthGrid(2026, 12)[0];
    first.forEach((iso, i) => {
      const day = new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", { weekday: "short" });
      assert.equal(heads[i], day, `${weekStart}: column ${i} is ${iso}`);
    });
  }
});

await check("Week and Day view really hide the month grid", () => {
  assert.match(PAGE, /\.cal-month\[hidden\],\.cal-week\[hidden\],\.cal-day\[hidden\]\{display:none !important;\}/);
});

await check("the three views draw their own words, and only one is open at a time", async () => {
  // FIXED dates and an explicit month, so this check does not depend on the
  // hour CI runs at (an event "90 minutes from now" lands on the next day near
  // midnight, and the views would then be a different month from its day).
  const fixed = await settle(runCalendar({
    body: {
      ...READ_BODY,
      window: { start: "2026-11-01", end: "2027-01-30" },
      events: [
        { id: "c0123456789", title: "Dentist", date: "2026-11-03", time: "09:00",
          end_date: "2026-11-03", end_time: "10:00", all_day: false, place: "",
          notes: "", remind_minutes: null, recurrence: "none",
          tz: "America/Los_Angeles", source: "local" },
        { id: "c012345678a", title: "Trip", date: "2026-11-04", time: null,
          end_date: "2026-11-06", end_time: null, all_day: true, place: "",
          notes: "", remind_minutes: null, recurrence: "weekly",
          tz: "America/Los_Angeles", source: "local" },
      ],
    },
  }));
  fixed.api.state.month = { y: 2026, m: 11 };
  fixed.api.state.selected = "2026-11-03";
  fixed.api.state.view = "month";
  fixed.api.open();
  assert.equal(fixed.nodes.get("calendar-panel").hidden, false);
  assert.equal(words(fixed.nodes.get("cal-banner")), "",
    "a healthy read still says something in the banner");
  // Month: six week rows with seven cells each, and that day's event on it.
  const grid = fixed.nodes.get("cal-grid");
  assert.equal(grid.children.length, 6);
  for (const row of grid.children) {
    const cells = row.children[row.children.length - 1];
    assert.equal(cells.children.length, 7, "a month week row does not have seven cells");
  }
  assert.match(words(grid), /Dentist/, "the month grid does not draw that day's event");
  // The multi-day event is ONE bar in the month grid, across the days it spans.
  const bars = [...words(grid).matchAll(/Trip/g)].length;
  assert.equal(bars, 1, `the spanning event drew ${bars} bars in the month grid`);
  // Week: seven columns, and the spanning event in the band above them.
  fixed.api.state.view = "week";
  fixed.api.paint(fixed.api.state.read);
  assert.equal(fixed.nodes.get("cal-week-cols").children.length, 7);
  assert.match(words(fixed.nodes.get("cal-week-band")), /Trip/,
    "the week view drew no bar for the all-day event");
  // Day: one day's list, in full.
  fixed.api.state.view = "day";
  fixed.api.state.selected = "2026-11-03";
  fixed.api.paint(fixed.api.state.read);
  assert.match(words(fixed.nodes.get("cal-day-view")), /Dentist/,
    "the day view is blank on a day with an event");
  fixed.api.state.view = "month";
});

await check("the week and day views say an empty day in words, never nothing at all", async () => {
  const run = await settle(runCalendar({
    body: { ...READ_BODY, events: [], sources: { local: { state: "on", count: 0 } } },
  }));
  run.api.open();
  run.api.state.view = "week";
  run.api.paint(run.api.state.read);
  assert.match(words(run.nodes.get("cal-week-view")), /No events this week\./);
  run.api.state.view = "day";
  run.api.state.selected = plus(-400);
  run.api.paint(run.api.state.read);
  const day = words(run.nodes.get("cal-day-view"));
  assert.match(day, /not read|Nothing on/, day);
  run.api.state.view = "month";
});

/* ── 3. the one form becomes the two commands' arguments ────────────────── */

const form = (over) => ({
  title: "Dentist", date: "2026-11-03", allDay: false,
  time: "14:30", endTime: "15:15", endDate: "2026-11-03",
  place: "High Street", notes: "Bring the form", remind: 15, repeat: "",
  ...over,
});

await check("Add sends the contract's fields, camelCase at the top (Tauri's own rule)", () => {
  assert.deepEqual(live.api.addArgs(form()), {
    title: "Dentist", date: "2026-11-03", allDay: false, time: "14:30",
    endTime: "15:15", place: "High Street", notes: "Bring the form",
    remindMinutes: 15,
  });
  const allDay = live.api.addArgs(form({ allDay: true, time: "", endTime: "" }));
  assert.equal(allDay.allDay, true);
  assert.equal("time" in allDay, false, "an all-day event sent a time of day");
  assert.equal("endTime" in allDay, false);
  // And the Rust side reads exactly those argument names.
  for (const name of ["title", "date", "time", "end_date", "end_time", "all_day",
    "place", "notes", "remind_minutes", "recurrence"]) {
    assert.match(COMMAND, new RegExp(`\\b${name}: (Option<)?(String|bool|i64)`),
      `hud_calendar_add has no ${name} argument`);
  }
});

await check("a change sends SERDE's own names, which are snake_case inside the struct", () => {
  assert.deepEqual(live.api.changeArgs(form()), {
    title: "Dentist", date: "2026-11-03", all_day: false, time: "14:30",
    end_time: "15:15", end_date: "2026-11-03", place: "High Street",
    notes: "Bring the form", remind_minutes: 15, recurrence: "",
  });
  for (const field of ["title", "date", "time", "end_date", "end_time", "all_day",
    "place", "notes", "remind_minutes", "recurrence"]) {
    assert.match(BODY, new RegExp(`pub ${field}: Option<`),
      `CalendarChange has no ${field} field`);
  }
});

await check("the act call carries one id and one of exactly two verbs", () => {
  assert.deepEqual(live.api.actArgs("c0123456789", "delete"),
    { id: "c0123456789", action: "delete" });
  const change = live.api.changeArgs(form());
  assert.deepEqual(live.api.actArgs("c0123456789", "update", change),
    { id: "c0123456789", action: "update", change });
});

await check("the repeat words are the STORE's four, not the schedule's five", () => {
  const offered = live.api.words.repeat;
  assert.deepEqual(Object.keys(offered).sort(), ["daily", "monthly", "weekly"],
    "the page offers a repeat the store would refuse with a 400");
  // The calendar's OWN select, not the Reminders one (which really does say
  // day/weekday/week/month/year and is a different feature).
  const select = PAGE.slice(PAGE.indexOf('id="cal-repeat"'),
    PAGE.indexOf("</select>", PAGE.indexOf('id="cal-repeat"')));
  for (const value of ["daily", "weekly", "monthly"]) {
    assert.match(select, new RegExp(`<option value="${value}">`), value);
  }
  for (const value of ["day", "weekday", "week", "month", "year"]) {
    assert.doesNotMatch(select, new RegExp(`<option value="${value}">`),
      `the calendar still offers the schedule's "${value}"`);
  }
  // And the Rust builder agrees with both.
  assert.match(BODY, /const RECURRENCE: \[&str; 3\] = \["daily", "weekly", "monthly"\];/);
});

await check("the page shows the store's repeat words, never the raw token", () => {
  const day = "Every day", week = "Every week", month = "Every month";
  assert.deepEqual(live.api.words.repeat, { daily: day, weekly: week, monthly: month });
});

await check("a form that cannot be saved is refused in words, before anything is sent", () => {
  assert.match(live.api.validate(form({ title: "" })), /needs a title/);
  assert.match(live.api.validate(form({ date: "2026-02-30" })), /real date/);
  assert.match(live.api.validate(form({ time: "", endTime: "" })), /start time/);
  assert.match(live.api.validate(form({ endTime: "13:00" })), /end must be after the start/);
  assert.equal(live.api.validate(form()), "");
});

/* ── 4. the read and the two writes, as the HUD must make them ──────────── */

await check("the read asks for its one window through the shell's own path", () => {
  assert.match(BLOCK, /"\/api\/calendar\?days=" \+ READ_DAYS/);
  assert.match(BLOCK, /var READ_DAYS = 90;/);
  assert.match(BLOCK, /"X-Jarvis-Client": "hud"/);
  assert.doesNotMatch(BLOCK, /method:\s*"POST"/);
  assert.doesNotMatch(BLOCK, /api\/calendar\/add|api\/calendar\/act|api\/calendar\/settings/,
    "the page calls a write route itself instead of a Rust command");
});

await check("the two writes are the shell's commands, and nothing else", () => {
  assert.match(BLOCK, /invoke\("hud_calendar_add", addArgs\(v\)\)/);
  assert.match(BLOCK, /invoke\("hud_calendar_act", actArgs\(editing, "update", changeArgs\(v\)\)\)/);
  assert.match(BLOCK, /invoke\("hud_calendar_act", actArgs\(id, "delete"\)\)/);
  for (const other of ["hud_calendar_settings", "hud_schedule_add", "hud_schedule_act"]) {
    assert.equal(BLOCK.includes(other), false, `the calendar block calls ${other}`);
  }
});

await check("the shell holds exactly those two commands, and its own read", () => {
  assert.match(LIB, /hud_calendar::hud_calendar_add,/);
  assert.match(LIB, /hud_calendar::hud_calendar_act,/);
  assert.match(BUILD_RS, /"hud_calendar_add",\s*\n\s*"hud_calendar_act",/);
  assert.equal(CAP.permissions.includes("hud-calendar"), true,
    "the HUD window is not granted the calendar's set");
  assert.match(SURFACES, /identifier = "hud-calendar"/);
  assert.match(SURFACES, /"allow-hud-calendar-add",\s*\n\s*"allow-hud-calendar-act",/);
  assert.match(PERM_ADD, /allow-hud-calendar-add/);
  assert.match(PERM_ADD, /hud_calendar_add/);
  assert.match(PERM_ACT, /allow-hud-calendar-act/);
  assert.match(PERM_ACT, /hud_calendar_act/);
  assert.doesNotMatch(COMMAND, /hud_calendar_settings/);
  assert.match(CAP.description, /The feature's own `POST \/api\/calendar\/settings` is NOT here/);
});

await check("the read is on the proxy's fixed list, with one bounded query", () => {
  // `15` with both appends in: main's `/api/self`, `/api/self/version` and
  // `/api/conversations` (2026-11-03), plus Wave B's `/api/setup` for the
  // "Personalize Atlas" banner (2026-11-03). The count is part of the line on
  // purpose: a wrong one is a compile error, not a route that quietly stops
  // being read.
  // 17 since "/api/manner" joined for "pick up where we left off" (2026-12-12).
  // 18 with "/api/browser/live" (watching a website job).
  // 20 with "/api/card-prefs" (approval cards read short, 2026-12-27).
  assert.match(PROXY, /pub const HUD_GET_PATHS: \[&str; 20\]/);
  assert.match(PROXY, /"\/api\/calendar",/);
  assert.match(PROXY, /const CALENDAR_PATH: &str = "\/api\/calendar";/);
  assert.match(PROXY, /let value = query\?\.strip_prefix\("days="\)\?;/);
  assert.match(PROXY, /if !\(1\.\.=90\)\.contains\(&days\)/);
  // The list is still what admits a route: the calendar's query is checked
  // INSIDE the list test, so a path that is not on the list never reaches a
  // query parser at all.
  const guard = PROXY.indexOf("if HUD_GET_PATHS.contains(&route) {");
  const query = PROXY.indexOf("if route == CALENDAR_PATH {");
  const after = PROXY.indexOf("return query.is_none().then(", guard);
  assert.ok(guard > 0 && query > guard && after > query,
    "the calendar's query check is not inside the allow-list's own test");
});

await check("App lock blanks the words and keeps the days, in the one redaction arm", () => {
  assert.match(LOCK, /"\/api\/calendar" => match serde_json::from_str::<serde_json::Value>\(body\) \{/);
  assert.match(LOCK, /crate::brain::calendar::redact_read\(v\)/);
  assert.match(BODY, /for key in \["title", "place", "notes"\]/);
  assert.match(BODY, /object\.insert\("hidden"\.into\(\), serde_json::Value::Bool\(true\)\);/);
});

await check("neither write raises a card, and neither has a bulk form", () => {
  assert.match(COMMAND, /Neither raises an approval card/);
  assert.match(COMMAND, /There is deliberately NO delete-all/);
  assert.match(BODY, /_ => Err\("The HUD can only delete or change one event\."\.to_string\(\)\),/);
});

/* ── 5. the Edit HUD card ───────────────────────────────────────────────── */

const card = CARD_REGISTRY.find((entry) => entry.id === "calendar");

await check("the calendar is a registry card the owner can place", () => {
  assert.ok(card, "the calendar is not in CARD_REGISTRY");
  assert.equal(card.label, "Calendar", "the label is not the owner's word");
  assert.equal(card.protected, false, "a protected card can never be hidden");
  assert.equal(card.region, "right_rail");
  assert.equal(card.col_span, 12);
  const waiting = CARD_REGISTRY.find((entry) => entry.id === "waiting");
  assert.ok(card.order < waiting.order, "the calendar is not above the waiting cards");
});

await check("Edit HUD can really move it: it is in MOVABLE_IDS and CARD_DOM", () => {
  assert.equal(MOVABLE_IDS.includes("calendar"), true,
    "the registry lists a card Edit HUD can never move");
  assert.deepEqual(CARD_DOM.calendar, ["#rail-calendar"]);
  assert.match(PAGE, /id="rail-calendar"/, "the mapped element is not on the page");
});

await check("every built-in preset carries it, and the contract mirrors them", () => {
  for (const preset of PRESETS) {
    const row = preset.cards.find((entry) => entry.id === "calendar");
    assert.ok(row, `preset ${preset.id} lost the calendar card`);
    assert.equal(row.region, "right_rail");
  }
  for (const preset of CONTRACT.presets) {
    assert.ok(preset.cards.some((entry) => entry.id === "calendar"),
      `contract preset ${preset.id} does not carry the calendar`);
  }
});

await check("an owner who already saved a layout still gets the card back", () => {
  const saved = JSON.parse(JSON.stringify(presetLayout("studio")));
  saved.cards = saved.cards.filter((entry) => entry.id !== "calendar");
  assert.equal(saved.cards.some((entry) => entry.id === "calendar"), false);
  // normalizeLayout alone keeps it absent (a closed list, by design)...
  assert.equal(normalizeLayout(saved).cards.some((entry) => entry.id === "calendar"), false);
  // ...and the editor's own repair puts it back, at its registry defaults.
  const repaired = withRegistryCards(saved);
  const row = repaired.cards.find((entry) => entry.id === "calendar");
  assert.ok(row, "a saved layout still hides the calendar from Edit HUD");
  assert.equal(row.region, "right_rail");
  assert.equal(row.visible, true);
  // It repairs only what is MISSING: a card the owner hid on purpose is still
  // in the document, and the repair must not un-hide it.
  const hidden = JSON.parse(JSON.stringify(saved));
  hidden.cards.push({ ...card, visible: false });
  const kept = withRegistryCards(hidden).cards.find((entry) => entry.id === "calendar");
  assert.equal(kept.visible, false, "the repair un-hid a card the owner hid");
});

await check("the markup home, the registry row and the editor's map name one element", () => {
  const ids = new Set([...PAGE.matchAll(/\bid="([a-z0-9-]+)"/g)].map((m) => m[1]));
  for (const selector of CARD_DOM.calendar) {
    assert.equal(ids.has(selector.replace("#", "")), true, `${selector} is not on the page`);
  }
});

/* ── 6. one page, three copies ──────────────────────────────────────────── */

await check("the HUD page is byte-identical in all three vendored copies", () => {
  const here = read(SRC, "jarvis_hud.html");
  for (const copy of [
    join(REPO, "backend", "jarvis_hud.html"),
    join(REPO, "jarvis-backend", "jarvis_hud.html"),
  ]) {
    assert.equal(read(copy), here, `${copy} has drifted from the page`);
  }
});

console.log(`\n${passed} passed, ${fails.length} failed`);
if (fails.length) {
  console.log(`failed: ${fails.join(", ")}`);
  process.exit(1);
}

