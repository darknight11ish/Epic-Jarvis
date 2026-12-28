/**
 * Settings -> "Skills": the skills menu (the owner's decision of 2026-11-02,
 * scope B; skills-menu-settings.js, skills-menu-rules.js, skills_menu.rs,
 * settings.html; backend/jarvis_skill_menu.py, plugins/ready/skill-menu/;
 * JARVIS-API.md section 178).
 *
 * Part 1 holds the pure rules to what they promise: the owner's sentence about
 * a `scripts/` folder word for word, a refused skill never offered for import,
 * and only the PC's own words shown. Part 2 reads the page, the Rust and the
 * permission tables for the wiring, and for what must NOT be there: no
 * download, no marketplace, no "install all", and no second removal path for
 * an INSTALLED skill (the turned-off list's Remove is a different folder, and
 * it goes through the same state route that parked it).
 *
 * No browser is needed for either.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as R from "../src/skills-menu-rules.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

let failed = 0;
let passed = 0;
const check = async (name, fn) => {
  try {
    await fn();
    passed += 1;
    console.log(`ok    ${name}`);
  } catch (e) {
    failed += 1;
    console.log(`FAIL  ${name}\n      ${e.message}`);
  }
};

/* ── 1. The owner's sentence, word for word ─────────────────────────────── */

await check("the scripts/ sentence is the owner's, character for character", () => {
  assert.equal(
    R.inertLine(3),
    "Imported SKILL.md instructions (3 file(s) in scripts/ are kept inert and never run " +
      "automatically).",
  );
  assert.equal(
    R.inertLine(1),
    "Imported SKILL.md instructions (1 file(s) in scripts/ are kept inert and never run " +
      "automatically).",
  );
});

await check("no scripts/ folder means no sentence about one", () => {
  for (const n of [0, -1, null, undefined, "x", NaN]) {
    assert.equal(R.inertLine(n), "", String(n));
  }
});

/* ── 2. The PC's answers, made safe for the page ────────────────────────── */

await check("a skill's row keeps the PC's own sentence, and builds it from the count", () => {
  const view = R.menuView({
    ok: true,
    skills: [
      { name: "a", scripts: 2, inert: "" },
      { name: "b", scripts: 0 },
      { name: "c", scripts: 1, inert: "the PC's own words" },
    ],
    off: [],
    hermes: { available: true, root: "C:\\Users\\x\\.hermes\\skills" },
  });
  assert.equal(view.skills.length, 3);
  assert.ok(view.skills[0].inert.includes("(2 file(s) in scripts/"));
  assert.equal(view.skills[1].inert, "");
  assert.equal(view.skills[2].inert, "the PC's own words");
  assert.equal(view.hermes.available, true);
});

await check("an answer that is not a menu is refused rather than shown", () => {
  for (const bad of [null, undefined, {}, [], "skills", 0]) {
    assert.equal(R.menuView(bad), null, JSON.stringify(bad));
  }
});

await check("a PC without the module says which command to run, never an HTTP code", () => {
  const view = R.menuView({ ok: false, reason: "jarvis_skills.py is not beside this file" });
  assert.equal(view.available, false);
  assert.ok(view.why.includes("jarvis_skills.py"));
  assert.ok(!/HTTP \d/.test(view.why));
  assert.ok(R.refusedWords("HTTP 404 Not Found").includes("apply-patches.ps1"));
  assert.ok(!/HTTP \d/.test(R.refusedWords(new Error("HTTP 503"))));
});

await check("a scan shows the verdict, the findings and whether warnings must be accepted", () => {
  const clean = R.scanView({
    ok: true,
    name: "a-skill",
    verdict: "clean",
    summary: "a-skill is clean: nothing in it matches a known attack pattern.",
    findings: [{ severity: "note", code: "no_license", message: "no license field" }],
    scripts: 1,
    needs_warnings: false,
  });
  assert.equal(clean.verdict, "clean");
  assert.equal(clean.blocking.length, 0);
  assert.equal(clean.warnings.length, 0);
  assert.equal(clean.needsWarnings, false);
  assert.ok(clean.inert.includes("(1 file(s) in scripts/"));
  const warned = R.scanView({
    ok: true,
    verdict: "review",
    findings: [{ severity: "warn", code: "raw_ip_url", message: "downloads from a bare IP" }],
    needs_warnings: true,
  });
  assert.equal(warned.warnings.length, 1);
  assert.equal(warned.needsWarnings, true);
  const refused = R.scanView({ ok: false, verdict: "refuse", reason: "was refused" });
  assert.equal(refused.ok, false);
  assert.equal(refused.reason, "was refused");
});

