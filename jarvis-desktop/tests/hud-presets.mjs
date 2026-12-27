/**
 * The HUD's left rail: the owner's focus presets + ONE Cloud button
 * (owner request 2026-10-21, replacing the "BRAIN IN USE" lane boxes).
 *
 *   node tests/hud-presets.mjs
 *
 * WHAT IS PROVEN, in the real page (jarvis_hud.html) with the PC stubbed:
 *
 *   - the rail lists the PC's presets in the contract's order/titles
 *     (`backend/fixtures/work_presets.json`, generated from jarvis_presets.py),
 *     and marks the one `chosen_preset` names - never one before that;
 *   - a click posts /api/work/apply ONCE with {"preset": "<id>"} - the same
 *     route and body the bar's "Use this preset" sends - and after the PC
 *     answers the list is refetched and the highlight follows the contract;
 *   - a SUCCESSFUL apply re-renders the page's lanes without throwing (P1-3 of
 *     the 2026-10-27 HUD audit: the three old lane modes are gone, but
 *     renderLanes() is still called from the apply and #lanes must stay);
 *   - every preset the contract calls `heavy_mode` IS a button since
 *     2026-11-02 (the PC's pooled three-card lane runs it), with its cost said
 *     underneath; it used to be drawn as words and refused by the stub
 *     (contract audit F1, the old stub pinned a fiction);
 *   - the model chip reads the model IN USE: the chosen focus preset's own
 *     model at boot, not the PC's default (the owner's field report of
 *     2026-11-08, when the chip said qwen3.5:9b while Current Models said the
 *     Coding preset's qwen3-coder was answering), while the panel still names
 *     the default only as the default;
 *   - the top-right model name is the door to the Current Models panel, and
 *     Ambient's pill is a second door to the same panel (HUD audit P1-1/P1-2);
 *   - the panel says plainly when the PC has nothing loaded or did not answer,
 *     and opening it reads exactly /api/models, /api/status and /api/presets -
 *     no POST, no card, no model switch;
 *   - the Cloud section: the row sits after them, opens a provider
 *     submenu (no POST), picking a ready provider posts ONE apply with the
 *     provider id, a provider with no key is words and its PC command and posts
 *     nothing, and the mark comes from the refetched `cloud.provider`;
 *   - Cloud help (the one choice, its rows, where code goes) is drawn from the
 *     PC's `GET /api/cloud/kinds`, never from the click; each change posts ONE
 *     field, a refused card leaves the old choice after the refetch, and the
 *     rest of the menu stays usable;
 *   - #lanes still exists and the three vendored copies of the page stay
 *     byte-identical.
 *   - the card decision really flows: while the apply waits, the PC's card
 *     appears in #approvals and Approve posts /api/approve, then the rail
 *     marks the applied preset;
 *   - the NEXT chat body is an ordinary routed turn: auto:true and no lane
 *     override (bar/phone send the same; the applied preset lives on the PC,
 *     which is why /api/presets' own chosen_preset/active_lane is the record) -
 *     and it carries `cloud_yes` ONLY while the PC's escalate switch is on;
 *   - Cloud routes the next message through the lane mechanism the rail
 *     always had: the next chat body carries lane:"jarvis-escalate",
 *     auto:false, and the button is marked active - only while
 *     /api/status says proxy:true;
 *   - with proxy:false, Cloud says plainly that the cloud lane is down, marks
 *     nothing, and the next chat body stays an ordinary local turn;
 *   - a PC without the presets route gets plain words, not invented presets.
 *
 * NOT here: the real desktop window and WebView2 painting (a rebuild+install
 * is needed after merge), and what the PC does with the card itself - that is
 * backend/jarvis_presets.py and its own suites.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

import { launch } from "./uikit.mjs";

const HERE = fileURLToPath(new URL(".", import.meta.url));
const SRC = join(HERE, "..", "src");
const FIXTURE = JSON.parse(
  readFileSync(join(HERE, "..", "..", "backend", "fixtures", "work_presets.json"), "utf8"));
// The ONE lane name the PC keeps (2026-10-27): escalate / critic / bulk are no
// longer modes, and only jarvis-escalate still exists for the Cloud button.
const CLOUD_LANES = ["jarvis-escalate"];
const CLOUD_HELP = JSON.parse(
  readFileSync(join(HERE, "fixtures", "cloud-help-cases.json"), "utf8")).cases;
const PERSONALITIES = JSON.parse(
  readFileSync(join(HERE, "..", "..", "contract", "personalities.json"), "utf8"));

let PASSED = 0, FAILED = 0;
async function check(name, fn) {
  try {
    await fn();
    PASSED += 1;
    console.log("ok   " + name);
  } catch (e) {
    FAILED += 1;
    console.log("FAIL " + name + "\n     " + (e && e.message ? e.message : e));
  }
}

const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css",
  ".json": "application/json", ".woff2": "font/woff2", ".woff": "font/woff" };
const ORIGIN = "http://127.0.0.1:4719";

function fixturePayload(chosen = null, noSpeed = false) {
  const presets = JSON.parse(JSON.stringify(FIXTURE.presets));
  // The "not measured" control: a PC that carries no dated speed for any row.
  // The lists must say so rather than inventing a number.
  if (noSpeed) {
    for (const preset of presets) {
      if (preset.measured && typeof preset.measured === "object") {
        delete preset.measured.tok_s;
        delete preset.measured.tok_s_on;
        delete preset.measured.tok_s_note;
      }
    }
  }
  const chosenPreset = chosen ? presets.find((p) => p.id === chosen) || null : null;
  return {
    found: `${presets.length} focus presets`,
    presets,
    chosen: chosen,
    chosen_preset: chosen,
    chosen_model: chosenPreset ? chosenPreset.model : null,
    active_lane: { key: chosenPreset ? chosenPreset.lane.key : null, base_url: "" },
    lane: chosenPreset
      ? { key: chosenPreset.lane.key, card: chosenPreset.lane.card, words: chosenPreset.lane.words,
          label: chosenPreset.lane.card + " · " + chosenPreset.lane.words, ready: true, why: "" }
      : { key: null, card: "", words: "", label: "", ready: false, why: "no preset has been applied on this PC yet" },
    lane_status: { ready: !!chosenPreset },
    apply_path: "/api/work/apply",
    switch_path: "/api/models/switch",
    auto: false,
    // The Cloud section (2026-10-27): the shape the server is adding - one
    // chosen provider, the services it has keys for, and the PC's own
    // escalate switch. Two rows: one ready and one with no key, so the menu's
    // "not a button" rule is proved against a real answer.
    cloud: {
      provider: "",
      providers: [
        { id: "deepseek_api", short: "deepseek", name: "DeepSeek (API)",
          company: "DeepSeek", host: "api.deepseek.com", model: "deepseek-flash",
          key_saved: true, ready: true, why: "", chosen: false,
          money: { company: "DeepSeek", limit: "$10.00", left: "$9.10", spent: "$0.90",
            until: "2026-11-01", reached: false },
          key_line: "py -3 jarvis_chatbot_api.py key deepseek",
          key_where: "https://platform.deepseek.com/api_keys" },
        { id: "groq_api", short: "groq", name: "Groq (API)",
          company: "Groq", host: "api.groq.com", model: "llama-3.3-70b",
          key_saved: false, ready: false, why: "no key is saved on this PC", chosen: false,
          money: null, key_line: "py -3 jarvis_chatbot_api.py key groq",
          key_where: "https://console.groq.com/keys" },
      ],
      escalate: { on: false, why: "" },
    },
  };
}

/**
 * The PC's own manner answer (GET /api/manner), in the shape the HUD reads:
 * the ten personalities from the contract, the current one, and the owner's
 * own list. No card is involved anywhere in this stub - that is the point of
 * the personality half.
 */
function mannerPayload(current = PERSONALITIES.default, mine = []) {
  return {
    available: true,
    personality: current,
    personalities: [
      ...PERSONALITIES.personalities.map((p) => ({
        id: p.id, title: p.title, description: p.description, builtin: true,
      })),
      // The PC's own list already carries the saved ones too, marked
      // `builtin: false` (`jarvis_manner.py` `all_personalities`) - the menu
      // must split them out on that flag, not draw them twice.
      ...mine.map((row) => ({
        id: row.id, title: row.name, description: row.line || "", builtin: false,
      })),
    ],
    user_personalities: mine,
    custom_personalities: mine,
  };
}

/**
 * The page, served as Tauri serves it (same-origin static files), with the PC
 * stubbed. Everything the page asks for is answered on this origin, so the
 * page's own JARVIS.url() base is "" - the same same-origin shape the plain
 * browser fallback uses.
 */
