/**
 * Settings, Backups: one recovery code, daily backups and extra places (the
 * owner's choices of 2026-12-29; backend/jarvis_backup_auto.py).
 *
 * WHAT MUST HOLD:
 * - an older PC, whose answer has no `one_code`, draws none of it;
 * - a new code is shown once and set only when it is typed back; a wrong one
 *   leaves the box up;
 * - only what raises an approval card is held on a stale link - turning off,
 *   hiding and keeping never are;
 * - a page never names a cloud or USB folder: Rust's picker does;
 * - hiding something that is on asks first, because hiding turns it off;
 * - Atlas's program files go back only when ticked.
 *
 *     node tests/backup-one-code.mjs
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as K from "./uikit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) {
    const said = String(e && e.message || e).split("\n").slice(0, 6).join("\n      ");
    fails.push(name); console.log(`FAIL  ${name}\n      ${said}`);
  }
};

const CODE = "4F3DH-P6F4M-BXRS8-9JJT3";
const NOW = Math.floor(Date.now() / 1000);
const FILE = "jarvis-backup-20261228-030000.jbak";

function one(extra = {}) {
  const { places = {}, ...rest } = extra;
  const off = { set: false, hidden: false, status: "" };
  return {
    one_code: true, auto: false, before_update: false, keep_newest: 5, data_shrunk: false, code_check_due: false, hidden: [],
    checked_at: null, last_ok_at: null, warning: "",
    places: { cloud: off, usb: off, second_pc: off, ...places },
    kept: [], card_waiting: null, last_card: null, ...rest,
  };
}

function view(extra = {}) {
  return {
    available: true, folder: "D:\\Atlas backups", keep: 5,
    pending_delete_older_card: null, last_delete_older: null,
    last_backup: { ok: true, name: FILE, at: NOW - 3600 },
    pending_folder_card: null, last_folder_card: null, pending_restore_card: null,
    last_restore: null, recovery_code_pending: false, erase_limit: "", prepared: null,
    ...extra,
  };
}

const { base, close } = await K.serve();
const browser = await K.launch();

/** The commands this page's Backups card can send (anything else the Settings
 *  page reads while it loads is not the backup card's business). */
const NAMES = ["new_backup_code", "confirm_backup_code", "set_backup_auto",
  "set_backup_place", "clear_backup_place", "hide_backup_option",
  "set_backup_before_update", "keep_backup", "backup_now", "restore_backup", "check_backup_code", "accept_backup_shrink",
  "accept_backup_loss"];

/** Settings with a scripted read, and every other backup command recorded. */
async function open(answer, answers = {}) {
  const page = await K.open(browser, base, "settings.html", {}, { width: 900, height: 2400 });
  await page.addInitScript(({ answer, answers, file, at, names }) => {
    const wrap = () => {
      const core = window.__TAURI__ && window.__TAURI__.core;
      if (!core) return false;
      const real = core.invoke.bind(core);
      window.__calls = [];
      core.invoke = (cmd, args) => {
        if (cmd === "get_backup") return Promise.resolve(JSON.parse(JSON.stringify(answer)));
        if (cmd === "list_backups") {
          return Promise.resolve({ backups: [{ name: file, at, size: 4096, complete: true }] });
        }
        if (names.includes(cmd)) {
          window.__calls.push([cmd, args || {}]);
          const a = (answers[cmd] || []).shift() || { ok: true, message: "Done." };
          return a.throw ? Promise.reject(a.throw) : Promise.resolve(a);
        }
        return real(cmd, args);
      };
      return true;
    };
    if (!wrap()) {
      const iv = setInterval(() => { if (wrap()) clearInterval(iv); }, 1);
    }
  }, { answer, answers, file: FILE, at: NOW - 3600, names: NAMES });
  await page.reload();
  await page.waitForTimeout(900);
  page.calls = () => page.evaluate(
    (names) => window.__calls.filter(([cmd]) => names.includes(cmd)), NAMES);
  page.said = async () => (await page.locator("#bk-status").innerText()).trim();
  page.extra = (id) => page.locator(`#bk-extras [data-extra="${id}"]`);
  page.press = async (where) => { await where.click(); await page.waitForTimeout(400); };
  return page;
}

