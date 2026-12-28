/**
 * The configurable shortcuts.
 *
 * This feature exists because a real machine refused `Alt+Space` — recent
 * Windows 11 hands it to Copilot — and the binding was a constant in Rust, so
 * the spotlight simply had no shortcut and nothing in the app could change it.
 *
 * Two things therefore have to be true, and the second is the one that is easy
 * to get wrong: the recorder has to capture what the fingers pressed, and the
 * UI has to distinguish SAVED from WORKING. A save that stored a combination
 * the OS then refused, reported as "Saved", is the same failure in a new place.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import * as K from "./uikit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");

const { base, close } = await K.serve();
const browser = await K.launch();
const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

const VIEW = { width: 760, height: 900 };
const open = (data = {}) => K.open(browser, base, "settings.html", data, VIEW);
const rows = (page) => page.evaluate(() =>
  [...document.querySelectorAll(".hotkey")].map((r) => ({
    name: r.querySelector(".hotkey-name").textContent,
    key: r.querySelector(".hotkey-key").textContent,
    state: r.querySelector(".hotkey-state").textContent,
    bound: r.dataset.bound,
  })));

/* ── It renders what Rust reports ────────────────────────────────────────── */

await check("every bindable action is listed", async () => {
  const page = await open();
  const list = await rows(page);
  await page.close();
  assert.equal(list.length, 11, `${list.length} rows, expected 11`);
  // "Look at this" (2026-09-29): the old "Attach a screen capture" key, renamed
  // (the owner's decision of 2026-09-28) - the same key, not a second one.
  const look = list.find((r) => r.name === "Look at this");
  assert.ok(look, "Look at this is not listed");
  assert.equal(look.key, "Alt + Shift + S");
  assert.ok(!list.some((r) => r.name === "Attach a screen capture"), "the old name is still listed");
  // Watch with me's own key ships off, like Live's.
  const watch = list.find((r) => r.name === "Start or stop Watch with me");
  assert.ok(watch, "Watch with me is not listed");
  assert.equal(watch.key, "Off - pick a key");
  assert.equal(list[0].name, "Show or hide the Atlas bar");
  assert.equal(list[0].key, "Alt + Space");
  // "Stop everything" (2026-09-25): listed like the others, so it can be
  // moved off Alt+Shift+X if something else on the PC needs that.
  const stop = list.find((r) => r.name === "Stop everything");
  assert.ok(stop, "Stop everything is not listed");
  assert.equal(stop.key, "Alt + Shift + X");
  // Talk-to-type (2026-09-28): listed and movable like the rest.
  const talk = list.find((r) => r.name === "Talk-to-type");
  assert.ok(talk, "Talk-to-type is not listed");
  assert.equal(talk.key, "Alt + Shift + T");
  // Clipboard history (Pillar 14B, 2026-10-17): the drawer Alt+Shift+C opens.
  // The key only OPENS it - whether anything is kept is the drawer's own
  // switch, off by default - so it can ship bound while keeping nothing.
  const clipboard = list.find((r) => r.name === "Clipboard history");
  assert.ok(clipboard, "Clipboard history is not listed");
  assert.equal(clipboard.key, "Alt + Shift + C");
  assert.equal(clipboard.state, "working");
});