async function openHud(browser, options = {}) {
  const state = {
    proxy: options.proxy !== false,
    payload: fixturePayload(options.chosen || null, options.noSpeed === true),
    presetsAvailable: options.presetsAvailable !== false,
    manner: mannerPayload(options.personality || PERSONALITIES.default,
      options.userPersonalities || []),
    mannerAvailable: options.mannerAvailable !== false,
    mannerBody: null,
    mannerPosts: [],
    applyMode: options.applyMode || "ok",       // ok | hold | refuse
    applyBody: null,
    applyPosts: [],
    applyWait: null,                            // resolves when hold is released
    // The PC's own escalate switch (2026-10-27): its mode is how the synthetic
    // PC answers, never what the page may assume.
    escalateMode: options.escalateMode || "ok", // ok | refuse | waiting
    escalatePosts: [],
    // Cloud help (2026-12-27): the PC's REAL `/api/cloud/kinds` answer, written
    // by backend/test_cloud_help.py, and how the synthetic PC answers a change.
    cloud: structuredClone(CLOUD_HELP.off),
    cloudMode: options.cloudMode || "ok",       // ok | refuse
    cloudPosts: [],
    never: ["Priya"],                           // the never-send list (2026-12-27)
    neverPosts: [],
    pending: [],
    decisions: [],
    chats: [],
    lane: options.lane || "auto",
    // The Current Models panel's three reads (2026-10-26). `/api/models` is
    // answered like the real backend's body: `current`/`previous` plus the
    // `offload` block gpu-offload.patch puts on it. `reads` records every
    // /api/ request, so a test can prove the panel added no route and no write.
    models: options.models || {
      current: "qwen3.5:9b",
      previous: "qwen2.5:14b",
      installed: ["qwen3.5:9b"],
      offload: {
        available: true,
        status: "gpu",
        models: [{ name: "qwen3.5:9b", size_mb: 6100, vram_mb: 5900, on_gpu_percent: 97 }],
      },
    },
    modelsAvailable: options.modelsAvailable !== false,
    modelsEmpty: options.modelsEmpty === true,
    reads: [],
  };
  if (options.noCloud) delete state.payload.cloud;
  const problems = [];
  const page = await browser.newPage({ viewport: options.viewport || { width: 1280, height: 820 } });
  page.on("pageerror", (e) => problems.push(String(e)));
  page.on("console", (m) => {
    if (m.type() === "error" && /Content Security Policy|Refused to/.test(m.text())) problems.push(m.text());
  });
  const cors = { "Access-Control-Allow-Origin": ORIGIN, "Access-Control-Allow-Headers": "*",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS" };
  const json = (route, status, body, extra = {}) =>
    route.fulfill({ status, headers: { ...cors, "Content-Type": "application/json", ...extra },
      body: JSON.stringify(body) });
  const file = (route, url) => {
    const path = join(SRC, decodeURIComponent(url.pathname));
    if (!path.startsWith(SRC)) return route.fulfill({ status: 404, body: "" });
    try {
      const body = readFileSync(path);
      return route.fulfill({ status: 200, headers: { "Content-Type": TYPES[path.slice(path.lastIndexOf("."))] || "application/octet-stream" }, body });
    } catch (e) {
      return route.fulfill({ status: 404, body: "" });
    }
  };
  await page.route("**/*", async (route) => {
    const req = route.request();
    const url = new URL(req.url());
    if (url.origin !== ORIGIN) return route.abort();
    if (req.method() === "OPTIONS") return route.fulfill({ status: 204, headers: cors });
    if (url.pathname === "/jarvis_hud.html" || url.pathname === "/") return file(route, { pathname: "/jarvis_hud.html" });
    if (url.pathname.startsWith("/api/")) {
      state.reads.push({ method: req.method(), path: url.pathname });
      if (url.pathname === "/api/models") {
        if (!state.modelsAvailable) return json(route, 404, { error: "not found" });
        const offload = state.modelsEmpty
          ? { available: true, status: "idle", models: [] }
          : state.models.offload;
        return json(route, 200, { ...state.models, offload });
      }
      if (url.pathname === "/api/status") {
        return json(route, 200, { ollama: true, proxy: state.proxy, lanes: CLOUD_LANES,
          default_model: "qwen3.5:9b", tools: 12, budget: null });
      }
      if (url.pathname === "/api/pending") {
        return json(route, 200, { available: true, pending: state.pending, history: [] });
      }
      if (url.pathname === "/api/presets" || url.pathname === "/api/work") {
        if (!state.presetsAvailable) return json(route, 404, { error: "not found" });
        return json(route, 200, state.payload);
      }
      if (url.pathname === "/api/manner") {
        if (!state.mannerAvailable) return json(route, 404, { error: "not found" });
        if (req.method() === "POST") {
          state.mannerBody = JSON.parse(req.postData() || "{}");
          state.mannerPosts.push(state.mannerBody);
          const all = state.manner.personalities.concat(state.manner.user_personalities);
          const row = all.find((p) => p.id === state.mannerBody.personality);
          if (!row) return json(route, 409, { ok: false, error: "I do not know that personality." });
          state.manner.personality = row.id;
          // The PC's own switch_ack, as jarvis_manner.py returns it in `said`.
          return json(route, 200, { ok: true, said: `Switched to ${row.title}.`,
            ...state.manner });
        }
        return json(route, 200, state.manner);
      }
      if (url.pathname === "/api/work/apply" && req.method() === "POST") {
        state.applyBody = JSON.parse(req.postData() || "{}");
        state.applyPosts.push(state.applyBody);
        const chosen = state.applyBody.preset;
        if (chosen === "cloud") {
          // The server's own refusal shape: a provider is required, and a
          // service with no key cannot be chosen.
          const provider = (state.payload.cloud.providers || [])
            .find((row) => row.id === state.applyBody.provider);
          if (!provider) {
            return json(route, 400, { ok: false, changed: false,
              error: "Name one of the API services this PC has: deepseek_api, groq_api." });
          }
          if (!provider.key_saved) {
            return json(route, 409, { ok: false, changed: false,
              error: "no key is saved on this PC for Groq (API); nothing was changed." });
          }
          state.payload.cloud.provider = provider.id;
          return json(route, 200, { ok: true, changed: true, preset: { id: "cloud" } });
        }
        if (state.applyMode === "refuse") {
          return json(route, 409, { ok: false, changed: false,
            error: "the Coding preset is being prepared; nothing was changed" });
        }
        // The heavy preset is applied like any other since 2026-11-02 (the
        // PC's pooled both-card lane runs it). The stub used to answer 409 for
        // `coding`, which is what pinned the old dead-button behaviour; there
        // is no such refusal any more, and inventing one would pin a fiction.
        if (state.applyMode === "hold") {
          // The PC raises its ONE card and the POST waits for the owner. The
          // page's 30 s poll (and apprPoll on the event) paints it; the test
          // clicks Approve, which posts /api/approve - then this resolves.
          state.pending = [{ id: 42, action: "switch_model", raised: { text: "Switch the model for Coding?" },
            source: "the HUD", reversible: "yes", reach: "local",
            // The change itself, in the gate's `switch_model` shape - a card
            // with no readable detail draws Refresh instead of Approve since
            // 2026-11-18, and this check is about the preset flow reaching
            // /api/approve.
            detail: { from: "qwen3.5:9b", to: "qwen3.5:35b", why: "the Coding preset" } }];
          await new Promise((resolve) => { state.applyWait = resolve; });
          state.pending = [];
        }
        state.payload = { ...state.payload, ...fixturePayload(chosen) };
        return json(route, 200, { ok: true, changed: true, preset: state.payload.presets.find((p) => p.id === chosen),
          lane: state.payload.lane, base_url: "http://127.0.0.1:11436",
          model: state.payload.chosen_model, previous_preset: null });
      }
      if (url.pathname === "/api/work/cloud-escalate" && req.method() === "POST") {
        // The PC's own escalate switch (2026-10-27): ONE boolean.
        const body = JSON.parse(req.postData() || "{}");
        state.escalatePosts.push(body);
        if (state.escalateMode === "refuse") {
          return json(route, 409, { ok: false, changed: false,
            error: "the approval card was refused; nothing was changed." });
        }
        if (state.escalateMode === "waiting") {
          // The card is still open on the PC: nothing written yet.
          return json(route, 200, { ok: false, waiting: true,
            said: "The PC is waiting for you to answer its card." });
        }
        state.payload.cloud.escalate.on = body.on === true;
        return json(route, 200, { ok: true, changed: true, on: body.on === true,
          said: body.on === true ? "Escalating when the work is complex is on." : "Escalating is off." });
      }
      if (url.pathname === "/api/cloud/never-send" && req.method() === "GET") {
        return json(route, 200, { ok: true, words: state.never, readable: true });
      }
      if (url.pathname === "/api/cloud/never-send" && req.method() === "POST") {
        const body = JSON.parse(req.postData() || "{}");
        state.neverPosts.push(body);
        if (body.add) state.never = [...state.never, ...body.add];
        return json(route, 200, { ok: true, changed: Boolean(body.add) });
      }
      if (url.pathname === "/api/cloud/kinds" && req.method() === "GET") {
        return json(route, 200, state.cloud);
      }
      if (url.pathname === "/api/cloud/kinds" && req.method() === "POST") {
        const body = JSON.parse(req.postData() || "{}");
        state.cloudPosts.push(body);
        if (state.cloudMode === "refuse") {
          return json(route, 200, { ok: false, changed: false, card: true,
            message: "Not changed.", state: state.cloud });
        }
        const help = state.cloud.help;
        if (body.kind === "cloud_help") help.mode = body.level;
        for (const row of help.rows) {
          if (row.id === body.kind && body.level) row.level = body.level;
        }
        if (body.route) help.code_route = body.route;
        return json(route, 200, { ok: true, changed: true,
          message: "Cloud help saved.", state: state.cloud });
      }
      if ((url.pathname === "/api/approve" || url.pathname === "/api/deny") && req.method() === "POST") {
        state.decisions.push({ path: url.pathname, body: JSON.parse(req.postData() || "{}") });
        if (state.applyWait) { const done = state.applyWait; state.applyWait = null; done(); }
        return json(route, 200, { ok: true });
      }
      if (url.pathname === "/api/chat" && req.method() === "POST") {
        state.chats.push(JSON.parse(req.postData() || "{}"));
        return route.fulfill({ status: 200,
          headers: { ...cors, "Content-Type": "text/event-stream",
            "X-Jarvis-Route": JSON.stringify({ lane: state.lane, where: "local" }),
            "Access-Control-Expose-Headers": "X-Jarvis-Route" },
          body: 'data: {"choices":[{"delta":{"content":"ok"}}]}\n\ndata: [DONE]\n\n' });
      }
      return json(route, 404, { error: "not in this test" });
    }
    return file(route, url);
  });
  await page.goto(`${ORIGIN}/jarvis_hud.html`);
  await page.waitForTimeout(900);
  return { page, state, problems };
}

async function presetRows(page) {
  return page.evaluate(() =>
    [...document.querySelectorAll("#presets .preset")].map((b) => ({
      id: b.dataset.preset,
      title: b.querySelector(".preset-name").textContent,
      model: b.querySelector(".preset-model").textContent,
      // The dated speed drawn IN the collapsed row (owner's request, 2026-11-17).
      speed: (b.querySelector(".preset-speed") || {}).textContent || "",
      titleWords: b.title,
      pressed: b.getAttribute("aria-pressed"),
    })));
}

/**
 * The cockpit layout is REALLY two columns since Wave 16 (Gemini ruling Q1):
 * the left rail is an off-canvas drawer, opened by the page's own
 * [☰ Controls] button and closed by Escape. This page's default layout is
 * cockpit, so a click on a control inside #rail-left lands on an element that
 * is off the glass and Playwright refuses it with "element is outside of the
 * viewport". Open the drawer first, exactly as a person reaches the rail - the
 * same two-line `neededDrawer` shape tests/hud.mjs uses for its drawer shells.
 * Returns true when it had to open it.
 */
async function openRail(page) {
  const opened = await page.evaluate(() => {
    const rail = document.getElementById("rail-left");
    if (!rail) return false;
    const r = rail.getBoundingClientRect();
    if (r.width > 1 && r.left >= -1) return false;   // a layout that keeps it on screen
    const toggle = document.getElementById("left-toggle");
    if (!toggle) return false;
    toggle.click();
    return true;
  });
  if (opened) await page.waitForTimeout(350);
  return opened;
}

/** Put the drawer away again, so it cannot sit over a control in the stage. */
async function closeRail(page) {
  await page.evaluate(() => {
    const rail = document.getElementById("rail-left");
    if (rail) rail.classList.remove("open");
  });
  await page.waitForTimeout(200);
}

async function sendChat(page, text = "hello there") {
  await page.evaluate((t) => {
    document.getElementById("input").value = t;
    window.send();
  }, text);
  await page.waitForTimeout(700);
}

const browser = await launch();

await check("the rail lists the PC's presets in the contract's order, titles and models", async () => {
  const { page, problems } = await openHud(browser);
  const rows = await presetRows(page);
  await page.close();
  assert.equal(rows.length, FIXTURE.presets.length,
    `the rail's row count drifted from the contract (got ${rows.length}, the fixture has ${FIXTURE.presets.length})`);
  assert.deepEqual(rows.map((r) => r.id), FIXTURE.presets.map((p) => p.id), "preset order drifted from the PC's contract");
  assert.deepEqual(rows.map((r) => r.title), FIXTURE.presets.map((p) => p.title), "preset titles drifted");
  // A heavy preset's model cannot live on one card, so the rail's model line
  // is the PC's own "needs all three cards" instead of a model it can never
  // load there (contract audit F1). Heavy presets have been real choices since
  // 2026-11-02; which ones they are comes from the contract, never a list here.
  assert.deepEqual(rows.map((r) => r.model),
    FIXTURE.presets.map((p) => (p.heavy_mode === true ? "needs all three cards" : p.model)),
    "models drifted");
  // The owner's one ask (2026-11-17): every preset's measured tokens a second
  // is IN the collapsed row, drawn from the PC's own dated figure - no press,
  // no expand and no hover, and never a number the PC did not send.
  assert.deepEqual(rows.map((r) => r.speed),
    FIXTURE.presets.map((p) => `${p.measured.tok_s} tok/s`),
    "the dated speed is not in every rail row");
  // ... and the note is the detail behind it, in the row's tooltip. Each row
  // says the date ITS OWN figure was measured on - the 2026-11-17 live run for
  // most rows, and 2026-11-18 for Pictures & Screens, which was re-measured
  // when its model changed. A fixed date here would be a list the contract does
  // not keep, exactly what this suite exists to catch.
  for (const [i, p] of FIXTURE.presets.entries()) {
    assert.match(rows[i].titleWords, new RegExp(`Measured ${p.measured.tok_s_on}`),
      `the note is not in ${p.id}'s tooltip: ${rows[i].titleWords}`);
  }
  assert.deepEqual(problems, []);
});

await check("a preset the PC did not measure says not measured, in both lists", async () => {
  const { page, problems } = await openHud(browser, { noSpeed: true });
  const rows = await presetRows(page);
  await openPresetMenu(page);
  const menu = await menuReport(page);
  await page.close();
  assert.deepEqual(rows.map((r) => r.speed), FIXTURE.presets.map(() => "not measured"),
    "a rail row without a measurement did not say so");
  assert.deepEqual(menu.model.map((r) => r.text),
    FIXTURE.presets.map((p) => `${p.title} - not measured`),
    "a menu row without a measurement did not say so");
  assert.deepEqual(problems, []);
});

await check("no preset is marked chosen until the PC's contract says so", async () => {
  const { page, problems } = await openHud(browser);   // chosen: null
  const rows = await presetRows(page);
  const words = await page.evaluate(() => document.getElementById("preset-words").textContent);
  await page.close();
  assert.ok(rows.every((r) => r.pressed === "false"), "a preset was marked before the PC named it");
  assert.match(words, /No preset chosen yet/, words);
  assert.deepEqual(problems, []);
});

await check("the chosen preset is the highlighted one, with its model on the status line", async () => {
  const { page, problems } = await openHud(browser, { chosen: "coding" });
  const rows = await presetRows(page);
  const words = await page.evaluate(() => document.getElementById("preset-words").textContent);
  await page.close();
  assert.deepEqual(rows.filter((r) => r.pressed === "true").map((r) => r.id), ["coding"], "the chosen preset is not the pressed one");
  assert.match(words, /Chosen: Coding/, words);
  assert.deepEqual(problems, []);
});

await check("the model chip reads the chosen preset's model at boot, never the PC's default", async () => {
  // THE OWNER'S FIELD BUG (2026-11-08, ~19:05 PT): the chip read qwen3.5:9b
  // while its own Current Models panel said the Coding preset's
  // qwen3-coder-30b-a3b-ud-q3-k-xl was answering. The page now paints the chip
  // from the model in use - the chosen preset's own model - once the chosen
  // preset's read lands. /api/status below still says the default is qwen3.5:9b.
  const coding = FIXTURE.presets.find((p) => p.id === "coding");
  // Coding moved to Gemma 4 26B on 2026-12-21; the bug's shape is unchanged.
  assert.equal(coding.model, "gemma4:26b-a4b-it-qat",
    "the fixture's Coding model changed");
  const statusModel = "qwen3.5:9b";
  assert.notEqual(coding.model, statusModel, "the fixture no longer distinguishes the two models");
  const { page, problems } = await openHud(browser, { chosen: "coding" });
  const chip = await page.evaluate(async (want) => {
    for (let i = 0; i < 30; i += 1) {
      const text = document.getElementById("chip-model").textContent;
      if (text === want) return text;
      await new Promise((resolve) => setTimeout(resolve, 100));
    }
    return document.getElementById("chip-model").textContent;
  }, coding.model);
  await page.close();
  assert.equal(chip, coding.model, `the chip shows ${chip}, not the chosen preset's model`);
  assert.notEqual(chip, statusModel, "the chip still shows the PC's default model");
  assert.deepEqual(problems, []);
  // With NO preset chosen the chip falls back to the PC's default model - the
  // same one /api/status sends.
  const plain = await openHud(browser);
  await plain.page.waitForTimeout(800);
  const defaultChip = await plain.page.evaluate(() => document.getElementById("chip-model").textContent);
  await plain.page.close();
  assert.equal(defaultChip, statusModel,
    `with no preset chosen the chip reads ${defaultChip}, not the PC's default`);
  assert.deepEqual(plain.problems, []);
});

await check("a click posts /api/work/apply once with the right preset id, then marks the PC's answer", async () => {
  const { page, state, problems } = await openHud(browser);
  await openRail(page);
  await page.click('#presets .preset[data-preset="general"]');
  await page.waitForTimeout(700);
  const rows = await presetRows(page);
  const words = await page.evaluate(() => document.getElementById("preset-words").textContent);
  await page.close();
  assert.equal(state.applyBody && state.applyBody.preset, "general", "the apply body did not name the clicked preset");
  assert.deepEqual(rows.filter((r) => r.pressed === "true").map((r) => r.id), ["general"], "the rail did not mark the preset the PC now names chosen");
  assert.match(words, /Now using General/, words);
  assert.deepEqual(problems, []);
});

await check("Coding is drawn AND can be applied: the PC's pooled both-card lane runs it", async () => {
  // 2026-11-02: the pooled both-card lane exists, so the PC no longer answers
  // 409 for `coding` and the rail must offer the click. The button still says
  // what choosing it costs, and the stub applies it like any other preset.
  const { page, state, problems } = await openHud(browser);
  const coding = await page.evaluate(() => {
    const b = document.querySelector('#presets .preset[data-preset="coding"]');
    return { disabled: b.disabled, title: b.title, label: b.getAttribute("aria-label"),
      model: b.querySelector(".preset-model").textContent };
  });
  await openRail(page);
  await page.click('#presets .preset[data-preset="coding"]');
  await page.waitForTimeout(700);
  const rows = await presetRows(page);
  await page.close();
  assert.equal(coding.disabled, false, "Coding is still not a live apply button");
  assert.match(coding.title, /all three cards at once as one pooled lane/,
    `Coding does not say what it costs: ${coding.title}`);
  assert.match(coding.title, /paused/,
    `Coding does not say the other models pause: ${coding.title}`);
  assert.doesNotMatch(coding.title, /refuses|cannot be used/,
    `Coding still says it cannot be used: ${coding.title}`);
  assert.match(coding.model, /needs all three cards/, "Coding no longer says it needs all three cards");
  assert.equal(state.applyBody && state.applyBody.preset, "coding",
    "the click did not reach POST /api/work/apply");
  assert.deepEqual(rows.filter((r) => r.pressed === "true").map((r) => r.id), ["coding"],
    "the rail did not follow the PC's answer");
  assert.deepEqual(problems, []);
});

await check("the PC's card really flows: it paints in #approvals, Approve decides, and the rail follows", async () => {
  const { page, state, problems } = await openHud(browser, { applyMode: "hold" });
  // H4 (2026-10-22): the safety rail holds Approve until the shell has said the
  // link is live (an unknown link is not offered an Approve). This harness serves
  // the page without the bootstrap, so push the same verdict the bootstrap sends
  // before touching the card - the behaviour under test is the preset flow, not
  // the boot hold.
  await page.evaluate(() => window.dispatchEvent(new CustomEvent("jarvis-link-status", {
    detail: { up: true, words: "linked", short: "linked", tone: "ok" },
  })));
  await page.waitForTimeout(150);
  await openRail(page);
  await page.click('#presets .preset[data-preset="general"]');
  // The rail is a drawer in this layout: put it away so it cannot sit over the
  // Approve button the card paints in #approvals.
  await closeRail(page);
  // The apply POST is waiting on the PC's ONE change_own_config card. The page
  // paints cards from #approvals on the shell's `approval` event (and on its
  // 30 s beat) - with no shell in this harness, call the same poll the event
  // calls, exactly as the real page does when the card is raised.
  await page.waitForFunction(() => typeof window.apprPoll === "function");
  await page.evaluate(() => window.apprPoll());
  await page.waitForSelector("#approvals .appr", { timeout: 5000 });
  const card = await page.evaluate(() => {
    const el = document.querySelector("#approvals .appr");
    return { shown: getComputedStyle(document.getElementById("approvals")).display !== "none",
      text: el ? el.textContent : "" };
  });
  await page.click("#approvals .appr .yes");
  await page.waitForTimeout(900);
  const rows = await presetRows(page);
  await page.close();
  assert.equal(card.shown, true, "the approval queue stayed hidden while a card waited");
  assert.match(card.text, /Switch the model/, "the card's own words did not reach the queue");
  assert.deepEqual(state.decisions.map((d) => d.path), ["/api/approve"], "Approve did not post /api/approve");
  assert.deepEqual(rows.filter((r) => r.pressed === "true").map((r) => r.id), ["general"],
    "the rail did not mark the preset after the card was approved");
  assert.deepEqual(problems, []);
});

await check("the NEXT chat body is an ordinary routed turn (auto, no lane override), like the bar and phone", async () => {
  const { page, state, problems } = await openHud(browser);
  await openRail(page);
  await page.click('#presets .preset[data-preset="general"]');
  await page.waitForTimeout(700);
  await sendChat(page, "what is this preset doing");
  const body = state.chats[state.chats.length - 1] || {};
  await page.close();
  assert.equal(state.applyBody && state.applyBody.preset, "general", "the apply never happened");
  assert.equal(body.auto, true, "the next turn is not a routed turn (auto:true)");
  assert.equal(body.lane, null, "the page kept its own lane override after applying a preset - it would override the PC's active lane");
  assert.equal(body.device, "hud");
  assert.equal(body.stream, true);
  assert.equal(body.cloud_yes, undefined,
    "the page sent a cloud yes while the PC's escalate switch is off");
  assert.deepEqual(problems, []);
});

await check("Cloud routes the next message through the cloud lane, and the body carries it", async () => {
  const { page, state, problems } = await openHud(browser, { proxy: true });
  await openRail(page);
  await page.click("#preset-cloud");
  await page.waitForTimeout(300);
  const cloud = await page.evaluate(() => ({
    pressed: document.getElementById("preset-cloud").getAttribute("aria-pressed"),
    down: document.getElementById("preset-cloud").classList.contains("down"),
    words: document.getElementById("preset-words").textContent,
    chip: document.getElementById("chip-model").textContent,
  }));
  await closeRail(page);
  await sendChat(page, "escalate this one");
  const body = state.chats[state.chats.length - 1] || {};
  await page.close();
  assert.equal(cloud.pressed, "true", "Cloud did not mark itself active while the proxy is up");
  assert.equal(cloud.down, false, "Cloud is drawn as down while the proxy is up");
  assert.match(cloud.words, /next message goes to the cloud/i, cloud.words);
  assert.match(cloud.chip, /^cloud/, cloud.chip);
  assert.equal(body.lane, "jarvis-escalate", "the next chat body does not carry the cloud lane");
  assert.equal(body.auto, false, "a routed cloud turn must not be auto");
  assert.deepEqual(problems, []);
});

await check("Cloud with the proxy DOWN says so plainly, marks nothing, and switches nothing", async () => {
  const { page, state, problems } = await openHud(browser, { proxy: false });
  await openRail(page);
  await page.click("#preset-cloud");
  await page.waitForTimeout(300);
  const cloud = await page.evaluate(() => ({
    pressed: document.getElementById("preset-cloud").getAttribute("aria-pressed"),
    down: document.getElementById("preset-cloud").classList.contains("down"),
    title: document.getElementById("preset-cloud").title,
    words: document.getElementById("preset-words").textContent,
  }));
  await closeRail(page);
  await sendChat(page, "still local");
  const body = state.chats[state.chats.length - 1] || {};
  await page.close();
  assert.equal(cloud.pressed, "false", "Cloud marked itself active while the proxy is down");
  assert.equal(cloud.down, true, "Cloud does not show the down state");
  assert.match(cloud.title, /down/i, cloud.title);
  assert.match(cloud.words, /cloud lane is down/i, cloud.words);
  assert.equal(body.auto, true, "the down Cloud button changed the routing");
  assert.equal(body.lane, null, "the down Cloud button sent a lane");
  assert.deepEqual(problems, []);
});

await check("a PC without the presets route gets plain words, not invented presets", async () => {
  const { page, problems } = await openHud(browser, { presetsAvailable: false });
  const rail = await page.evaluate(() => ({
    presets: document.querySelectorAll("#presets .preset").length,
    words: document.getElementById("preset-words").textContent,
  }));
  await page.close();
  assert.equal(rail.presets, 0, "invented preset buttons appeared without the PC's contract");
  assert.match(rail.words, /did not list its focus presets/i, rail.words);
  assert.deepEqual(problems, []);
});

/* ── The Current Models panel, opened by the model name itself (2026-10-27) ── */

/** Put the HUD in the Studio shell the way the shell's own event does. */
async function useStudio(page) {
  await page.evaluate(() => {
    window.dispatchEvent(new CustomEvent("jarvis:hud-shell", {
      detail: { shell_template: "split-stage", density: "comfortable", default_stage_tab: "galaxy" },
    }));
  });
  await page.waitForFunction(() =>
    document.body.getAttribute("data-hud-shell") === "split-stage", null, { timeout: 5000 });
  await page.waitForTimeout(150);
}

async function useAmbient(page) {
  await page.evaluate(() => {
    window.dispatchEvent(new CustomEvent("jarvis:hud-shell", {
      detail: { shell_template: "center-core", density: "comfortable", default_stage_tab: "talk" },
    }));
  });
  await page.waitForFunction(() =>
    document.body.getAttribute("data-hud-shell") === "center-core", null, { timeout: 5000 });
  await page.waitForTimeout(150);
}

async function openCurrentModels(page, door = "chip-model-door") {
  await page.click(`#${door}`);
  await page.waitForSelector("#current-models-panel:not([hidden])", { timeout: 5000 });
  await page.waitForTimeout(600);          // the three reads land, then the panel re-renders
}

async function modelsReport(page, door = "chip-model-door") {
  return page.evaluate((doorId) => {
    const box = document.getElementById("current-models-panel");
    const groups = [...box.querySelectorAll(".hud-presets-group")].map((group) => ({
      head: (group.querySelector(".hud-presets-head") || {}).textContent || "",
      lines: [...group.querySelectorAll(".hud-models-fact, .hud-presets-empty")]
        .map((p) => p.textContent),
      routes: [...group.querySelectorAll(".hud-models-route")].map((b) => ({
        lane: b.dataset.lane, pressed: b.getAttribute("aria-pressed"),
      })),
    }));
    const group = (head) => groups.find((g) => g.head === head) || { lines: [], routes: [] };
    return {
      title: (box.querySelector(".hud-presets-title") || {}).textContent || "",
      aria: box.getAttribute("aria-label"),
      heads: groups.map((g) => g.head),
      answering: group("Answering now").lines,
      loaded: group("Loaded right now").lines,
      focus: group("Chosen focus preset").lines,
      routes: group("Route the next message").routes,
      routesWords: group("Route the next message").lines,
      doorExpanded: document.getElementById(doorId).getAttribute("aria-expanded"),
    };
  }, door);
}

await check("the top-right model name IS the door, and it opens the PC's own model facts", async () => {
  const { page, state, problems } = await openHud(browser, { chosen: "general" });
  const door = await page.evaluate(() => {
    const b = document.getElementById("chip-model-door");
    return { text: b.textContent.trim(), label: b.getAttribute("aria-label"), title: b.title,
      expanded: b.getAttribute("aria-expanded"), shown: getComputedStyle(b).display !== "none",
      chipInside: Boolean(b.querySelector("#chip-model")) };
  });
  state.reads.length = 0;                  // only what the panel itself asks for
  await openCurrentModels(page);
  const panel = await modelsReport(page);
  const panelReads = [...state.reads];
  await page.close();
  assert.equal(door.shown, true, "the model name is not on screen in the Cockpit shell");
  assert.equal(door.chipInside, true, "the door does not hold the page's own #chip-model span");
  assert.equal(door.label, "Current Models: what Atlas is using and has loaded", door.label);
  assert.equal(door.title, "Current Models: what Atlas is using and has loaded", door.title);
  assert.equal(door.expanded, "false", "the door starts claiming the panel is open");
  assert.equal(panel.doorExpanded, "true", "opening the panel did not say so on the door");
  assert.equal(panel.title, "Current Models", "the panel's heading does not name it");
  assert.equal(panel.aria, "Current Models", "the panel's name for a screen reader is not Current Models");
  assert.deepEqual(panel.heads,
    ["Answering now", "Loaded right now", "Chosen focus preset", "Route the next message"],
    `the panel's sections are not the owner's four: ${JSON.stringify(panel.heads)}`);
  // The chosen preset's model leads (2026-12-05 field report: the menu used to
  // name the last recorded switch, which can be stale); the old record is a
  // grey aside and the PC's default is still named as the default.
  assert.deepEqual(panel.answering,
    ["gemma4:26b-a4b-it-qat", "The last model switch recorded was qwen3.5:9b.",
      "The PC's default model is qwen3.5:9b."],
    `the answering section is not the PC's own: ${JSON.stringify(panel.answering)}`);
  assert.deepEqual(panel.loaded,
    ["qwen3.5:9b \u2014 6100 MB in memory, 5900 MB of that on the graphics card, 97% on the GPU"],
    `the loaded section is not the PC's own offload block: ${JSON.stringify(panel.loaded)}`);
  // General's own row moved with the owner's decision of 2026-11-18 ("each
  // preset should be dedicated to one preset local ai model"): the everyday
  // model is the 26B across all three cards, so the panel must show THAT -
  // the fixture above is the PC's answer, and this line is what it says.
  assert.deepEqual(panel.focus, ["Chosen focus preset: General (gemma4:26b-a4b-it-qat)"],
    `the focus section is not the PC's own chosen preset: ${JSON.stringify(panel.focus)}`);
  for (const path of ["/api/models", "/api/status", "/api/presets"]) {
    const seen = panelReads.filter((r) => r.path === path);
    assert.ok(seen.length >= 1, `the panel never read ${path}: ${JSON.stringify(panelReads)}`);
    assert.equal(seen.length, 1, `the panel read ${path} ${seen.length} times`);
  }
  assert.deepEqual(panelReads.filter((r) => r.method !== "GET"), [],
    "the panel sent a write - it is a read");
  assert.deepEqual(problems, []);
});

await check("a successful apply keeps the chip door: no turn may overwrite the door", async () => {
  // P1-1: ten assignments write #chip-model's text/class/title. After a turn
  // and after a preset apply the door must still be the door.
  const { page, problems } = await openHud(browser, { chosen: "general" });
  await sendChat(page, "hello there");
  const afterTurn = await page.evaluate(() => {
    const door = document.getElementById("chip-model-door");
    const chip = document.getElementById("chip-model");
    return { cls: door.className, title: door.title, label: door.getAttribute("aria-label"),
      chipCls: chip.className, chipText: chip.textContent };
  });
  // A successful preset apply: the page repaints the chip and renders the
  // lanes - and must not throw (P1-3), with #lanes still in the document.
  await openRail(page);
  await page.click('#presets .preset[data-preset="general"]');
  await page.waitForTimeout(900);
  const afterApply = await page.evaluate(() => {
    const lanes = document.getElementById("lanes");
    const door = document.getElementById("chip-model-door");
    return { laneButtons: lanes ? [...lanes.querySelectorAll(".lane")].map((b) => b.dataset.lane) : null,
      laneIds: lanes ? lanes.id : "",
      doorCls: door.className, doorTitle: door.title,
      words: document.getElementById("preset-words").textContent };
  });
  await page.close();
  assert.equal(afterTurn.cls, "chip-door", "a turn replaced the door's class");
  assert.equal(afterTurn.title, "Current Models: what Atlas is using and has loaded",
    "a turn erased the door's tooltip");
  assert.equal(afterTurn.chipCls, "chip", `a turn replaced the chip's own class: ${afterTurn.chipCls}`);
  assert.equal(afterTurn.label, "Current Models: what Atlas is using and has loaded",
    "a turn erased the door's accessible name");
  // The old three modes are gone from what #lanes draws; the element stays.
  assert.deepEqual(afterApply.laneButtons, ["auto", "local"],
    `#lanes draws more than the two real routes: ${JSON.stringify(afterApply.laneButtons)}`);
  assert.equal(afterApply.doorCls, "chip-door", "a successful preset apply replaced the door's class");
  assert.equal(afterApply.doorTitle, "Current Models: what Atlas is using and has loaded",
    "a successful preset apply erased the door's tooltip");
  assert.match(afterApply.words, /Now using/, `the apply did not say what happened: ${afterApply.words}`);
  assert.deepEqual(problems, []);
});

await check("Ambient has its own door, and it opens the same panel", async () => {
  const { page, problems } = await openHud(browser);
  await useAmbient(page);
  const doors = await page.evaluate(() => ({
    bar: getComputedStyle(document.getElementById("chip-model-door")).display,
    pill: getComputedStyle(document.getElementById("chip-model-door-ambient")).display,
    label: document.getElementById("chip-model-door-ambient").getAttribute("aria-label"),
  }));
  await openCurrentModels(page, "chip-model-door-ambient");
  const panel = await modelsReport(page, "chip-model-door-ambient");
  await page.close();
  assert.equal(doors.bar, "none", "the stage bar's chip door is still drawn in Ambient");
  assert.notEqual(doors.pill, "none", "Ambient's pill door is not on screen");
  assert.equal(doors.label, "Current Models: what Atlas is using and has loaded");
  assert.equal(panel.doorExpanded, "true", "Ambient's door does not say the panel is open");
  assert.ok(panel.heads.includes("Answering now"), "Ambient's door did not open the same panel");
  assert.deepEqual(problems, []);
});

await check("the panel's routes are the page's own lanes - only auto and the local model now", async () => {
  const { page, state, problems } = await openHud(browser);
  await openCurrentModels(page);
  const lanes = await page.evaluate(() => [...document.querySelectorAll("#lanes .lane")]
    .map((b) => b.dataset.lane));
  const panel = await modelsReport(page);
  const want = panel.routes[panel.routes.length - 1].lane;   // the local model
  await page.click(`#current-models-panel .hud-models-route[data-lane="${want}"]`);
  await page.waitForTimeout(300);
  const after = await page.evaluate(() => ({
    pageLane: S.lane,
    lanePressed: [...document.querySelectorAll("#lanes .lane")]
      .filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.dataset.lane),
    panelPressed: [...document.querySelectorAll("#current-models-panel .hud-models-route")]
      .filter((b) => b.getAttribute("aria-pressed") === "true").map((b) => b.dataset.lane),
    chip: document.getElementById("chip-model").textContent,
    cloudButton: document.getElementById("preset-cloud").getAttribute("aria-pressed"),
  }));
  await sendChat(page, "route this one");
  const body = state.chats[state.chats.length - 1] || {};
  await page.close();
  assert.deepEqual(lanes, ["auto", "local"],
    `the page draws the old cloud modes again: ${JSON.stringify(lanes)}`);
  assert.deepEqual(panel.routes.map((r) => r.lane), lanes,
    "the panel's routes are not the page's own lane list");
  assert.deepEqual(panel.routes.filter((r) => r.pressed === "true").map((r) => r.lane), ["auto"],
    "the panel did not mark the page's starting lane");
  // The cloud is NOT one of these rows any more; the panel says where it is.
  assert.equal(panel.routes.some((r) => /jarvis-/.test(r.lane)), false,
    "a cloud lane is still drawn as a route");
  assert.match(panel.routesWords.join(" "), /Cloud button/,
    `the panel does not say where the cloud went: ${JSON.stringify(panel.routesWords)}`);
  assert.equal(after.pageLane, want, "the panel's route did not change the page's lane");
  assert.deepEqual(after.lanePressed, [want], "the page's own lane buttons did not follow");
  assert.deepEqual(after.panelPressed, [want], "the panel's mark did not follow the page's");
  assert.equal(after.chip, "qwen3.5:9b", `the chip did not follow the route: ${after.chip}`);
  assert.equal(after.cloudButton, "false", "the Cloud button is marked while the page routes locally");
  assert.equal(body.lane, "qwen3.5:9b", "the next chat body does not carry the lane the panel chose");
  assert.equal(body.auto, false, "a routed turn must not be auto");
  assert.equal(state.applyBody, null, "routing from the panel applied a preset");
  assert.deepEqual(state.mannerPosts, [], "routing from the panel switched a personality");
  assert.deepEqual(state.decisions, [], "routing from the panel approved something");
  assert.equal(state.pending.length, 0, "routing from the panel raised an approval card");
  assert.deepEqual(problems, []);
});