await check("a refused Hermes skill is listed and CANNOT be imported", () => {
  const view = R.importView({
    ok: true,
    available: true,
    found: [
      { folder: "ok-one", name: "ok-one", verdict: "clean", scripts: 0 },
      { folder: "warn-one", name: "warn-one", verdict: "review", scripts: 1 },
      { folder: "bad-one", name: "bad-one", verdict: "refuse", scripts: 0 },
      { folder: "odd-one", name: "odd-one", verdict: "malformed", scripts: 0 },
    ],
  });
  assert.equal(view.folders.length, 4);
  const by = Object.fromEntries(view.folders.map((f) => [f.folder, f]));
  assert.equal(by["ok-one"].canImport, true);
  assert.equal(by["warn-one"].canImport, true);
  assert.equal(by["bad-one"].canImport, false);
  assert.equal(by["odd-one"].canImport, false);
});

await check("the answer's own words are what is shown, and a cancel says nothing", () => {
  assert.equal(R.answerWords({ ok: true, message: "a-skill installed" }), "a-skill installed");
  assert.equal(R.answerWords({ ok: false, reason: "read it first" }), "read it first");
  assert.equal(R.answerWords({ cancelled: true }), "");
  assert.equal(R.answerWords({ ok: true }), "Done.");
});

/* ── 3. The page, the Rust, and the permission tables ───────────────────── */

const PAGE = read("src/skills-menu-settings.js");
const RULES = read("src/skills-menu-rules.js");
const HTML = read("src/settings.html");
const RUST = read("src-tauri/src/skills_menu.rs");
const LIB = read("src-tauri/src/lib.rs");
const SURFACES = read("src-tauri/permissions/surfaces.toml");
const CAPS = read("src-tauri/capabilities/settings.json");

await check("the Rust plans exactly the actions the page knows about", () => {
  const arms = [...RUST.matchAll(/"([a-z_]+)"\s*(?:\||=>)/g)].map((m) => m[1]);
  const got = new Set(arms.filter((a) => R.ACTIONS.includes(a)));
  assert.deepEqual([...got].sort(), [...R.ACTIONS].sort());
});

await check("the doors that can raise a card are the ones held on a stale link", () => {
  assert.deepEqual(R.CARD_ACTIONS.slice().sort(), [
    "check",
    "check_add",
    "creator_install",
    "edit",
    "enable",
    "install",
  ]);
  assert.ok(
    RUST.includes('"install" | "enable" | "edit" | "creator_install" | "check" | "check_add"'),
  );
});