await check("talk-to-type is the one action that reads key-up, and Stop everything ends it", async () => {
  const lib = read("src-tauri/src/lib.rs");
  const handler = lib.slice(lib.indexOf(".with_handler(move |app, shortcut, event|"));
  const talk = handler.indexOf("talk_type::on_hotkey(app, event.state() == ShortcutState::Pressed)");
  const pressedOnly = handler.indexOf("if event.state() != ShortcutState::Pressed");
  assert.ok(talk > 0, "the handler does not hand key-up to talk-to-type");
  assert.ok(pressedOnly > talk, "every other action must still ignore key-up, after talk-to-type is handed both");
  const rs = read("src-tauri/src/commands.rs");
  const stopNow = rs.slice(rs.indexOf("pub fn stop_everything_now("));
  const body = stopNow.slice(0, stopNow.indexOf("\n}\n"));
  assert.match(body, /crate::talk_type::stop\(app\)/);
  // And the OTHER microphone this app can have open. The hotkey used to close
  // talk-to-type's only, so pressing it while the owner held the mic button
  // left the cpal stream running until they let go (voice.rs
  // `stop_push_to_talk`). Both stops must come before the backend is asked,
  // so a PC whose Jarvis is down still closes its microphones.
  assert.match(body, /crate::voice::stop_push_to_talk\(app\)/,
    "Stop everything no longer closes a push-to-talk microphone");
  const stopAt = body.indexOf("stop_push_to_talk(app)");
  // The microphones close in the first few lines, before the event broadcast,
  // and the PC is only asked at the very end of the body
  // (`post_stop_all(&handle)`), so a stop that ended up after the request
  // would put this index past the spawn.
  const spawnAt = body.indexOf("tauri::async_runtime::spawn");
  assert.ok(stopAt > 0 && spawnAt > stopAt,
    "the microphone must close before the PC is asked, not after it answers");
});