await check("the panel says plainly when nothing is loaded, or when the PC did not answer", async () => {
  const empty = await openHud(browser, { modelsEmpty: true });
  await openCurrentModels(empty.page);
  const emptyPanel = await modelsReport(empty.page);
  await empty.page.close();
  assert.deepEqual(emptyPanel.loaded, ["The PC did not say any model is in memory right now."],
    `an empty memory was filled in: ${JSON.stringify(emptyPanel.loaded)}`);
  assert.deepEqual(emptyPanel.answering, ["qwen3.5:9b", "Before that: qwen2.5:14b"],
    "an empty memory blanked the answering section");
  assert.deepEqual(emptyPanel.focus, ["No preset chosen yet \u2014 the PC routes on its own."],
    `a PC with no chosen preset was given one: ${JSON.stringify(emptyPanel.focus)}`);

  const missing = await openHud(browser, { modelsAvailable: false });
  await openCurrentModels(missing.page);
  const missingPanel = await modelsReport(missing.page);
  await missing.page.close();
  assert.deepEqual(missingPanel.answering,
    ["The PC did not answer when asked which model is answering."],
    `a failed /api/models read was filled in: ${JSON.stringify(missingPanel.answering)}`);
  assert.deepEqual(missingPanel.loaded, ["The PC did not answer when asked what is loaded."],
    `a failed /api/models read invented a loaded model: ${JSON.stringify(missingPanel.loaded)}`);
  // The other two reads still land, so their sections still tell the truth.
  assert.deepEqual(missingPanel.focus, ["No preset chosen yet \u2014 the PC routes on its own."]);
  assert.deepEqual(missing.problems, []);
  assert.deepEqual(empty.problems, []);
});