await check("every action the page uses is in the one list", () => {
  const used = [...PAGE.matchAll(/ask\("([a-z_]+)"/g)].map((m) => m[1]);
  const pick = [...PAGE.matchAll(/pickAndScan\("([a-z_]+)"\)/g)].map((m) => m[1]);
  assert.ok(used.length >= 5, `the page asks ${used.length} action(s)`);
  for (const action of [...used, ...pick]) {
    assert.ok(R.ACTIONS.includes(action), `${action} is a real action`);
  }
});

await check("the page asks its one command, and removes through the PC's existing one", () => {
  assert.ok(PAGE.includes('invoke("skills_menu"'));
  assert.ok(PAGE.includes('invoke("brain_remove_skill"'));
  for (const bad of ["fetch(", "XMLHttpRequest", "http://", "https://", "download("]) {
    assert.ok(!PAGE.includes(bad), `the page must not contain ${bad}`);
  }
});

await check("a turned-off skill's Remove is the same command, not a second one", () => {
  // Two objects and two doors: an INSTALLED skill is removed by the Brain's
  // command (the one removal path both apps have always had); the copy this
  // menu itself parked in skills-off\ is deleted through the state route,
  // under `remove_off`. There is no third command, and no route of its own.
  assert.ok(R.ACTIONS.includes("remove_off"));
  assert.ok(PAGE.includes('ask("remove_off"'));
  const invokes = [...PAGE.matchAll(/invoke\("([a-z_]+)"/g)].map((m) => m[1]).sort();
  assert.deepEqual(invokes, ["brain_remove_skill", "skills_menu"],
    "the page reaches exactly two commands");
  const offFn = PAGE.slice(PAGE.indexOf("function offRow"), PAGE.indexOf("function paint"));
  assert.ok(offFn.includes("removeOff(skill.name)"), "the off row offers Remove");
  assert.ok(offFn.includes("turn(skill.name, true)"), "and still offers Turn on");
  // The installed row's Remove is unchanged, and still the Brain's command.
  const onFn = PAGE.slice(PAGE.indexOf("function skillRow"), PAGE.indexOf("function offRow"));
  assert.ok(onFn.includes("remove(skill.name)"), "the installed row keeps its Remove");
  assert.ok(!onFn.includes("removeOff("), "an installed skill never takes the off door");
  // `remove_off` raises no card, so it is never held on a stale link.
  assert.ok(!R.CARD_ACTIONS.includes("remove_off"));
});

await check("no download, no marketplace and no auto-install anywhere", () => {
  for (const text of [PAGE, RULES, RUST]) {
    for (const bad of ["clawhub", "skills.sh", "os.system", "subprocess", "Popen(",
                       "http://", "https://"]) {
      assert.ok(!text.toLowerCase().includes(bad.toLowerCase()), `found ${bad}`);
    }
  }
  // The denials themselves ("no marketplace", "no auto-install") are worth
  // having on the page, so the word alone is not the test: what must not exist
  // is the machinery. No action can ever mean "go and get one".
  for (const action of R.ACTIONS) {
    assert.ok(!/download|fetch|remote|hub|market/i.test(action), `no remote action: ${action}`);
  }
});

await check("there is no bulk control: one skill, one button, one card", () => {
  // Not a prose check: a "yes to all" needs a control, so what must not exist
  // is an id or a label for one. Every import row builds its OWN button.
  for (const html of [HTML, PAGE]) {
    for (const bad of ["sk-import-all", "sk-install-all", "sk-approve-all", "yes-to-all"]) {
      assert.ok(!html.includes(bad), `found ${bad}`);
    }
  }
  assert.ok(PAGE.includes("sk-import-list"));
  assert.equal((PAGE.match(/ask\("install"/g) || []).length, 2,
    "one install path from a picked folder/.zip, one per Hermes row");
});

await check("the window's permission is granted by the settings set and its capability", () => {
  assert.ok(SURFACES.includes('"allow-skills-menu"'));
  const at = SURFACES.indexOf('identifier = "settings-surface"');
  const next = SURFACES.indexOf('\n[[set]]', at);
  const block = SURFACES.slice(at, next === -1 ? undefined : next);
  assert.ok(block.includes('"allow-skills-menu"'), "it belongs to the settings surface");
  // The window is granted the SET (`settings-surface`) - a capability refers to
  // permission sets and allow-* ids only, never to a feature name.
  assert.ok(CAPS.includes('"settings-surface"'), "the settings window holds the set");
  assert.ok(!CAPS.includes('"skills-menu"'), "a bare feature name is not a permission");
});

await check("the command is registered with the app", () => {
  assert.ok(LIB.includes("pub mod skills_menu;"));
  assert.ok(LIB.includes("skills_menu::skills_menu,"));
});

await check("the page's own ids all exist in settings.html", () => {
  for (const id of [
    "skills-menu",
    "sk-state",
    "sk-body",
    "sk-list",
    "sk-off-title",
    "sk-off-list",
    "sk-empty",
    "sk-install-folder",
    "sk-install-zip",
    "sk-hermes",
    "sk-hermes-why",
    "sk-hermes-root",
    "sk-import-list",
    "sk-import-note",
    "sk-pick-title",
    "sk-pick-detail",
    "sk-pick-inert",
    "sk-pick-findings",
    "sk-pick-findings-none",
    "sk-pick-go",
    "sk-pick-cancel",
    "sk-edit-title",
    "sk-edit-text",
    "sk-edit-inert",
    "sk-edit-note",
    "sk-edit-save",
    "sk-edit-cancel",
    "sk-status",
    "sk-creator",
    "sk-creator-folder",
    "sk-creator-list",
    "sk-creator-note",
    "sk-creator-refresh",
  ]) {
    assert.ok(HTML.includes(`id="${id}"`), `settings.html has ${id}`);
  }
  assert.ok(HTML.includes('<script type="module" src="skills-menu-settings.js"></script>'));
});

await check("every element the page touches is in its own el map", () => {
  // THE BUG THIS CATCHES (found by CI's browser shard, 2026-11-02): the page
  // used el.editInert in two functions and the map never had it, so
  // `el.editInert.textContent` threw a TypeError at import time - on every
  // Settings page, in a real browser only. A name in the map is not optional.
  const defined = new Set(
    [...PAGE.matchAll(/^\s{2}([A-Za-z]+): \$/gm)].map((m) => m[1]));
  const used = new Set([...PAGE.matchAll(/el\.([A-Za-z]+)/g)].map((m) => m[1]));
  const missing = [...used].filter((name) => !defined.has(name));
  assert.deepEqual(missing, [], `not in the el map: ${missing.join(", ")}`);
  assert.ok(defined.size >= 20, `${defined.size} elements mapped`);
});

await check("the page says what it does NOT do, in the owner's words", () => {
  assert.ok(PAGE.includes("never run"));
  assert.ok(PAGE.includes("ONE approval card") || PAGE.includes("ONE card"));
  assert.ok(HTML.includes("Nothing here installs"));
});

await check("the Brain lists skills and links to this card - it is not a second remove door", () => {
  // Brain IA audit, recommendation 1 (2026-11-09). Settings, Skills is the ONE
  // control page: install from a folder or .zip, import the Hermes skills,
  // turn one off/on, edit one, remove one. The Brain used to draw its own
  // Remove, which is the second door the audit named - so it now lists what is
  // installed and says where to change it.
  const brainHtml = read("src/brain.html");
  const brainJs = read("src/brain.js");
  assert.ok(brainHtml.includes('id="skills-open-settings"'),
    "the Brain has no door to Settings, Skills");
  assert.ok(brainHtml.includes("Change this in Settings, Skills"),
    "the Brain's door does not say where it goes");
  assert.ok(!brainJs.includes('invoke("brain_remove_skill"'),
    "the Brain still removes a skill");
  // The card keeps its menu id: the feature list and the menu registry find it
  // there (brain.model.skills), and ids are never renamed.
  assert.ok(brainHtml.includes('id="skills-card" data-menu-id="brain.model.skills"'),
    "the Brain's Skills card lost its menu id");
});

/* ── 4. Creator mode: the waiting folder, the scan, ONE card ────────────── */

await check("a waiting folder's answer is shown only when it is the shape we can show", () => {
  for (const bad of [null, undefined, {}, [], "items", 0]) {
    assert.equal(R.creatorView(bad), null, JSON.stringify(bad));
  }
  const view = R.creatorView({
    ok: true,
    folder: "C:\\Users\\x\\.openjarvis\\creator-incoming",
    items: [
      { name: "tidy-desk", kind: "skill", verdict: "clean", can_install: true },
      {
        name: "warn-one",
        kind: "skill",
        verdict: "review",
        can_install: true,
        needs_warnings: true,
        findings: [{ severity: "warn", code: "raw_ip_url", message: "a bare IP" }],
      },
      {
        name: "bad-one",
        kind: "skill",
        verdict: "refuse",
        refused: true,
        can_install: false,
        findings: [{ severity: "block", code: "password_request", message: "asks for a password" }],
      },
      {
        name: "my-plugin",
        kind: "plugin",
        verdict: "refuse",
        refused: true,
        can_install: false,
        reason: "that pack contains executable code (jarvis_helper.py)",
      },
    ],
    counts: { found: 4, ready: 2 },
    note: "Nothing in this folder runs or is installed until you press Install.",
  });
  assert.equal(view.available, true);
  assert.equal(view.items.length, 4);
  const by = Object.fromEntries(view.items.map((i) => [i.name, i]));
  assert.equal(by["tidy-desk"].canInstall, true);
  assert.equal(by["tidy-desk"].kindWords, "skill");
  assert.equal(by["warn-one"].needsWarnings, true);
  assert.equal(by["warn-one"].warnings.length, 1);
  // A refused item is LISTED and cannot be installed: the PC would not draw a
  // card for it, so the page must not offer one.
  assert.equal(by["bad-one"].canInstall, false);
  assert.equal(by["bad-one"].blocking.length, 1);
  assert.equal(by["my-plugin"].kind, "plugin");
  assert.equal(by["my-plugin"].kindWords, "plug-in");
  assert.equal(by["my-plugin"].canInstall, false);
  assert.ok(by["my-plugin"].reason.includes("executable code"));
  assert.equal(view.counts.ready, 2);
});

await check("a PC without Creator mode says so, and never shows an empty folder for it", () => {
  const view = R.creatorView({ ok: false, error: "Creator mode is on the PC only" });
  assert.equal(view.available, false);
  assert.ok(view.why.includes("on the PC only"));
  assert.equal(view.items.length, 0);
  const missing = R.creatorView({ ok: false });
  assert.ok(missing.why.includes("apply-patches.ps1"));
  assert.ok(!/HTTP \d/.test(missing.why));
});

await check("Creator mode asks the PC, is never a watcher, and never installs by itself", () => {
  assert.ok(PAGE.includes('ask("creator_read"'));
  assert.ok(PAGE.includes('ask("creator_install"'));
  assert.ok(RUST.includes("/api/creator/incoming"));
  assert.ok(RUST.includes("/api/creator/install"));
  // The scan is run from three owner-triggered places only: the first open, the
  // page becoming visible, and "Look again". No setInterval, no timer, no
  // polling loop, and no install on a timer.
  assert.ok(!/setInterval|setTimeout\([^)]*loadCreator/.test(PAGE));
  // Exactly two mentions of the install call: its own definition and the one
  // click handler that a waiting row builds. Nothing else can start an install.
  assert.equal((PAGE.match(/installCreator\(/g) || []).length, 2);
  assert.ok(HTML.includes("sk-creator-refresh"));
});

await check("Creator mode is one item, one button, one card - and it is NOT enable", () => {
  const creatorPage = PAGE.slice(
    PAGE.indexOf("function creatorItemRow"),
    PAGE.indexOf("function paintCreator"),
  );
  assert.equal((creatorPage.match(/addEventListener\("click"/g) || []).length, 1,
    "a waiting row builds exactly ONE button");
  for (const bad of ["creator-install-all", "sk-creator-all", "install every", "yes to all"]) {
    assert.ok(!HTML.includes(bad) && !PAGE.includes(bad), `found ${bad}`);
  }
  // Installing lands the item turned OFF; the ordinary Turn on control is the
  // only way on, and the page must say both halves.
  assert.ok(HTML.includes("lands turned off"));
  assert.ok(PAGE.includes("turned off"));
});

/* ── 5. What a Hermes or OpenClaw skill needs (2026-12-15) ──────────────── */

await check("the PC's expects / won't-work lines reach a row, a scan and an import row", () => {
  const raw = {
    name: "image-gen",
    expects: "This skill expects: the program uv.",
    wont_work: "Probably won't work here as it is: it needs the program uv.",
  };
  const menu = R.menuView({ ok: true, skills: [raw], off: [raw] });
  assert.equal(menu.skills[0].expects, raw.expects);
  assert.equal(menu.skills[0].wontWork, raw.wont_work);
  assert.equal(menu.off[0].wontWork, raw.wont_work);
  const scan = R.scanView({ ok: true, ...raw, verdict: "clean", findings: [] });
  assert.equal(scan.expects, raw.expects);
  assert.equal(scan.wontWork, raw.wont_work);
  const imp = R.importView({ ok: true, found: [{ folder: "x/image-gen", ...raw }] });
  assert.equal(imp.folders[0].wontWork, raw.wont_work);
});

await check("nothing about needs is invented when the PC sent none", () => {
  const menu = R.menuView({ ok: true, skills: [{ name: "plain" }], off: [] });
  assert.equal(menu.skills[0].expects, "");
  assert.equal(menu.skills[0].wontWork, "");
  assert.deepEqual(R.needsLines({ expects: 5, wont_work: null }), { expects: "", wontWork: "" });
});

await check("the page shows both lines on the row, the scan and the import row", () => {
  const page = read("src/skills-menu-settings.js");
  const html = read("src/settings.html");
  assert.ok(html.includes('id="sk-pick-needs"'));
  assert.ok((page.match(/line\(li, (skill|found)\.wontWork\)/g) || []).length >= 3);
});

console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