await check("Stop everything is in the tray menu too, the same command, never greyed", async () => {
  // Continuity audit 2026-09-26: a mouse, or a key another program holds.
  const tray = read("src-tauri/src/tray.rs");
  assert.match(tray, /ID_STOP_EVERYTHING => commands::stop_everything_now\(app\)/);
  const row = tray.slice(tray.indexOf("let stop_everything = MenuItem::with_id("));
  assert.match(row.slice(0, 300), /"Stop everything",\s*true,\s*accel\(app, "stop_everything"\)/);
  const menu = tray.slice(tray.indexOf("let menu = Menu::with_items"), tray.indexOf("app.state::<TrayHandles>"));
  assert.match(menu, /&stop_everything,/, "the row is built but not in the menu");
  // It is never disabled afterwards either.
  assert.doesNotMatch(tray, /stop_everything\.set_enabled/);
  // And Settings' promise about the tray is true of what it names.
  const html = read("src/settings.html");
  assert.doesNotMatch(html, /Everything here is also in the tray menu/);
  assert.match(html.replace(/\s+/g, " "),
    /The Atlas bar, the widget, the floating face and Stop everything are also in the tray menu\./);
  for (const id of ["toggle_quickbar", "toggle_widget", "stop_everything", "toggle_floating",
    // These two shipped unbound, so their rows printed nothing about them at
    // all; the tray is where most people learn a key exists (click audit,
    // 2026-10-08).
    "toggle_live", "toggle_watch"]) {
    assert.match(tray, new RegExp(`accel\\(app, "${id}"\\)`), `${id} has no tray row`);
  }
  // And the rows FOLLOW a rebind. The menu is built once, so a key changed in
  // Settings used to leave the row advertising the one the owner had replaced -
  // while the hover tooltip, rebuilt live, showed the new one.
  assert.match(tray, /pub fn hotkeys_changed\(app: &AppHandle\)/,
    "nothing re-labels the tray rows after a rebind");
  for (const id of ["stop_everything", "toggle_quickbar", "toggle_widget", "toggle_floating",
    "toggle_live", "toggle_watch"]) {
    assert.match(tray.slice(tray.indexOf("pub fn hotkeys_changed")),
      new RegExp(`\\("${id}", &rows\\.`), `${id} is not re-labelled`);
  }
  // A row must not print a key the OS REFUSED, which is the same promise from
  // the other side ("a tray advertising Alt+Space after PowerToys took it points
  // the owner at the one key that cannot work"). The re-label reads what was
  // actually registered.
  assert.match(tray.slice(tray.indexOf("pub fn hotkeys_changed")), /HotkeyState.*snapshot\(\)/s,
    "the re-label does not check which keys the OS accepted");
  const hk = read("src-tauri/src/hotkeys.rs");
  // The re-label must NOT run from `apply()`. `apply()` also runs during setup,
  // before the event loop is turning, and touching the native menu from there
  // HANGS the main thread: the app came up with its windows, registered its
  // hotkeys, and never reached the line that starts the backend (found
  // 2026-10-08 by running the built app with its output captured). It is done
  // from the two commands instead, deferred to the loop.
  const applyBody = hk.slice(hk.indexOf("pub fn apply("), hk.indexOf("fn relabel_tray("));
  assert.doesNotMatch(applyBody, /crate::tray::hotkeys_changed/,
    "apply() touches the tray menu again, which hangs setup before the backend starts");
  assert.match(hk, /fn relabel_tray\(app: &AppHandle\)[\s\S]{0,400}?run_on_main_thread/,
    "the tray re-label must be deferred to the event loop");
  for (const cmd of ["set_hotkeys", "reset_hotkeys"]) {
    const body = hk.slice(hk.indexOf(`pub fn ${cmd}(`));
    let own = body.slice(0, body.indexOf("\n}"));
    // Either re-labels itself, or hands the whole write to save(), which must.
    if (/\bsave\(&app,/.test(own)) {
      const save = hk.slice(hk.indexOf("\nfn save("));
      own = save.slice(0, save.indexOf("\n}"));
    }
    assert.match(own, /relabel_tray\((&)?app\)/,
      `${cmd} never re-labels the tray`);
  }
});

await check("Stop everything says the same sentences as the phone's button", async () => {
  // Continuity audit 2026-09-26, #5: they had drifted apart ("Jarvis" / "The
  // PC", and the phone put the raw network text on screen).
  const rs = read("src-tauri/src/commands.rs");
  const kt = readFileSync(join(HERE, "..", "..",
    "jarvis-client/app/src/main/java/com/jarvis/client/net/StopEverything.kt"), "utf8");
  for (const [rust, kotlin] of [["STOP_SPEECH", "SPEECH"], ["STOP_PC_SILENT", "PC_SILENT"],
    ["STOP_NOT_REACHED", "NOT_REACHED"]]) {
    const a = rs.match(new RegExp(`pub const ${rust}: &str = "([^"]+)";`));
    const b = kt.match(new RegExp(`const val ${kotlin} = "([^"]+)"`));
    assert.ok(a && b, `${rust} / ${kotlin} not found`);
    assert.equal(a[1], b[1], `${rust} differs from the phone's ${kotlin}`);
  }
  // The PC not answering: the plain words, never the address or the library's text.
  const post = rs.slice(rs.indexOf("async fn post_stop_all("));
  assert.match(post.slice(0, post.indexOf("\n}\n")), /plain_errors::unreachable_words\(e\.is_connect\(\), e\.is_timeout\(\)\)/);
  assert.match(kt, /is ApiError\.Unreachable -> problem\(error\)\?\.text/);
});

await check("the Rust list and this stand-in agree", async () => {
  // hotkeys.rs ACTIONS is the truth; the stand-in above is what every
  // Settings test renders. A new action added to one and not the other
  // would test a Settings page the app never shows.
  const all = read("src-tauri/src/hotkeys.rs");
  const at = all.indexOf("pub const ACTIONS");
  const rs = all.slice(at, all.indexOf("\n];", at));
  const ids = [...rs.matchAll(/\bid: "([a-z_]+)",/g)].map((m) => m[1]);
  assert.deepEqual(ids, K.HOTKEYS.map((h) => h.id));
  const defaults = [...rs.matchAll(/default: "([^"]*)",/g)].map((m) => m[1]);
  assert.deepEqual(defaults, K.HOTKEYS.map((h) => h.default));
});

await check("Jarvis Live's key is off until picked, can be picked, and turned off again (owner, 2026-09-28)", async () => {
  const page = await open();
  let live = (await rows(page)).find((r) => r.name === "Start or end Jarvis Live");
  assert.ok(live, "the Live key is not listed");
  assert.equal(live.key, "Off - pick a key");
  assert.equal(live.state, "off", `said "${live.state}"`);
  assert.doesNotMatch(live.state, /another app|different key|not bound/i);
  const hint = await page.locator(".hotkey").filter({ hasText: "Start or end Jarvis Live" })
    .locator(".hotkey-hint").innerText();
  assert.match(hint, /Alt\+Shift\+L/, "the hint does not suggest Alt+Shift+L");
  // Saving the others with it off says all of them bound - off is not refused.
  await page.locator("#save-hotkeys").click();
  await page.waitForTimeout(200);
  assert.match(await page.locator("#hotkey-status").innerText(), /all of them bound/i);
  // Pick Alt+Shift+L.
  await page.locator(".hotkey").filter({ hasText: "Start or end Jarvis Live" }).locator(".hotkey-key").click();
  await page.keyboard.press("Alt+Shift+L");
  await page.locator("#save-hotkeys").click();
  await page.waitForTimeout(200);
  live = (await rows(page)).find((r) => r.name === "Start or end Jarvis Live");
  assert.equal(live.key, "Alt + Shift + L");
  assert.equal(live.state, "working");
  // Turn it off again.
  const off = page.locator(".hotkey").filter({ hasText: "Start or end Jarvis Live" }).locator(".hotkey-off");
  assert.equal(await off.count(), 1, "no Turn off button once a key is picked");
  await off.click();
  await page.locator("#save-hotkeys").click();
  await page.waitForTimeout(200);
  live = (await rows(page)).find((r) => r.name === "Start or end Jarvis Live");
  const saved = await page.evaluate(() => window.__calls.filter((c) => c[0] === "set_hotkeys").pop());
  await page.close();
  assert.equal(live.key, "Off - pick a key");
  assert.equal(saved[1].bindings.toggle_live, "", "turning it off did not save a blank key");
  // No other row gets a Turn off button (their keys ship on).
  // And the key does what it says: lib.rs hands it to live::toggle as "hotkey".
  const lib = read("src-tauri/src/lib.rs");
  assert.match(lib, /"toggle_live" => crate::live::toggle\(app, "hotkey"\)/);
  const liveRs = read("src-tauri/src/live.rs");
  const toggle = liveRs.slice(liveRs.indexOf("pub fn toggle(app: &AppHandle"));
  assert.match(toggle.slice(0, 900), /stop\(&app, "owner"\)/);
  assert.match(toggle.slice(0, 900), /start\(&app, Some\(by\), None\)/);
});

await check("Win is shown as Win, not Super", async () => {
  // The accelerator syntax says `Super`; the key on the keyboard says Windows.
  const page = await open();
  const list = await rows(page);
  await page.close();
  const clip = list.find((r) => r.name === "Attach the clipboard");
  assert.equal(clip.key, "Win + Shift + J", `shown as "${clip.key}"`);
});

/* ── Saved is not the same as working ────────────────────────────────────── */

await check("a refused binding says so, and does not say working", async () => {
  const page = await open({
    hotkeys: K.HOTKEYS.map((h) =>
      h.id === "toggle_quickbar"
        ? { ...h, registered: false, error: "HotKey already registered" }
        : h),
  });
  const list = await rows(page);
  await page.close();
  const summon = list.find((r) => r.name === "Show or hide the Atlas bar");
  assert.equal(summon.bound, "false");
  assert.match(summon.state, /in use/i, `said "${summon.state}"`);
  assert.doesNotMatch(summon.state, /working/i);
});

await check("a row Jarvis itself blanked does not blame another app for it (Opus 5.5 re-check, 2026-09-27)", async () => {
  // hotkeys.rs's own `apply()` blanks a default that lost a clash to
  // another action's saved key - `toggle_floating`'s real shipped case,
  // since the owner long ago moved Quick note onto that same combination.
  // The startup toast already stopped blaming "another application" for
  // this (finding #7); this row had not been touched and still said "in
  // use by another app", which is Jarvis's OWN doing, not another
  // program's.
  const page = await open({
    hotkeys: K.HOTKEYS.map((h) =>
      h.id === "toggle_floating"
        ? { ...h, accelerator: "", registered: false,
            error: "`Alt+Shift+F` is already Quick note's own key. Give this one a different one in Settings." }
        : h),
  });
  const list = await rows(page);
  await page.close();
  const face = list.find((r) => r.name === "Show or hide the floating face");
  assert.equal(face.bound, "false");
  assert.doesNotMatch(face.state, /another app/i, `said "${face.state}"`);
  assert.match(face.state, /different key/i, `said "${face.state}"`);
});

await check("saving a combination the OS refuses does not report success", async () => {
  // The exact failure this whole feature is meant to end: the app telling you
  // a shortcut is set when the OS never took it.
  const page = await open({ refuse: ["Control+Alt+K"] });
  await page.locator(".hotkey-key").first().click();
  await page.keyboard.press("Control+Alt+K");
  await page.locator("#save-hotkeys").click();
  await page.waitForTimeout(250);
  const status = await page.locator("#hotkey-status").innerText();
  const tone = await page.locator("#hotkey-status").getAttribute("data-tone");
  await page.close();
  assert.match(status, /still held by another application/i, `said "${status}"`);
  assert.equal(tone, "bad", "a refused binding was reported in the success tone");
});

await check("saving a combination the OS takes reports it bound", async () => {
  const page = await open();
  await page.locator(".hotkey-key").first().click();
  await page.keyboard.press("Control+Alt+J");
  await page.locator("#save-hotkeys").click();
  await page.waitForTimeout(250);
  const status = await page.locator("#hotkey-status").innerText();
  const list = await rows(page);
  await page.close();
  assert.match(status, /all of them bound/i, `said "${status}"`);
  assert.equal(list[0].key, "Ctrl + Alt + J");
});

/* ── The recorder ────────────────────────────────────────────────────────── */

await check("recording captures the chord, not the letter", async () => {
  const page = await open();
  const first = page.locator(".hotkey-key").first();
  await first.click();
  assert.equal(await first.getAttribute("data-recording"), "true",
    "clicking the field did not start recording");
  await page.keyboard.press("Alt+Shift+G");
  await page.waitForTimeout(150);
  const list = await rows(page);
  await page.close();
  assert.equal(list[0].key, "Alt + Shift + G");
});

await check("Escape cancels without changing anything", async () => {
  const page = await open();
  const before = (await rows(page))[0].key;
  await page.locator(".hotkey-key").first().click();
  await page.keyboard.press("Escape");
  await page.waitForTimeout(150);
  const after = (await rows(page))[0].key;
  const recording = await page.locator(".hotkey-key").first().getAttribute("data-recording");
  await page.close();
  assert.equal(after, before, "Escape changed the binding");
  assert.equal(recording, "false", "Escape left the field still recording");
});

await check("a bare key is refused at the keystroke", async () => {
  // Rust refuses it too, and Rust is the authority — but a global binding with
  // no modifier swallows that key everywhere, including in this very field, so
  // the user needs to know before they press Save rather than after.
  const page = await open();
  await page.locator(".hotkey-key").first().click();
  await page.keyboard.press("G");
  await page.waitForTimeout(150);
  const status = await page.locator("#hotkey-status").innerText();
  // Still listening, deliberately: the user pressed something that cannot be
  // bound, so the field says why and waits for another attempt rather than
  // closing and making them click back into it.
  const still = await page.locator(".hotkey-key").first().getAttribute("data-recording");
  await page.keyboard.press("Escape");
  await page.waitForTimeout(120);
  const list = await rows(page);
  await page.close();
  assert.match(status, /needs a modifier/i, `said "${status}"`);
  assert.equal(still, "true", "a rejected keystroke ended the recording");
  assert.equal(list[0].key, "Alt + Space", "the bare key was accepted anyway");
});

await check("holding only modifiers records nothing yet", async () => {
  const page = await open();
  await page.locator(".hotkey-key").first().click();
  await page.keyboard.down("Alt");
  await page.keyboard.down("Shift");
  await page.waitForTimeout(120);
  const recording = await page.locator(".hotkey-key").first().getAttribute("data-recording");
  await page.keyboard.up("Shift");
  await page.keyboard.up("Alt");
  await page.close();
  assert.equal(recording, "true", "a modifier alone was taken as a complete chord");
});

/* ── A rejected save changes nothing ─────────────────────────────────────── */

await check("a duplicate is refused and the old bindings survive", async () => {
  const page = await open();
  // Put the widget toggle onto the summon combination.
  await page.locator(".hotkey-key").nth(4).click();
  await page.keyboard.press("Alt+Space");
  await page.waitForTimeout(120);
  await page.locator("#save-hotkeys").click();
  await page.waitForTimeout(250);
  const status = await page.locator("#hotkey-status").innerText();
  await page.close();
  assert.match(status, /both/i, `said "${status}"`);
  assert.match(status, /[Nn]othing was changed/, "did not say the save was a no-op");
});

await check("Reset puts the shipped combinations back", async () => {
  const page = await open();
  await page.locator(".hotkey-key").first().click();
  await page.keyboard.press("Control+Alt+Q");
  await page.locator("#save-hotkeys").click();
  await page.waitForTimeout(200);
  await page.locator("#reset-hotkeys").click();
  await page.waitForTimeout(200);
  const list = await rows(page);
  await page.close();
  assert.equal(list[0].key, "Alt + Space");
});

/* ── Accessibility ───────────────────────────────────────────────────────── */

await check("each field says which action it belongs to", async () => {
  const page = await open();
  const labels = await page.evaluate(() =>
    [...document.querySelectorAll(".hotkey-key")].map((b) => b.getAttribute("aria-label")));
  await page.close();
  // Without this every one of the five announces as a bare combination.
  assert.ok(labels.every((l) => l && l.length > 12), `got ${JSON.stringify(labels)}`);
  assert.match(labels[0], /Show or hide the Atlas bar/);
});

await check("a refused row is not marked by colour alone", async () => {
  const page = await open({
    hotkeys: K.HOTKEYS.map((h) =>
      h.id === "toggle_quickbar" ? { ...h, registered: false, error: "taken" } : h),
  });
  const styles = await page.evaluate(() => {
    const rows = [...document.querySelectorAll(".hotkey")];
    const pick = (bound) => {
      const el = rows.find((r) => r.dataset.bound === bound).querySelector(".hotkey-key");
      return getComputedStyle(el).borderTopStyle;
    };
    return { bad: pick("false"), good: pick("true") };
  });
  await page.close();
  assert.notEqual(styles.bad, styles.good,
    "refused and working rows differ only in hue");
});

/* ── Controls ────────────────────────────────────────────────────────────── */

await check("CONTROL: Rust refuses a modifier-less binding too", async () => {
  // The page check is a courtesy. This is the one that matters, because a
  // page can be bypassed and the consequence is unrecoverable from inside
  // the app.
  const rust = read("src-tauri/src/hotkeys.rs");
  assert.match(rust, /shortcut\.mods\.is_empty\(\)/, "Rust does not check for a modifier");
  assert.match(rust, /fn validate/, "Rust does not validate the set");
  assert.match(rust, /validate\(&next\)\?;\s*\n\s*persist/,
    "validation does not happen before the write");
});

await check("CONTROL: the handler resolves against live bindings", async () => {
  // Comparing against values captured at startup is correct until the first
  // rebind, after which the OLD combination still fires the action.
  const lib = read("src-tauri/src/lib.rs");
  assert.match(lib, /hotkeys::action_for\(app, shortcut\)/,
    "the shortcut handler still matches on startup snapshots");
  assert.ok(!/let toggle = hotkeys\.toggle_quickbar/.test(lib),
    "the old captured-shortcut dispatch is still there");
});

await check("CONTROL: the page still works when nothing is refused", async () => {
  const page = await open();
  const list = await rows(page);
  assert.deepEqual(page.__errors, [], page.__errors.join(" | "));
  await page.close();
  // Jarvis Live's key ships off (the owner's decision of 2026-09-28): it
  // says "off", and every key that ships on is working.
  // Watch with me's key ships off too (the design, 2026-09-28).
  const OFF = ["Start or end Jarvis Live", "Start or stop Watch with me"];
  const on = list.filter((r) => !OFF.includes(r.name));
  assert.equal(on.length, list.length - OFF.length);
  assert.ok(on.every((r) => r.bound === "true"));
  assert.ok(on.every((r) => /working/i.test(r.state)));
  for (const name of OFF) assert.equal(list.find((r) => r.name === name).state, "off");
});

/* ── R6: the Alt+Space startup row and its one-click re-claim ───────────── */

await check("Alt+Space held after the retries is said in plain words", async () => {
  const page = await open({
    altSpace: {
      registered: false, attempts: 3, accelerator: "Alt+Space",
      reason: "HotKey already registered",
    },
  });
  const row = await page.evaluate(() => {
    const button = document.getElementById("reclaim-alt-space");
    return {
      line: document.getElementById("alt-space-state").textContent,
      hidden: button.hidden,
      label: button.textContent.trim(),
    };
  });
  assert.match(row.line, /currently held by another program/i, row.line);
  // The honest retry count, not just "in use": the startup watcher really
  // tried 2 s / 6 s / 15 s and the page says so.
  assert.match(row.line, /retried 3 times/, row.line);
  assert.equal(row.hidden, false, "the Re-claim button is missing");
  assert.equal(row.label, "Re-claim Alt+Space");
  assert.deepEqual(page.__errors, [], page.__errors.join(" | "));
  await page.close();
});

await check("Re-claim asks Rust exactly once and shows the state it returned", async () => {
  const page = await open({
    altSpace: {
      registered: false, attempts: 3, accelerator: "Alt+Space",
      reason: "HotKey already registered",
    },
    reclaimAltSpace: {
      registered: true, attempts: 3, accelerator: "Alt+Space", reason: "",
    },
  });
  await page.evaluate(() => document.getElementById("reclaim-alt-space").click());
  await page.waitForFunction(
    () => /Alt\+Space is working/.test(
      document.getElementById("alt-space-state").textContent),
    { timeout: 5000 },
  );
  const after = await page.evaluate(() => ({
    line: document.getElementById("alt-space-state").textContent,
    buttonHidden: document.getElementById("reclaim-alt-space").hidden,
    calls: window.__calls.filter((call) => call[0] === "reclaim_alt_space").length,
  }));
  assert.match(after.line, /Alt\+Space is working/, after.line);
  assert.equal(after.buttonHidden, true,
    "the button must go away once the key is really ours");
  assert.equal(after.calls, 1, `the page asked Rust ${after.calls} times`);
  assert.deepEqual(page.__errors, [], page.__errors.join(" | "));
  await page.close();
});

await check("an already-working Alt+Space offers no button and claims nothing", async () => {
  const page = await open();
  const row = await page.evaluate(() => ({
    line: document.getElementById("alt-space-state").textContent,
    hidden: document.getElementById("reclaim-alt-space").hidden,
  }));
  assert.match(row.line, /Alt\+Space is working/, row.line);
  assert.equal(row.hidden, true, "a working key still shows a Re-claim button");
  await page.close();
});

await browser.close();
close();
console.log(fails.length ? `\n${fails.length} failed: ${fails.join(", ")}` : "\nthe shortcuts hold");
process.exit(fails.length ? 1 : 0);