await check("at 960x640 the cockpit rail does not overflow, and all three layouts still pick", async () => {
  const { page, problems } = await openHud(browser, { viewport: { width: 960, height: 640 } });
  const out = await page.evaluate(async () => {
    const pick = (name) => {
      const b = document.querySelector(`[data-hud-layout-choice="${name}"]`);
      if (b) b.click();
    };
    const res = {};
    for (const name of ["cockpit", "studio", "ambient"]) {
      pick(name);
      await new Promise((r) => setTimeout(r, 150));
      res[name] = { scroll: document.documentElement.scrollWidth, inner: window.innerWidth,
        presetShown: !!document.querySelector("#presets .preset") &&
          getComputedStyle(document.getElementById("presets")).display !== "none" };
    }
    pick("cockpit");
    return res;
  });
  await page.close();
  for (const name of ["cockpit", "studio", "ambient"]) {
    assert.ok(out[name].scroll <= out[name].inner + 1,
      `${name} overflows horizontally at 960 px (${out[name].scroll} > ${out[name].inner})`);
  }
  assert.equal(out.cockpit.presetShown, true, "the cockpit rail does not show the presets");
  assert.deepEqual(problems, []);
});

/* ── The PC's own presets in the menu (owner, 2026-10-27: "i also want the
 *    presets to include all the ideal local ai presets that are made (like
 *    coder, or general, etc) along with the different personalities of jarvis
 *    that i can select") ─────────────────────────────────────────────────── */