await check("an older PC draws none of it, and Back up now still works", async () => {
  for (const extra of [{}, { one_code: null }]) {
    const page = await open(view(extra));
    for (const id of ["bk-auto-row", "bk-one-row", "bk-setup", "bk-extras", "bk-hidden-row",
      "bk-program-row", "bk-permissions-row", "bk-shrunk-row", "bk-lost-row", "bk-check-row", "bk-warn", "bk-card", "bk-old-codes"]) {
      assert.equal(await page.locator(`#${id}`).isHidden(), true, `#${id} is shown`);
    }
    assert.equal(await page.locator("#bk-now").isEnabled(), true);
    assert.match(await page.locator("#bk-detail").innerText(), /newest 5/);
    // Voice training further down the page has a button with the same words.
    assert.equal(await page.locator("#bk-list")
      .getByRole("button", { name: "Keep this one" }).count(), 0);
    assert.deepEqual(page.__errors, []);
    await page.close();
  }
});

await check("no code yet: daily backups and before-update wait for one", async () => {
  const page = await open(view({ one_code: one({ one_code: false }) }));
  assert.equal(await page.locator("#bk-auto").isDisabled(), true);
  assert.match(await page.locator("#bk-auto-line").innerText(), /recovery code first/);
  assert.equal(await page.extra("before_update").getByRole("button", { name: "Turn on" })
    .isDisabled(), true);
  assert.equal(await page.locator("#bk-one").innerText(), "Set up a code");
  await page.close();
});

await check("a code is shown once, a wrong one keeps the box up, a right one closes it", async () => {
  const wrong = "That is not the code just shown. Check it and type it again.";
  const page = await open(view({ one_code: one({ one_code: false }) }), {
    new_backup_code: [{ ok: true, recovery_code: CODE, replacing: false, message: "x" }],
    confirm_backup_code: [{ throw: wrong }, { ok: true, message: "Your recovery code is set." }],
  });
  await page.press(page.locator("#bk-one"));
  assert.equal(await page.locator("#bk-setup-code").innerText(), CODE);
  await page.press(page.locator("#bk-setup-confirm"));
  assert.match(await page.said(), /Type the code back/);
  await page.locator("#bk-setup-typed").fill("nope");
  await page.press(page.locator("#bk-setup-confirm"));
  assert.equal(await page.said(), wrong);
  assert.equal(await page.locator("#bk-setup").isVisible(), true);
  await page.locator("#bk-setup-typed").fill(CODE);
  await page.press(page.locator("#bk-setup-confirm"));
  assert.equal(await page.locator("#bk-setup").isHidden(), true);
  assert.equal(await page.locator("#bk-setup-code").textContent(), "");
  assert.deepEqual(await page.calls(), [["new_backup_code", {}],
    ["confirm_backup_code", { code: "nope", replacing: false }],
    ["confirm_backup_code", { code: CODE, replacing: false }]]);
  assert.deepEqual(page.__errors, []);
  await page.close();
});

await check("Back up now with one code shows no code box, only the PC's words", async () => {
  const page = await open(view({ one_code: one() }), {
    backup_now: [{ ok: true, recovery_code: "", one_code: true, message: "Backed up." }],
  });
  await page.press(page.locator("#bk-now"));
  assert.equal(await page.said(), "Backed up.");
  assert.equal(await page.locator("#bk-status").getAttribute("data-tone"), "ok");
  assert.equal(await page.locator("#bk-code").textContent(), "");
  await page.close();
});

await check("extras: Rust picks the folder, the second PC is typed, stopping is one press", async () => {
  const page = await open(view({ one_code: one({
    places: { usb: { set: true, hidden: false, status: "not there right now", path: "E:\\" } },
  }) }));
  assert.match(await page.extra("usb").innerText(), /Not plugged in right now/);
  await page.press(page.extra("cloud").getByRole("button", { name: "Choose a folder" }));
  await page.press(page.extra("second_pc").getByRole("button", { name: "Use this folder" }));
  assert.match(await page.said(), /shared folder first/);
  await page.extra("second_pc").locator("input").fill("\\\\pc.ts.net\\backups");
  await page.press(page.extra("second_pc").getByRole("button", { name: "Use this folder" }));
  await page.press(page.extra("usb").getByRole("button", { name: "Stop copying" }));
  await page.press(page.extra("before_update").getByRole("button", { name: "Turn on" }));
  assert.deepEqual(await page.calls(), [["set_backup_place", { place: "cloud" }],
    ["set_backup_place", { place: "second_pc", path: "\\\\pc.ts.net\\backups" }],
    ["clear_backup_place", { place: "usb" }], ["set_backup_before_update", { on: true }]]);
  assert.deepEqual(page.__errors, []);
  await page.close();
});