async function openPresetMenu(page) {
  await openRail(page);
  await page.click("#rail-presets");
  await page.waitForSelector("#hud-presets-menu:not([hidden])", { timeout: 5000 });
  await page.waitForTimeout(700);          // both reads land, then the menu re-renders
}

async function menuReport(page) {
  return page.evaluate(() => {
    const menu = document.getElementById("hud-presets-menu");
    if (!menu) return null;
    const groups = [...menu.querySelectorAll(".hud-presets-group")].map((group) => ({
      heading: (group.querySelector(".hud-presets-head") || {}).textContent || "",
      items: [...group.querySelectorAll('[role="menuitem"]')].map((b) => ({
        text: b.textContent.trim(),
        label: b.getAttribute("aria-label") || "",
        chosen: b.getAttribute("aria-current") === "true",
        chosenClass: b.classList.contains("is-chosen"),
        preset: b.dataset.preset || "",
        personality: b.dataset.personality || "",
        disabled: b.disabled === true,
      })),
      notes: [...group.querySelectorAll(".hud-presets-empty")].map((p) => p.textContent),
      // A heavy preset is a BUTTON with its cost said underneath (2026-11-02);
      // it used to be words instead of a button (contract audit F1).
      costs: [...group.querySelectorAll(".hud-presets-empty[data-preset-cost]")]
        .map((p) => ({ preset: p.dataset.presetCost, text: p.textContent })),
    }));
    const rows = (heading) => (groups.find((g) => g.heading === heading) || { items: [] }).items;
    const blocked = (heading) => (groups.find((g) => g.heading === heading) || { costs: [] }).costs;
    const line = menu.querySelector(".hud-presets-line");
    const cloudBox = document.getElementById("hud-presets-cloud-menu");
    const cloudRow = menu.querySelector('[data-cloud-action="open"]');
    const radios = [...document.querySelectorAll('input[name="hud-cloud-help"]')];
    return {
      title: (menu.querySelector(".hud-presets-title") || {}).textContent || "",
      aria: menu.getAttribute("aria-label"),
      text: menu.textContent,
      headings: groups.map((g) => g.heading),
      groups,
      model: rows("Focus presets").filter((row) => row.preset),
      costs: blocked("Focus presets"),
      cloudRow: cloudRow ? {
        text: cloudRow.textContent.trim(),
        label: cloudRow.getAttribute("aria-label") || "",
        chosen: cloudRow.getAttribute("aria-current") === "true",
        chosenClass: cloudRow.classList.contains("is-chosen"),
        expanded: cloudRow.getAttribute("aria-expanded"),
      } : null,
      providers: cloudBox ? [...cloudBox.querySelectorAll("[data-provider]")].map((b) => ({
        id: b.dataset.provider,
        text: b.textContent.trim(),
        label: b.getAttribute("aria-label") || "",
        chosen: b.getAttribute("aria-current") === "true",
        chosenClass: b.classList.contains("is-chosen"),
        disabled: b.disabled === true,
      })) : [],
      providerNotes: cloudBox ? [...cloudBox.querySelectorAll(".hud-presets-empty")].map((p) => p.textContent) : [],
      keyLines: cloudBox ? [...cloudBox.querySelectorAll(".hud-presets-key")].map((p) => p.textContent) : [],
      submenuOpen: Boolean(cloudBox && !cloudBox.hidden),
      modes: radios.map((r) => ({ id: r.value, checked: r.checked, disabled: r.disabled,
        label: (r.closest("label") || {}).textContent || "",
        detail: (document.getElementById(r.getAttribute("aria-describedby")) || {})
          .textContent || "" })),
      selects: Object.fromEntries([...document.querySelectorAll(".hud-cloud-help select")]
        .map((x) => [x.id, x.value])),
      people: rows("Personality"),
      mine: rows("My personalities"),
      line: line ? line.textContent : "",
    };
  });
}

await check("the menu is called Presets and lists the PC's focus presets and ten personalities", async () => {
  const { page, problems } = await openHud(browser, { chosen: "general" });
  await openPresetMenu(page);
  const menu = await menuReport(page);
  // The chosen row's rectangle is drawn from the page's own stylesheet, not
  // from a word in its label (owner's request, 2026-10-31).
  const box = await page.evaluate(() => {
    const chosen = document.querySelector('#hud-presets-menu [role="menuitem"][data-preset].is-chosen');
    const other = document.querySelector('#hud-presets-menu [role="menuitem"][data-preset]:not(.is-chosen)');
    const look = (node) => {
      const s = getComputedStyle(node);
      return { colour: s.borderTopColor, width: s.borderTopWidth, bg: s.backgroundColor };
    };
    const rect = document.getElementById("hud-presets-menu").getBoundingClientRect();
    return { chosen: chosen ? look(chosen) : null, other: other ? look(other) : null,
      top: rect.top, bottom: rect.bottom, inner: window.innerHeight };
  });
  await page.close();
  // Once the PC's lists have landed and the menu has grown, it is still
  // wholly inside the window.
  assert.ok(box.top >= 0 && box.bottom <= box.inner + 1,
    `the menu hangs outside the window: ${box.top}..${box.bottom} of ${box.inner}`);
  assert.equal(menu.title, "Presets", "the menu did not take the owner's name for it");
  assert.equal(menu.aria, "Presets", "the menu's name for a screen reader is not Presets");
  // One name everywhere: the phone's title, Settings, the bar and JARVIS-API
  // all say "Focus presets" (contract audit F5).
  // AI choices only (2026-11-30, the owner's answer 1A): no layout sections,
  // and one line saying where the layouts went.
  assert.deepEqual(menu.headings, ["Focus presets", "Personality"],
    `the menu draws more than the AI choices: ${JSON.stringify(menu.headings)}`);
  assert.match(menu.text, /Looking for screen layouts\? Press Edit HUD\./,
    "the menu does not say where the screen layouts went");
  // Every preset is a row, including the heavy ones (2026-11-02).
  const live = FIXTURE.presets;
  assert.deepEqual(menu.model.map((r) => r.preset), live.map((p) => p.id),
    "the menu does not list the PC's presets in its order");
  // The PC's own title, plus the PC's own dated speed (2026-11-17) IN the row.
  assert.deepEqual(menu.model.map((r) => r.text),
    live.map((p) => `${p.title} - ${p.measured.tok_s} tok/s`),
    "the presets' visible labels are not the PC's own titles and dated speeds");
  // WHICH ROWS ARE HEAVY COMES FROM THE CONTRACT, NEVER FROM A LIST HERE
  // (2026-11-18). This used to pin ["coding", "medical"] by hand, so the next
  // preset to gain or lose `heavy_mode` broke this check for a reason that was
  // nothing to do with it - which is exactly what happened when Reflective
  // Coach and Pictures & Screens became pooled rows. Deriving the list from the
  // fixture proves the PROPERTY instead: the menu says a cost under every
  // preset the data calls heavy, and under no other row. A list typed here
  // would just go stale the same way again.
  const heavyIds = live.filter((p) => p.heavy_mode === true).map((p) => p.id);
  assert.deepEqual(menu.costs.map((r) => r.preset), heavyIds,
    `the menu does not say a cost under exactly the contract's heavy presets ` +
    `(wanted ${JSON.stringify(heavyIds)}, got ${JSON.stringify(menu.costs)})`);
  // Each heavy row says the PC's own cost sentence - all three cards, the other
  // models pause, and no refusal wording (they run, they do not refuse).
  for (const row of menu.costs) {
    assert.match(row.text, /all three cards at once/,
      `the PC's own heavy-mode sentence is missing under ${row.preset}: ${row.text}`);
    assert.match(row.text, /paus/,
      `the heavy cost does not say the other models pause (${row.preset}): ${row.text}`);
    assert.doesNotMatch(row.text, /refuses|cannot be used/,
      `the heavy cost still refuses ${row.preset}: ${row.text}`);
  }
  // Coding keeps its own sentence, found BY ID rather than by array position:
  // a new heavy row must not be able to push it out of `[0]` and silently
  // change what this check reads.
  const codingCost = menu.costs.find((r) => r.preset === "coding") || {};
  assert.match(codingCost.text || "", /needs all three cards at once as one pooled lane/,
    `Coding's own heavy-mode sentence is missing: ${codingCost.text}`);
  assert.match(codingCost.text || "", /paused/,
    `Coding's heavy cost does not say the other models pause: ${codingCost.text}`);
  assert.deepEqual(menu.model.filter((r) => r.chosen).map((r) => r.preset), ["general"],
    "the chosen mark is not the PC's chosen_preset");
  // The chosen item is a rectangle (class + border), and the word "(chosen)"
  // exists only in its accessible name - never in the visible label.
  const marked = menu.model.filter((r) => r.chosen);
  assert.equal(marked.length, 1, "not exactly one preset is marked chosen");
  assert.equal(marked[0].chosenClass, true, "the chosen row has no is-chosen class");
  assert.ok(!marked[0].text.includes("(chosen)"),
    `the chosen row's visible label still says (chosen): ${marked[0].text}`);
  assert.match(marked[0].label, /\(chosen\)/,
    `the chosen row's accessible name lost the word chosen: ${marked[0].label}`);
  assert.equal(menu.model.filter((r) => r.chosenClass).length, 1,
    "more than one row wears the chosen class");
  assert.ok(!menu.text.includes("(chosen)"),
    "a visible (chosen) word is drawn somewhere in the menu");
  assert.ok(box.chosen, "the chosen row has no computed style to check");
  assert.equal(box.chosen.width, "1px", "the chosen row's rectangle is not a border");
  assert.notEqual(box.chosen.colour, box.other.colour,
    "the chosen row's rectangle is not visibly different from a plain row");
  assert.deepEqual(menu.people.map((r) => r.personality),
    PERSONALITIES.personalities.map((p) => p.id),
    "the menu does not list the PC's ten personalities in its order");
  assert.deepEqual(menu.people.map((r) => r.text),
    PERSONALITIES.personalities.map((p) => p.title),
    "the personalities' titles are not the PC's own");
  // The chosen personality wears the SAME rectangle a chosen preset does, and
  // its visible label never spells the state in words (owner's ask,
  // 2026-11-09: "instead of being highlighted like the preset, the current
  // personality choice shows current in writing").
  assert.deepEqual(menu.people.filter((r) => r.chosen).map((r) => r.personality),
    [PERSONALITIES.default],
    "the chosen personality is not the PC's own `personality`");
  const peopleMarked = menu.people.filter((r) => r.chosen);
  assert.equal(peopleMarked[0].chosenClass, true,
    "the chosen personality has no is-chosen rectangle");
  assert.match(peopleMarked[0].label, /\(chosen\)/,
    `the chosen personality's accessible name lost the word chosen: ${peopleMarked[0].label}`);
  assert.ok(!menu.people.some((r) => /\(current\)|\(chosen\)/.test(r.text)),
    "a personality's visible label still spells the chosen state in words");
  assert.equal(menu.mine.length, 0, "a My personalities section appeared with no saved ones");
  const modelRule = (menu.groups.find((g) => g.heading === "Focus presets") || { notes: [] }).notes.join(" ");
  assert.match(modelRule, /at once/i,
    `the menu does not say a local preset switches at once: ${modelRule}`);
  assert.match(modelRule, /Coding/,
    `the menu does not say Coding still asks: ${modelRule}`);
  assert.match(modelRule, /Cloud/,
    `the menu does not say the Cloud row still asks: ${modelRule}`);
  assert.match(modelRule, /ONE approval card/i,
    `the menu does not say which rows still ask: ${modelRule}`);
  assert.equal(menu.line, "", "the menu said something before any action ran");
  assert.deepEqual(problems, []);
});