await check("hiding asks first only when it is on, and hidden ones come back", async () => {
  const page = await open(view({ one_code: one({
    hidden: ["cloud"], places: { usb: { set: true, hidden: false, status: "ok", path: "E:\\" } },
  }) }));
  assert.equal(await page.extra("cloud").count(), 0);
  let asked = 0;
  page.on("dialog", () => { asked += 1; });
  page.once("dialog", (d) => d.dismiss());
  const hide = (id) => page.extra(id).getByRole("button", { name: /Don't show me this/ });
  await page.press(hide("usb"));
  assert.equal(asked, 1);
  assert.deepEqual(await page.calls(), [], "no was no");
  await page.press(hide("second_pc"));
  assert.equal(asked, 1, "nothing to ask about when it is off");
  await page.press(page.locator("#bk-show-hidden"));
  assert.deepEqual(await page.calls(), [
    ["hide_backup_option", { what: "second_pc", hide: true }],
    ["hide_backup_option", { what: "cloud", hide: false }]]);
  await page.close();
});

await check("the status line: the PC's warning, else one for a backup over 3 days old", async () => {
  const shown = async (extra, o) => {
    const page = await open(view({ ...extra, one_code: one(o) }));
    const said = (await page.locator("#bk-warn").textContent()).trim();
    const last = await page.locator("#bk-last").innerText();
    await page.close();
    return { said, last };
  };
  const old = { last_backup: { ok: true, name: FILE, at: NOW - 5 * 86400 } };
  assert.equal((await shown({}, { warning: "The backup was not copied to the USB drive." })).said,
    "The backup was not copied to the USB drive.");
  assert.match((await shown(old, {})).said, /more than 3 days old/);
  const checked = await shown(old, { last_ok_at: NOW - 7200 });
  assert.equal(checked.said, "", "a good check since is not a stale backup");
  assert.match(checked.last, /nothing had changed/);
});

await check("a waiting card is said and holds the other cards; a no is said after", async () => {
  let page = await open(view({ one_code: one({ card_waiting: "automatic backups" }) }));
  assert.match(await page.locator("#bk-card").innerText(), /Waiting for your approval/);
  assert.equal(await page.locator("#bk-auto").isDisabled(), true);
  assert.equal(await page.locator("#bk-one").isDisabled(), true);
  await page.close();
  page = await open(view({ one_code: one({
    last_card: { what: "automatic backups", outcome: "denied", at: NOW - 30 } }) }));
  assert.match(await page.locator("#bk-card").innerText(), /Nothing changed.*you said no/);
  await page.close();
});

await check("Keep this one, and the program files only when ticked", async () => {
  const page = await open(view({ one_code: one() }));
  const row = page.locator("#bk-list li").first();
  await page.press(row.getByRole("button", { name: "Keep this one" }));
  const texts = [];
  page.on("dialog", (d) => { texts.push(d.message()); d.accept(); });
  for (const tick of [false, true]) {
    await page.locator("#bk-program").setChecked(tick);
    await row.locator("input").fill(CODE);
    await page.press(row.getByRole("button", { name: "Restore…" }));
  }
  assert.deepEqual(await page.calls(), [["keep_backup", { name: FILE, on: true }],
    ["restore_backup", { name: FILE, code: CODE, program: false, permissions: false }],
    ["restore_backup", { name: FILE, code: CODE, program: true, permissions: false }]]);
  assert.ok(!/program files/.test(texts[0]) && /program files/.test(texts[1]), texts.join("|"));
  await page.close();

  const kept = await open(view({ one_code: one({ kept: [FILE] }) }));
  assert.equal(await kept.getByRole("button", { name: "Stop keeping" }).count(), 1);
  if (process.env.SHOT) await kept.locator("#backup").screenshot({ path: process.env.SHOT });
  await kept.close();
});

await check("vanished data and the three-monthly code check", async () => {
  const page = await open(view({ one_code: one({ data_shrunk: true, code_check_due: true }) }), {
    check_backup_code: [{ ok: true, message: "That code opens your newest backup." }],
  });
  page.on("dialog", (d) => d.accept());
  assert.match(await page.locator("#bk-check-line").innerText(), /three months/);
  await page.locator("#bk-check-code").fill(CODE);
  await page.press(page.locator("#bk-check"));
  assert.equal(await page.locator("#bk-check-code").inputValue(), "");
  await page.press(page.locator("#bk-shrunk"));
  assert.deepEqual(await page.calls(), [["check_backup_code", { code: CODE }],
    ["accept_backup_shrink", {}]]);
  await page.close();
});

await check("a lost key and vanished data each have their own words and button", async () => {
  const lostWords = "The key that opens your medical record is missing from this PC.";
  const shrunkWords = "Much less is there than before in your projects.";
  const lost = { lost: ["health.db"], lost_warning: lostWords };
  let page = await open(view({ one_code: one({ ...lost, warning: lostWords }) }));
  page.on("dialog", (d) => d.accept());
  assert.equal(await page.locator("#bk-shrunk").isVisible(), false);
  assert.equal(await page.locator("#bk-warn").isHidden(), true);
  assert.match(await page.locator("#bk-lost-row").innerText(), /medical record[^]*let it go/);
  await page.press(page.locator("#bk-lost"));
  assert.deepEqual(await page.calls(), [["accept_backup_loss", { what: ["health.db"] }]]);
  await page.close();
  page = await open(view({ one_code: one({ ...lost, data_shrunk: true,
    shrunk_warning: shrunkWords, warning: `${lostWords} ${shrunkWords}` }) }));
  const shrunk = await page.locator("#bk-shrunk-row").innerText();
  assert.match(shrunk, /projects[^]*I meant to remove it/);
  assert.ok(!/medical/.test(shrunk));
  assert.ok(!/projects/.test(await page.locator("#bk-lost-row").innerText()));
  await page.close();
});

await check("what no backup holds is shown in the PC's own words, and only when there is some", async () => {
  const words = "Not in your backups: custom voices. Copy anything you want to keep safe yourself.";
  let page = await open(view({ one_code: one(), not_inside: words }));
  assert.equal((await page.locator("#bk-not-inside").innerText()).trim(), words);
  await page.close();
  page = await open(view({ one_code: one() }));
  assert.equal(await page.locator("#bk-not-inside").isHidden(), true);
  await page.close();
});

await check("every new command is registered, allowed and declared", async () => {
  const lib = read("src-tauri/src/lib.rs");
  const build = read("src-tauri/build.rs");
  const surfaces = read("src-tauri/permissions/surfaces.toml");
  for (const cmd of ["new_backup_code", "confirm_backup_code", "set_backup_auto",
    "set_backup_place", "clear_backup_place", "hide_backup_option",
    "set_backup_before_update", "keep_backup", "check_backup_code",
    "accept_backup_shrink", "accept_backup_loss"]) {
    assert.ok(lib.includes(`backup::${cmd},`), `${cmd} in lib.rs`);
    assert.ok(build.includes(`"${cmd}",`), `${cmd} in build.rs`);
    assert.ok(surfaces.includes(`"allow-${cmd.replaceAll("_", "-")}",`), `${cmd} allowed`);
  }
});

await check("only the direction that raises a card is held on a stale link", async () => {
  const js = read("src/backup-settings.js");
  assert.match(js, /act\("set_backup_auto", \{ on \}, \{ card: on \}\)/);
  assert.match(js, /act\("confirm_backup_code", \{ code, replacing \}, \{ card: replacing \}\)/);
  for (const cmd of ["clear_backup_place", "hide_backup_option", "keep_backup",
    "set_backup_before_update", "new_backup_code"]) {
    const call = js.split(`act("${cmd}"`)[1].split(";")[0];
    assert.ok(!call.includes("card:"), `${cmd} must not be held: ${call}`);
  }
});

await browser.close(); close();

if (fails.length) {
  console.log(`\n${fails.length} failed: ${fails.join(", ")}`);
  process.exit(1);
}
console.log("\nOne code, daily backups and the extra places: drawn, held and hidden as decided");