await check("a model preset click asks the PC, and the chosen mark follows the REFETCHED contract", async () => {
  const { page, state, problems } = await openHud(browser);
  await openPresetMenu(page);
  await page.click('#hud-presets-menu [data-preset="general"]');
  await page.waitForTimeout(900);
  const menu = await menuReport(page);
  await page.close();
  assert.equal(state.applyBody && state.applyBody.preset, "general",
    "the model-preset click did not ask the PC to apply it");
  assert.deepEqual(menu.model.filter((r) => r.chosen).map((r) => r.preset), ["general"],
    "the menu did not mark the preset the PC's refetched contract now names chosen");
  assert.match(menu.line, /Now using General/, `the menu does not say what the PC did: ${menu.line}`);
  assert.deepEqual(problems, []);
});

await check("a refused model preset leaves nothing marked, and says why", async () => {
  const { page, state, problems } = await openHud(browser, { applyMode: "refuse" });
  await openPresetMenu(page);
  await page.click('#hud-presets-menu [data-preset="general"]');
  await page.waitForTimeout(900);
  const menu = await menuReport(page);
  await page.close();
  assert.equal(state.applyBody && state.applyBody.preset, "general", "the click never reached the PC");
  assert.equal(menu.model.filter((r) => r.chosen).length, 0,
    "a preset was marked chosen although the PC refused it");
  assert.match(menu.line, /did not work|prepared|nothing was changed/i,
    `the refusal is not said in plain words: ${menu.line}`);
  // A refused card must not leave the rows dead (P2-3).
  assert.equal(menu.model.some((r) => r.disabled), false,
    `a refused card left the presets disabled: ${JSON.stringify(menu.model)}`);
  assert.deepEqual(problems, []);
});

/* ── The Cloud section (the owner, 2026-10-27: a "Cloud" preset beside
 *    coder/general/fast, listing "the API providers the PC has connected",
 *    plus "Escalate to the cloud when the work is too complex") ──────────── */

await check("the Cloud row sits after the presets and opens the PC's providers without posting", async () => {
  const { page, state, problems } = await openHud(browser);
  await openPresetMenu(page);
  const closed = await menuReport(page);
  await page.click('[data-cloud-action="open"]');
  await page.waitForTimeout(250);
  const open = await menuReport(page);
  await page.close();
  assert.ok(closed.cloudRow, "the menu has no Cloud row");
  assert.match(closed.cloudRow.text, /^Cloud/, closed.cloudRow.text);
  assert.equal(closed.cloudRow.expanded, "false", "the Cloud row starts saying the submenu is open");
  assert.equal(closed.submenuOpen, false, "the provider submenu is drawn before the row is pressed");
  assert.equal(open.submenuOpen, true, "pressing Cloud did not open the provider submenu");
  assert.equal(open.cloudRow.expanded, "true", "the Cloud row does not say the submenu is open");
  // Drawing the submenu is a READ: no write of any kind.
  assert.deepEqual(state.applyPosts, [], "opening the Cloud section posted an apply");
  assert.deepEqual(state.escalatePosts, [], "opening the Cloud section posted the escalate switch");
  assert.deepEqual(state.cloudPosts, [], "opening the Cloud section changed a setting");
  assert.deepEqual(open.providers.map((p) => p.id), ["deepseek_api", "groq_api"],
    `the submenu does not list the PC's providers: ${JSON.stringify(open.providers)}`);
  assert.deepEqual(open.providers.filter((p) => p.chosen).map((p) => p.id), [],
    "a provider was marked chosen before the PC named one");
  assert.equal(open.providers.filter((p) => p.chosenClass).length, 0,
    "a provider already wears the chosen rectangle");
  assert.ok(!open.text.includes("(chosen)"),
    "a visible (chosen) word is drawn before any provider is chosen");
  assert.match(open.providerNotes.join(" "), /no key is saved on this PC/i,
    `the PC's own reason for the unusable service is missing: ${JSON.stringify(open.providerNotes)}`);
  assert.deepEqual(open.keyLines, ["py -3 jarvis_chatbot_api.py key groq"],
    "the PC's own command for adding a key is not shown");
  assert.match(open.providerNotes.join(" "), /Add the key on your PC/,
    "the submenu does not say a key is added on the PC");
  assert.deepEqual(problems, []);
});

await check("picking a provider is ONE apply with the provider id, marked from the refetched answer", async () => {
  const { page, state, problems } = await openHud(browser);
  await openPresetMenu(page);
  await page.click('[data-cloud-action="open"]');
  await page.waitForTimeout(200);
  await page.click('#hud-presets-cloud-menu .hud-presets-item[data-provider="deepseek_api"]');
  await page.waitForTimeout(900);
  const menu = await menuReport(page);
  await page.close();
  assert.deepEqual(state.applyPosts, [{ preset: "cloud", provider: "deepseek_api" }],
    `the provider click did not post exactly one cloud apply: ${JSON.stringify(state.applyPosts)}`);
  assert.deepEqual(menu.providers.filter((p) => p.chosen).map((p) => p.id), ["deepseek_api"],
    "the chosen provider is not the PC's refetched `cloud.provider`");
  assert.equal(menu.cloudRow.chosen, true, "the Cloud row is not marked from the PC's answer");
  assert.match(menu.cloudRow.text, /DeepSeek \(API\)/, menu.cloudRow.text);
  // The same rectangle as the model presets, and no visible "(chosen)" word.
  const markedProvider = menu.providers.filter((p) => p.chosen);
  assert.equal(markedProvider.length, 1, "not exactly one provider is marked chosen");
  assert.equal(markedProvider[0].chosenClass, true,
    "the chosen provider has no is-chosen class");
  assert.ok(!markedProvider[0].text.includes("(chosen)"),
    `the chosen provider's visible label still says (chosen): ${markedProvider[0].text}`);
  assert.match(markedProvider[0].label, /\(chosen\)/,
    `the chosen provider's accessible name lost the word chosen: ${markedProvider[0].label}`);
  assert.equal(menu.cloudRow.chosenClass, true,
    "the chosen Cloud row has no is-chosen class");
  assert.ok(!menu.text.includes("(chosen)"),
    "a visible (chosen) word is drawn in the Cloud section");
  // It is an APPLY, so it asks for the PC's ONE card; the page approves nothing.
  assert.deepEqual(state.decisions, [], "the page approved the card itself");
  assert.deepEqual(problems, []);
});

await check("a provider with no key is not a button: the PC's command and no post", async () => {
  const { page, state, problems } = await openHud(browser);
  await openPresetMenu(page);
  await page.click('[data-cloud-action="open"]');
  await page.waitForTimeout(200);
  const groq = await page.evaluate(() => {
    const button = document.querySelector('#hud-presets-cloud-menu .hud-presets-item[data-provider="groq_api"]');
    const line = document.querySelector("#hud-presets-cloud-menu .hud-presets-key");
    return { button: Boolean(button), line: line ? line.textContent : "" };
  });
  await page.close();
  assert.equal(groq.button, false, "a service with no key is still an apply button");
  assert.match(groq.line, /jarvis_chatbot_api\.py key groq/, "the key command is not shown");
  assert.deepEqual(state.applyPosts, [], "the keyless row posted an apply");
  assert.deepEqual(problems, []);
});

await check("Cloud help is drawn from the PC, and each change posts ONE thing", async () => {
  const { page, state, problems } = await openHud(browser);
  await openPresetMenu(page);
  await page.click('[data-cloud-action="open"]');
  await page.waitForTimeout(300);
  const before = await menuReport(page);
  await page.click("#hud-cloud-help-each_time");
  await page.waitForTimeout(900);
  const after = await menuReport(page);
  await page.selectOption("#hud-cloud-row-code", "never");
  await page.waitForTimeout(600);
  await page.selectOption("#hud-cloud-route", "openai_direct");
  await page.waitForTimeout(600);
  const rows = await menuReport(page);
  await sendChat(page, "a hard one");
  const body = state.chats[state.chats.length - 1] || {};
  await page.close();
  assert.deepEqual(before.modes.map((m) => m.label),
    ["Off", "Ask every time", "Ask once per chat"], "the three choices are not drawn");
  assert.equal(before.modes[0].checked, true, "Off is not marked while the PC says Off");
  assert.match(before.modes[1].detail, /until you see the exact words and tap/);
  assert.deepEqual(state.cloudPosts, [
    { kind: "cloud_help", level: "each_time" },
    { kind: "code", level: "never" },
    { kind: "code", route: "openai_direct" },
  ], `the changes were not one field each: ${JSON.stringify(state.cloudPosts)}`);
  assert.equal(after.modes[1].checked, true, "the refetched PC answer did not mark it");
  assert.equal(after.modes[1].disabled, false);
  assert.equal(rows.selects["hud-cloud-row-code"], "never");
  assert.equal(rows.selects["hud-cloud-route"], "openai_direct");
  assert.equal(body.cloud_yes, undefined, "the page sent an automatic cloud yes");
  assert.deepEqual(problems, []);
});

await check("a refused Cloud help card leaves the old choice marked and says so", async () => {
  const { page, state, problems } = await openHud(browser, { cloudMode: "refuse" });
  await openPresetMenu(page);
  await page.click('[data-cloud-action="open"]');
  await page.waitForTimeout(300);
  await page.click("#hud-cloud-help-once_per_chat");
  await page.waitForTimeout(900);
  const menu = await menuReport(page);
  await page.close();
  assert.deepEqual(state.cloudPosts, [{ kind: "cloud_help", level: "once_per_chat" }]);
  assert.equal(menu.modes[0].checked, true,
    "a refused card left the new choice marked - the mark must come from the PC");
  assert.match(menu.line, /Not changed/i, `the refusal is not said: ${menu.line}`);
  assert.deepEqual(menu.model.filter((r) => r.disabled), [],
    "a refused card disabled the preset rows");
  assert.deepEqual(problems, []);
});

await check("the never-send list is the PC's own, and Add posts one word", async () => {
  const { page, state, problems } = await openHud(browser, {});
  await openPresetMenu(page);
  await page.click('[data-cloud-action="open"]');
  await page.waitForTimeout(300);
  const before = await page.locator(".hud-cloud-never").textContent();
  await page.fill("#hud-cloud-never-add", "Project Falcon");
  await page.press("#hud-cloud-never-add", "Enter");
  await page.waitForTimeout(600);
  const after = await page.locator(".hud-cloud-never").textContent();
  await page.close();
  assert.match(before, /Priya/);
  assert.deepEqual(state.neverPosts, [{ add: ["Project Falcon"] }]);
  assert.match(after, /Project Falcon/);
  assert.deepEqual(problems, []);
});

await check("the Cloud row is only drawn when the PC sends one - never invented", async () => {
  const { page, problems } = await openHud(browser, { noCloud: true });
  await openPresetMenu(page);
  const menu = await menuReport(page);
  await page.close();
  assert.equal(menu.cloudRow, null, "a Cloud row appeared without the PC's own cloud answer");
  const applicable = FIXTURE.presets.length;
  assert.equal(menu.model.length, applicable,
    `the menu's preset rows changed when the cloud answer went missing (got ${menu.model.length}, expected ${applicable})`);
  assert.deepEqual(problems, []);
});

await check("a personality click is immediate, asks for no card, and marks the PC's new current", async () => {
  const { page, state, problems } = await openHud(browser);
  await openPresetMenu(page);
  await page.click('#hud-presets-menu [data-personality="classic_butler"]');
  await page.waitForTimeout(700);
  const menu = await menuReport(page);
  await page.close();
  assert.deepEqual(state.mannerPosts, [{ personality: "classic_butler" }],
    "the personality click did not post ONE personality field");
  assert.deepEqual(state.decisions, [], "a personality switch asked for an approval decision");
  assert.equal(state.pending.length, 0, "a personality switch raised an approval card");
  assert.deepEqual(menu.people.filter((r) => r.chosen).map((r) => r.personality),
    ["classic_butler"], "the menu did not mark the personality the PC now names current");
  assert.match(menu.line, /Switched to Classic British Butler/,
    `the PC's own words are not shown: ${menu.line}`);
  assert.deepEqual(problems, []);
});

await check("My personalities appears only when the PC lists one", async () => {
  const { page, problems } = await openHud(browser, { userPersonalities: [
    { id: "mine-1", name: "Calm Helper", line: "calm and short" }] });
  await openPresetMenu(page);
  const menu = await menuReport(page);
  await page.close();
  assert.deepEqual(menu.headings,
    ["Focus presets", "Personality", "My personalities"],
    `My personalities is missing or out of order: ${JSON.stringify(menu.headings)}`);
  assert.deepEqual(menu.mine.map((r) => r.text), ["Calm Helper"]);
  // The PC's own list already carries the saved one (builtin: false); it must
  // be drawn under My personalities only, never also under Personality.
  assert.deepEqual(menu.people.map((r) => r.personality),
    PERSONALITIES.personalities.map((p) => p.id),
    `a saved personality was drawn under Personality as well: ${JSON.stringify(menu.people.map((r) => r.personality))}`);
  assert.deepEqual(problems, []);
});

await check("a PC without the presets route gets honest words, and no invented presets", async () => {
  const { page, problems } = await openHud(browser, { presetsAvailable: false });
  await openPresetMenu(page);
  const menu = await menuReport(page);
  await page.close();
  assert.equal(menu.model.length, 0, "model presets appeared without the PC's contract");
  const group = menu.groups.find((g) => g.heading === "Focus presets") || { notes: [] };
  assert.match(group.notes.join(" "), /did not list/i,
    `no honest words for a backend without the route: ${JSON.stringify(group.notes)}`);
  assert.deepEqual(problems, []);
});

await check("the three vendored copies of the page stay byte-identical", async () => {
  const desk = readFileSync(join(HERE, "..", "src", "jarvis_hud.html"));
  const base = readFileSync(join(HERE, "..", "..", "jarvis-backend", "jarvis_hud.html"));
  const backend = readFileSync(join(HERE, "..", "..", "backend", "jarvis_hud.html"));
  assert.ok(desk.equals(base), "jarvis-desktop/src/jarvis_hud.html and jarvis-backend/jarvis_hud.html differ");
  assert.ok(desk.equals(backend), "jarvis-desktop/src/jarvis_hud.html and backend/jarvis_hud.html differ");
});

await browser.close();
console.log(`\n${PASSED} passed, 0 skipped, ${FAILED} failed`);
if (FAILED) process.exit(1);
