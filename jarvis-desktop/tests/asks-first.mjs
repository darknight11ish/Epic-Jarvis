/**
 * "What asks first" on the desktop (the owner's decisions of 2026-09-26,
 * after the approvals audit; JARVIS-API.md section 32; src/asks-first.js,
 * src/asks-first-settings.js, src-tauri/src/asks_first.rs).
 *
 * What must hold:
 * - the words are the PC's own, word for word (tests/fixtures/
 *   asks-first-cases.json, made by the real jarvis_asks_first.py), and the
 *   phone's net/AsksFirst.kt says the same;
 * - Settings shows every group and row the PC sends, in its order;
 * - "Ask me first" is offered on the short safe list only; checking it
 *   (stricter) is sent at once, even on a stale link; unchecking it (looser)
 *   is sent only from the PC, on a live link, when no other loosening card
 *   waits - and while its card waits the switch stays on and says so;
 * - "Lights, plugs and fans without a card": ON is held on a stale link,
 *   OFF never is;
 * - CONTROL: the three commands sit with the Settings window only, Rust
 *   refuses an action off the list, and nothing in the app approves a card.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import {
  DETAIL,
  GITHUB_MODE,
  GITHUB_MODE_EFFECT,
  GITHUB_MODE_TITLE,
  GITHUB_MODE_WHERE,
  GITHUB_TOOLS_GROUP,
  GITHUB_TOOLS_GROUP_TITLE,
  githubGroupRow,
  githubGroupSwitchView,
  githubModeRow,
  githubModeSwitchView,
  githubPrefSwitchView,
  LIGHTS_DETAIL,
  LIGHTS_LABEL,
  LIGHTS_WAITING,
  lightsView,
  LOCKDOWN_ACTION,
  LOCKDOWN_BAR_LABEL,
  LOCKDOWN_BAR_LINE,
  LOCKDOWN_DETAIL,
  LOCKDOWN_LABEL,
  LOCKDOWN_OFF_LABEL,
  LOCKDOWN_OFF_SAYS,
  LOCKDOWN_ON_LABEL,
  LOCKDOWN_ON_SAYS,
  LOCKDOWN_PC_ONLY,
  LOCKDOWN_ROW_NOTE,
  LOCKDOWN_WAITING,
  lockdownView,
  MISSING,
  NOT_HERE,
  ONE_AT_A_TIME,
  PHONE_LOOSEN,
  readAsksFirst,
  rowLine,
  SWITCH_LABEL,
  SWITCHABLE,
  switchView,
  TITLE,
  TOOLS_DETAIL,
  TOOLS_LABEL,
  TOOLS_PC_ONLY,
  TOOLS_SWITCHABLE,
  toolGroupsView,
  toolSwitchView,
  pickedToolsView,
  notSwitchableView,
  vaultSwitchView,
  WAITING,
  APP_NOTES_MODES,
  APP_NOTES_NONE,
  APP_NOTES_LOCKED,
  BROWSER_LOCKED,
  appNotesView,
  readAppNotes,
} from "../src/asks-first.js";
import * as K from "./uikit.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const read = (p) => readFileSync(join(HERE, "..", p), "utf8");
const CASES = JSON.parse(read("tests/fixtures/asks-first-cases.json"));
const C = CASES.cases;
const Wd = CASES.words;

const fails = [];
const check = async (name, fn) => {
  try { await fn(); console.log(`ok    ${name}`); }
  catch (e) { fails.push(name); console.log(`FAIL  ${name}\n      ${e.message}`); }
};

/* ── The words ────────────────────────────────────────────────────────── */

await check("the words are the PC's own, and the phone says the same", async () => {
  assert.equal(TITLE, Wd.title);
  assert.equal(DETAIL, Wd.detail);
  assert.equal(MISSING, Wd.missing);
  assert.equal(SWITCH_LABEL, Wd.switch_label);
  assert.equal(WAITING, Wd.waiting);
  assert.equal(PHONE_LOOSEN, Wd.phone_loosen);
  assert.equal(LIGHTS_LABEL, Wd.lights_label);
  assert.equal(LIGHTS_DETAIL, Wd.lights_detail);
  assert.equal(LIGHTS_WAITING, Wd.lights_waiting);
  assert.deepEqual([...SWITCHABLE], CASES.switchable);
  assert.deepEqual([...TOOLS_SWITCHABLE], CASES.tools_switchable);
  assert.equal(TOOLS_LABEL, Wd.tools_label);
  assert.equal(TOOLS_DETAIL, Wd.tools_detail);
  assert.equal(TOOLS_PC_ONLY, Wd.tools_pc_only);
  // The master GitHub group switch (2026-11-10): its id and fallback title are
  // the PC's own words, and it is a separate object, never a per-tool item.
  assert.equal(GITHUB_TOOLS_GROUP, Wd.github_group);
  assert.equal(GITHUB_TOOLS_GROUP_TITLE, Wd.github_group_title);
  const html = read("src/settings.html");
  assert.ok(html.includes(`<h2>${TITLE}</h2>`), "the heading");
  assert.ok(html.includes(DETAIL), "the note under the heading");
  const kt = read("../jarvis-client/app/src/main/java/com/jarvis/client/net/AsksFirst.kt")
    .replace(/"\s*\+\s*\n\s*"/g, "");
  for (const w of [TITLE, DETAIL, MISSING, SWITCH_LABEL, WAITING, PHONE_LOOSEN, LIGHTS_LABEL,
    LIGHTS_DETAIL, LIGHTS_WAITING]) {
    assert.ok(kt.includes(JSON.stringify(w).slice(1, -1)), `the phone says: ${w.slice(0, 50)}`);
  }
});

await check("Lockdown's words are the PC's own, and the phone says the same", async () => {
  assert.equal(LOCKDOWN_ACTION, Wd.lockdown_action);
  assert.equal(LOCKDOWN_LABEL, Wd.lockdown_label);
  assert.equal(LOCKDOWN_DETAIL, Wd.lockdown_detail);
  assert.equal(LOCKDOWN_ON_SAYS, Wd.lockdown_on_says);
  assert.equal(LOCKDOWN_OFF_SAYS, Wd.lockdown_off_says);
  assert.equal(LOCKDOWN_ON_LABEL, Wd.lockdown_on_label);
  assert.equal(LOCKDOWN_OFF_LABEL, Wd.lockdown_off_label);
  assert.equal(LOCKDOWN_PC_ONLY, Wd.lockdown_pc_only);
  assert.equal(LOCKDOWN_WAITING, Wd.lockdown_waiting);
  assert.equal(LOCKDOWN_ROW_NOTE, Wd.lockdown_row_note);
  const kt = read("../jarvis-client/app/src/main/java/com/jarvis/client/net/AsksFirst.kt")
    .replace(/"\s*\+\s*\n\s*"/g, "");
  for (const w of [LOCKDOWN_LABEL, LOCKDOWN_DETAIL, LOCKDOWN_ON_SAYS, LOCKDOWN_OFF_SAYS,
    LOCKDOWN_ON_LABEL, LOCKDOWN_PC_ONLY, LOCKDOWN_WAITING, LOCKDOWN_BAR_LABEL]) {
    assert.ok(kt.includes(JSON.stringify(w).slice(1, -1)), `the phone says: ${w.slice(0, 50)}`);
  }
  const html = read("src/index.html");
  assert.ok(html.includes(`>${LOCKDOWN_BAR_LABEL}</strong>`) && html.includes(`>${LOCKDOWN_BAR_LINE}</span>`),
    "the bar's strip");
});

await check("Lockdown: ON at once, never held; OFF only from the PC, live, one card", async () => {
  const off = readAsksFirst(C.pc_shipped).lockdown;
  const v0 = lockdownView(off, false);
  assert.deepEqual(v0.button, { label: LOCKDOWN_ON_LABEL, ask: true, disabled: false },
    "turning it on is never held on a stale link");
  assert.deepEqual(v0.lines, [LOCKDOWN_OFF_SAYS]);
  const pcOn = readAsksFirst(C.pc_lockdown_on);
  const v1 = lockdownView(pcOn.lockdown, true);
  assert.deepEqual(v1.button, { label: LOCKDOWN_OFF_LABEL, ask: false, disabled: false });
  assert.equal(v1.lines[0], LOCKDOWN_ON_SAYS);
  assert.equal(lockdownView(pcOn.lockdown, false).button.disabled, true, "OFF is held on a stale link");
  const phoneOn = readAsksFirst(C.phone_lockdown_on);
  const v2 = lockdownView(phoneOn.lockdown, true);
  assert.equal(v2.button, null, "not from the PC: no way to turn it off here");
  assert.ok(v2.lines.includes(LOCKDOWN_PC_ONLY));
  const waiting = readAsksFirst(C.pc_lockdown_off_card_waiting);
  const v3 = lockdownView(waiting.lockdown, true);
  assert.equal(v3.button.disabled, true, "its card waits");
  assert.ok(v3.lines.includes(LOCKDOWN_WAITING));
  const cal = pcOn.groups[0].rows.find((r) => r.action === "calendar_read");
  assert.equal(cal.lockdown, true);
  assert.ok(cal.note.includes(LOCKDOWN_ROW_NOTE));
  assert.equal(switchView(cal, pcOn, true).disabled, true, "nothing loosens while it is on");
  assert.ok(!switchView(cal, pcOn, true).lines.includes(NOT_HERE), "Lockdown, not 'not the PC'");
  const phoneCal = readAsksFirst(C.phone_lockdown_on).groups[0].rows.find((r) => r.action === "calendar_read");
  assert.ok(!phoneCal.note.includes(PHONE_LOOSEN), "no 'use the PC to loosen' while Lockdown is on");
  assert.equal(lockdownView(null, true).show, false, "an older PC: nothing shown");
});

await check("readAsksFirst reads every real answer, and an older PC says so", async () => {
  for (const [name, raw] of Object.entries(C)) {
    const v = readAsksFirst(raw);
    assert.equal(v.available, true, name);
    assert.deepEqual(v.groups.map((g) => g.title), raw.groups.map((g) => g.title), name);
    assert.deepEqual(v.groups.flatMap((g) => g.rows.map((r) => r.id)),
      raw.groups.flatMap((g) => g.rows.map((r) => r.id)), name);
    const withSwitch = v.groups.flatMap((g) => g.rows).filter((r) => r.switch).map((r) => r.action);
    assert.ok(withSwitch.every((a) => SWITCHABLE.includes(a)), `${name}: switches only on the list`);
  }
  assert.equal(readAsksFirst({ available: false, why: "x" }).why, "x");
  assert.equal(readAsksFirst(null).why, MISSING);
  const forged = readAsksFirst({ groups: [{ title: "t", rows: [
    { id: "send_email", action: "send_email", title: "Send", says: "x", switch: { asks: true } }] }] });
  assert.equal(forged.groups[0].rows[0].switch, null, "a switch on an action off the list is dropped");
});

await check("the switch: stricter always, looser only from the PC, live, one card at a time", async () => {
  const pc = readAsksFirst(C.pc_shipped);
  const cal = pc.groups[0].rows.find((r) => r.action === "calendar_read");
  const sw = switchView(cal, pc, true);
  assert.deepEqual(sw, { checked: false, disabled: false, lines: [], loosens: false },
    "shipped: goes ahead without asking; checking it makes it stricter");
  assert.equal(switchView(cal, pc, false).disabled, false, "stricter is never held on a stale link");
  const strict = readAsksFirst(C.pc_stricter_lights_on);
  const cal2 = strict.groups[0].rows.find((r) => r.action === "calendar_read");
  assert.equal(switchView(cal2, strict, true).disabled, false, "on the PC, a live link: may loosen");
  assert.equal(switchView(cal2, strict, false).disabled, true, "a stale link: loosening is held");
  const phone = readAsksFirst(C.phone_cards_waiting);
  const cal3 = phone.groups[0].rows.find((r) => r.action === "calendar_read");
  const w = switchView(cal3, phone, true);
  assert.equal(w.checked, true, "its card waits: still asks");
  assert.equal(w.disabled, true);
  assert.deepEqual(w.lines, [WAITING]);
  const joplin = phone.groups[1].rows.find((r) => r.action === "create_joplin_note");
  assert.equal(switchView(joplin, phone, true).disabled, true, "not from the PC: cannot loosen");
  assert.ok(switchView(joplin, phone, true).lines.includes(NOT_HERE));
  const send = pc.groups.flatMap((g) => g.rows).find((r) => r.id === "send_email");
  assert.equal(switchView(send, pc, true), null, "sending email has no switch");
  assert.ok(rowLine(send).startsWith("Send an email - "));
});

await check("the tool switch: ON held on a stale link and off the PC, OFF never, one at a time", async () => {
  const shipped = readAsksFirst(C.pc_shipped);
  const cal = shipped.tools.items.find((i) => i.id === "calendar_read");
  assert.deepEqual(toolSwitchView(cal, shipped.tools, true),
    { checked: false, disabled: false, lines: [] }, "shipped: not offered, may turn it on");
  assert.equal(toolSwitchView(cal, shipped.tools, false).disabled, true,
    "turning it ON is held on a stale link");
  const onPc = readAsksFirst(C.pc_stricter_lights_on);
  const calOn = onPc.tools.items.find((i) => i.id === "calendar_read");
  assert.equal(calOn.on, true);
  assert.equal(toolSwitchView(calOn, onPc.tools, false).disabled, false,
    "already offered: turning it OFF is never held");
  const phone = readAsksFirst(C.phone_cards_waiting);
  const calPhone = phone.tools.items.find((i) => i.id === "calendar_read");
  assert.equal(toolSwitchView(calPhone, phone.tools, true).disabled, true,
    "not from the PC: cannot turn it on");
  assert.ok(toolSwitchView(calPhone, phone.tools, true).lines.includes(TOOLS_PC_ONLY));
  const emailWaiting = phone.tools.items.find((i) => i.id === "email_check");
  const w = toolSwitchView(emailWaiting, phone.tools, true);
  assert.deepEqual(w, { checked: true, disabled: true, lines: [WAITING] }, "its own card waits");
  // On the PC, live link, but a DIFFERENT tool's card is already waiting.
  const oneAtATime = { canEnable: true, items: [
    { id: "calendar_read", title: "Read your calendar", on: false, waiting: false, last: "", lastOutcome: "" },
    { id: "email_check", title: "Read your email", on: false, waiting: true, last: "", lastOutcome: "" },
  ] };
  const other = toolSwitchView(oneAtATime.items[0], oneAtATime, true);
  assert.equal(other.disabled, true, "another tool's card waits: one at a time");
  assert.ok(other.lines.includes(ONE_AT_A_TIME));
});

await check("the GitHub group switch: one row, truthfully off/on/partial, ON held", async () => {
  const shipped = readAsksFirst(C.pc_shipped);
  const g = githubGroupRow(shipped.tools);
  assert.equal(g.id, GITHUB_TOOLS_GROUP);
  assert.equal(g.title, Wd.github_group_title);
  assert.equal(g.what, Wd.github_group_what);
  assert.deepEqual(g.tools, Wd.github_group_tools);
  // It is NOT one of the per-tool items: the tool list keeps the count the PC
  // sent (the wave-16E pins are the Lead's, not this feature's).
  assert.ok(!shipped.tools.items.some((i) => i.id === GITHUB_TOOLS_GROUP));
  assert.equal(shipped.tools.items.length, C.pc_shipped.tools.items.length);
  assert.deepEqual(githubGroupSwitchView(g, shipped.tools, true),
    { checked: false, disabled: false, partial: false, lines: [Wd.github_group_what] },
    "shipped: all twenty off, and turning them on is offered on the PC");
  assert.equal(githubGroupSwitchView(g, shipped.tools, false).disabled, true,
    "turning all twenty ON is held on a stale link");
  const phone = readAsksFirst(C.phone_shipped);
  const pv = githubGroupSwitchView(githubGroupRow(phone.tools), phone.tools, true);
  assert.equal(pv.disabled, true, "not from the PC: cannot turn the group on");
  assert.ok(pv.lines.includes(TOOLS_PC_ONLY));
  const on = readAsksFirst(C.pc_github_group_on);
  const og = githubGroupRow(on.tools);
  assert.equal(og.on, true);
  assert.equal(og.onCount, 20);
  assert.deepEqual(githubGroupSwitchView(og, on.tools, true),
    { checked: true, disabled: false, partial: false, lines: [og.what] },
    "all twenty on: OFF is instant and never held");
  const part = readAsksFirst(C.pc_github_group_partial);
  const pg = githubGroupRow(part.tools);
  assert.equal(pg.on, false, "some on is NOT on");
  assert.equal(pg.partial, true);
  assert.equal(pg.onCount, 4);
  const partV = githubGroupSwitchView(pg, part.tools, true);
  assert.equal(partV.checked, false, "a partial list never draws as ON");
  assert.equal(partV.partial, true);
  assert.ok(partV.lines.some((l) => l.includes("4 of the 20 GitHub tools are on now")),
    partV.lines.join(" | "));
  const waiting = readAsksFirst(C.pc_github_group_card_waiting);
  const wv = githubGroupSwitchView(githubGroupRow(waiting.tools), waiting.tools, true);
  assert.equal(wv.checked, true, "its card waits: nothing has changed yet");
  assert.equal(wv.disabled, true);
  assert.ok(wv.lines.includes(WAITING));
  // One at a time: any tool's card waiting holds the group's ON too.
  const oneAtATime = {
    canEnable: true,
    items: [{ id: "calendar_read", waiting: true }],
    githubGroup: { ...g, on: false, partial: true, onCount: 4 },
  };
  const held = githubGroupSwitchView(oneAtATime.githubGroup, oneAtATime, true);
  assert.equal(held.disabled, true);
  assert.ok(held.lines.includes(ONE_AT_A_TIME));
  assert.equal(githubGroupSwitchView(null, shipped.tools, true), null,
    "an older PC sends no group object: nothing is drawn");
});

await check("Full GitHub mode: the PC's words, ON only when can_enable, OFF always", async () => {
  // Hand-made, NOT the generated fixture: the backend lane owns that file and
  // its `github_mode` object has not landed in it yet. The whole contract is
  // the object's own name plus four keys - on, can_enable, effect, where.
  const EFFECT = "Offers all twenty GitHub tools, and lets a GitHub question go to the cloud " +
    "without asking again. Asked in chat, turning it on also makes the fix loop ask " +
    "once for that chat, not once per file. Merge, push, open PR, comment, re-run, " +
    "create a repo, labels, edit and review each keep their own card.";
  const WHERE = "Settings, What asks first, on this PC - turning it on needs Windows Hello. " +
    "Either app can turn it off.";
  assert.equal(GITHUB_MODE, "github_mode");
  assert.equal(GITHUB_MODE_TITLE, "GitHub mode");
  assert.equal(GITHUB_MODE_EFFECT, EFFECT, "the fallback is the contract's own sentence");
  assert.equal(GITHUB_MODE_WHERE, WHERE, "and so is the second line");
  const payload = (mode, items = []) => ({
    available: true,
    groups: [],
    tools: {
      label: TOOLS_LABEL, detail: TOOLS_DETAIL, can_enable: true,
      items, groups: [], vault: null, extra: [], not_switchable: null,
      ...(mode === undefined ? {} : { github_mode: mode }),
    },
  });
  const effect = "The PC's effect words.";
  const where = "The PC's where words.";
  assert.equal(payload(undefined).tools.github_mode, undefined, "no object at all");
  const off = readAsksFirst(payload({ on: false, can_enable: true, effect, where }));
  const m = githubModeRow(off.tools);
  assert.deepEqual(m, { on: false, canEnable: true, effect, where },
    "exactly the object's four keys are read, and nothing is defaulted");
  assert.deepEqual(githubModeSwitchView(m, off.tools, true),
    { checked: false, disabled: false, lines: [effect, where] },
    "on the PC, live: ON is offered and the words are the PC's own");
  assert.equal(githubModeSwitchView(m, off.tools, false).disabled, true,
    "turning the mode ON is held on a stale link");
  // can_enable false (the phone, or any app the PC will not take ON from):
  // ON is not offered at all.
  const onlyOff = readAsksFirst(payload({ on: false, can_enable: false, effect, where }));
  const ov = githubModeSwitchView(githubModeRow(onlyOff.tools), onlyOff.tools, true);
  assert.equal(ov.disabled, true, "ON needs the PC to say this app may");
  assert.equal(ov.checked, false);
  // ON: one click takes it OFF, and OFF is never held, on any link.
  const on = readAsksFirst(payload({ on: true, can_enable: false, effect, where }));
  assert.deepEqual(githubModeSwitchView(githubModeRow(on.tools), on.tools, false),
    { checked: true, disabled: false, lines: [effect, where] },
    "already on: OFF is one click even on a stale link");
  // One card at a time, like every other tool row on the page.
  const busy = readAsksFirst(payload({ on: false, can_enable: true, effect, where },
    [{ id: "calendar_read", waiting: true }]));
  const bv = githubModeSwitchView(githubModeRow(busy.tools), busy.tools, true);
  assert.equal(bv.disabled, true);
  assert.ok(bv.lines.includes(ONE_AT_A_TIME), bv.lines.join(" | "));
  // A PC that sends no github_mode object is an OLDER PC: nothing is drawn and
  // no default is invented.
  const older = readAsksFirst(payload(undefined));
  assert.equal(githubModeRow(older.tools), null);
  assert.equal(githubModeSwitchView(older.tools.githubMode, older.tools, true), null);
  // The REAL generated fixture carries the object now (2026-11-25), so the page
  // reads the PC's own words from it rather than from a hand-made copy - and
  // the mode is still NOT one of the tool items.
  const shipped = readAsksFirst(C.pc_shipped);
  const sm = githubModeRow(shipped.tools);
  assert.ok(sm, "the real payload's github_mode object is read");
  assert.equal(sm.effect, GITHUB_MODE_EFFECT, "and it carries the contract's sentence");
  assert.equal(shipped.tools.items.length, 97,
    "the mode is not a tool item (87 since 2026-11-30: the three vault tools joined the switchable list)");
  assert.equal(shipped.tools.githubGroup.on, false, "the group row is untouched");
  // The page draws the row, through the SAME command and route the group switch
  // uses, with `github_mode` as the id: no new Tauri command, no new route.
  const page = read("src/asks-first-settings.js");
  assert.ok(page.includes('toggle("af-github-mode"'), "the mode's own checkbox id");
  assert.ok(page.includes("changeTool(GITHUB_MODE, want, box2)"),
    "the same set_tool_enabled path the group switch uses");
  assert.ok(page.includes("li.dataset.tool = GITHUB_MODE"), "the row is the mode, not an item");
  // The phone's row says the same words, so one screen cannot drift from the
  // other (the same check the words at the top of this file make).
  const kt = read("../jarvis-client/app/src/main/java/com/jarvis/client/net/AsksFirst.kt")
    .replace(/"\s*\+\s*\n\s*"/g, "");
  for (const w of [GITHUB_MODE_TITLE, GITHUB_MODE_EFFECT, GITHUB_MODE_WHERE]) {
    assert.ok(kt.includes(JSON.stringify(w).slice(1, -1)),
      `the phone says: ${w.slice(0, 50)}`);
  }
});

await check("the tool surface: groups, the vault row and the not-a-switch note", async () => {  const pc = readAsksFirst(C.pc_shipped);
  assert.equal(pc.tools.items.length, 97,
    "every tool the model can be offered is a switch (87 at 2026-11-30, the three vault tools; 84 at 2026-11-24, cancel_scheduled from the scheduling batch; 83 at 2026-11-20, the eight plan-store tools; 75 at 2026-11-14, 74 at 2026-11-11, 65 at 2026-11-10: 62 at 2026-11-09, 60 at 2026-11-05, which was 48 at 2026-11-04 and 21 before it; the seven GitHub tools, send_text_message, the four pack tools and the approval-policy row joined the list; wave 13's github_create_repo made 61 and project_read, the read half of Atlas taking over dev work, made 62; wave 16's read-only PR cockpit, carded merge and carded fix-and-push make 63, 64 and 65; wave 16E's two local review gates, the parity pass's pull-request read and six carded writes, and wave 20's android_app builder took it to 75; the plan store's eight typed tools (2026-11-20, PM2) took it to 83; cancel_scheduled took it to 84, and vault_read/vault_write/vault_delete are the 85th to the 87th; quiz_me (2026-12-02) is the 91st)");
  assert.ok(pc.tools.items.every((i) => i.group), "every item carries its group");
  const groups = toolGroupsView(pc.tools);
  assert.deepEqual(groups.map((g) => g.title), C.pc_shipped.tools.groups.map((g) => g.title));
  assert.deepEqual(groups.flatMap((g) => g.items.map((i) => i.id)),
    C.pc_shipped.tools.items.map((i) => i.id), "the groups draw every item once, in order");
  const one = groups.flatMap((g) => g.items).find((i) => i.id === "send_file_to_phone");
  assert.ok(one && one.group === "Safety and sharing", "send-file is its own group row");
  const raw = groups.flatMap((g) => g.items).filter((i) => i.group === "Raw and powerful");
  assert.deepEqual(raw.map((i) => i.id),
    ["shell_exec", "control_computer", "control_phone", "browser_control",
      "read_web_page", "read_web_pages", "web_archive", "connect_account", "rea_investigate", "android_app"],
    "the seven raw tools that were refused until 2026-11-04 are switches now, " +
    "and wave 20's android_app joins them: a Gradle build runs another program");
  const vault = pc.tools.vault;
  assert.equal(vault.id, "vault_organizer");
  assert.equal(vault.kind, "switch", "the organizer is a separate switch, not a tool item");
  assert.ok(pc.tools.items.every((i) => i.id !== "vault_organizer"));
  const vv = vaultSwitchView(vault, true);
  assert.equal(vv.checked, false);
  assert.ok(vv.lines.includes(vault.what), "the organizer row says what it does");
  const phone = readAsksFirst(C.phone_cards_waiting);
  assert.equal(vaultSwitchView(phone.tools.vault, true).disabled, true,
    "the phone is read-only for the organizer switch too");
  const note = notSwitchableView(pc.tools);
  const no = pc.tools.notSwitchable;
  assert.deepEqual(no.ids,
    ["run_data_script", "product_check", "github_plan", "approve_web_search_for_conversation", "stop_web_search_approval", "cloud_escalation", "github_mode"],
    "the seven with no switch of their own");
  for (const id of no.ids) {
    assert.ok(note.includes(no.labels[id] || id.replace(/_/g, " ")), "the note names " + id);
  }
  assert.ok(note.includes(no.why), "the note carries the PC's plain reason");
  assert.equal("notOffered" in pc.tools, false, "the old 'not offered in-app' block is gone");
  const html = read("src/settings.html");
  assert.ok(html.includes('id="af-tools"'), "the page has the tools container");
});

await check("the lights switch: ON held on a stale link, OFF never, waiting said", async () => {
  const off = readAsksFirst(C.pc_shipped).lights;
  assert.deepEqual(lightsView(off, true), { show: true, checked: false, canChange: true, lines: [] });
  assert.equal(lightsView(off, false).canChange, false, "ON is held");
  const on = readAsksFirst(C.pc_stricter_lights_on).lights;
  assert.equal(lightsView(on, false).canChange, true, "OFF is never held");
  const waiting = readAsksFirst(C.phone_cards_waiting).lights;
  assert.deepEqual(lightsView(waiting, true).lines, [LIGHTS_WAITING]);
  assert.equal(lightsView(waiting, true).checked, true);
});

await check("app notes: offer and off never held, auto one card from either app, Forget per note", async () => {
  const pc = readAsksFirst(C.pc_shipped).appNotes;
  assert.ok(pc, "the PC sends the app-notes block");
  assert.equal(APP_NOTES_LOCKED, Wd.app_notes_locked, "the PC's own words");
  assert.equal(BROWSER_LOCKED, Wd.browser_locked, "the PC's own words");
  assert.deepEqual([...APP_NOTES_MODES], Wd.app_notes_modes);
  assert.deepEqual(pc.choices.map((c) => c.id), [...APP_NOTES_MODES]);
  assert.equal(pc.mode, "offer", "offering one card per note is the shipped default");
  const v = appNotesView(pc, true);
  assert.equal(v.show, true);
  assert.deepEqual(v.choices.map((c) => c.disabled), [false, false, false]);
  assert.equal(v.choices.find((c) => c.checked).id, "offer");
  assert.equal(v.empty, APP_NOTES_NONE, "no notes yet says so");
  const stale = appNotesView(pc, false);
  assert.deepEqual(stale.choices.map((c) => [c.id, c.disabled]),
    [["offer", false], ["auto", true], ["off", false]], "only auto is held on a stale link");
  const phone = appNotesView(readAsksFirst(C.phone_shipped).appNotes, true);
  assert.equal(phone.choices.find((c) => c.id === "auto").disabled, false,
    "the phone may ask for auto too (2026-12-20)");
  const locked = appNotesView(readAppNotes({ ...C.pc_shipped.app_notes, can_loosen: false }), true);
  assert.ok(locked.lines.includes(APP_NOTES_LOCKED), "Lockdown says why auto is shut");
  assert.equal(locked.choices.find((c) => c.id === "auto").disabled, true);
  assert.equal(locked.choices.find((c) => c.id === "off").disabled, false,
    "stricter choices still work under Lockdown");
  const waiting = appNotesView(readAppNotes({ ...C.pc_shipped.app_notes,
    waiting: { mode: "auto", said: "Waiting for your approval." } }), true);
  assert.ok(waiting.lines.includes("Waiting for your approval."));
  assert.equal(waiting.choices.find((c) => c.id === "auto").disabled, true);
  const listed = readAppNotes({ ...C.pc_shipped.app_notes, notes: [
    { id: "n_1", app: "Spotify", text: "Search is the second tab.", how: "offered" },
    { id: "../etc", app: "Bad", text: "an id that is not one", how: "auto" }] });
  assert.deepEqual(listed.notes.map((n) => n.id), ["n_1"], "a note with a bad id is dropped");
  assert.equal(appNotesView(listed, true).empty, "");
  assert.equal(readAppNotes(null), null, "an older PC has no block");
  assert.equal(appNotesView(null, true).show, false);
  const html = read("src/settings.html");
  assert.ok(html.includes('id="af-app-notes"'), "the page has the app-notes container");
});

/* ── Settings ─────────────────────────────────────────────────────────── */

const { base, close } = await K.serve();
const browser = await K.launch();

function asksBridge(view) {
  const core = window.__TAURI__.core;
  const invoke = core.invoke;
  window.__asksCalls = [];
  window.__asksView = JSON.parse(JSON.stringify(view));
  core.invoke = async (cmd, args) => {
    if (cmd === "get_asks_first") {
      window.__asksCalls.push({ cmd });
      return JSON.parse(JSON.stringify(window.__asksView));
    }
    if (cmd === "set_asks_first" || cmd === "set_lights_without_card"
        || cmd === "set_tool_enabled" || cmd === "set_browser_trust") {
      window.__asksCalls.push({ cmd, ...args });
      return { ok: true, message: "Done." };
    }
    return invoke(cmd, args);
  };
}

async function settings(view, data = {}) {
  const page = await K.open(browser, base, "settings.html", data, { width: 820, height: 2400 });
  await page.addInitScript(asksBridge, view);
  await page.reload();
  await page.waitForTimeout(700);
  return page;
}

await check("Settings: every group and row in the PC's words and order", async () => {
  const page = await settings(C.pc_shipped);
  const text = await page.locator("#asks-first").innerText();
  const ids = await page.locator("#af-groups li").evaluateAll((els) => els.map((e) => e.dataset.asks));
  const boxes = await page.locator(
    "#af-groups input[type=checkbox], #af-tools input[type=checkbox]").evaluateAll(
    (els) => els.map((e) => e.id));
  const errors = page.__errors;
  await page.close();
  assert.deepEqual(ids, C.pc_shipped.groups.flatMap((g) => g.rows.map((r) => r.id)));
  for (const g of C.pc_shipped.groups) {
    assert.ok(text.includes(g.title), g.title);
    for (const r of g.rows) assert.ok(text.includes(`${r.title} - ${r.says}`), r.id);
  }
  // 2026-12-01: every OFF tool row also has its "Include in the one card"
  // tick box, and only OFF rows do.
  const picks = boxes.filter((b) => b.startsWith("af-pick-"));
  assert.deepEqual(picks.sort(), C.pc_shipped.tools.items.filter((i) => !i.on && !i.waiting)
    .map((i) => `af-pick-${i.id}`).sort());
  assert.deepEqual(boxes.filter((b) => !b.startsWith("af-pick-")).sort(), [...CASES.switchable.map((a) => `af-${a}`),
    ...CASES.tools_switchable.map((a) => `af-tool-${a}`), "af-lights",
    "af-vault-organizer", "af-github-group", "af-github-mode",
    // 2026-12-26: the GitHub shortcuts, one switch per row the PC sends.
    ...C.pc_shipped.tools.github_prefs.rows.map((_, i) => `af-github-pref-${i}`)].sort());
  assert.ok(text.includes(LIGHTS_LABEL));
  assert.deepEqual(errors, []);
});

await check("Settings: stricter is sent at once, even on a stale link", async () => {
  const page = await settings(C.pc_shipped, { link: { stale: true } });
  await page.locator("#af-calendar_read").click();
  await page.waitForTimeout(300);
  const calls = await page.evaluate(() => window.__asksCalls.filter((c) => c.cmd !== "get_asks_first"));
  await page.close();
  assert.deepEqual(calls, [{ cmd: "set_asks_first", action: "calendar_read", ask: true }]);
});

await check("Settings: looser from the PC on a live link is ONE request, and nothing is approved here", async () => {
  const page = await settings(C.pc_stricter_lights_on);
  await page.locator("#af-calendar_read").click();
  await page.waitForTimeout(300);
  const calls = await page.evaluate(() => window.__asksCalls.filter((c) => c.cmd !== "get_asks_first"));
  await page.close();
  assert.deepEqual(calls, [{ cmd: "set_asks_first", action: "calendar_read", ask: false }]);
});

await check("Settings: looser is greyed on a stale link, and while a card waits", async () => {
  let page = await settings(C.pc_stricter_lights_on, { link: { stale: true } });
  let off = await page.locator("#af-calendar_read").isDisabled();
  await page.close();
  assert.equal(off, true);
  page = await settings(C.phone_cards_waiting);
  off = await page.locator("#af-calendar_read").isDisabled();
  const checked = await page.locator("#af-calendar_read").isChecked();
  const text = await page.locator("#asks-first").innerText();
  await page.close();
  assert.equal(off, true);
  assert.equal(checked, true);
  assert.ok(text.includes(WAITING));
  assert.ok(text.includes(LIGHTS_WAITING));
});

await check("Settings: the lights setting - ON held on a stale link, OFF goes", async () => {
  let page = await settings(C.pc_shipped, { link: { stale: true } });
  const held = await page.locator("#af-lights").isDisabled();
  await page.close();
  assert.equal(held, true);
  page = await settings(C.pc_stricter_lights_on, { link: { stale: true } });
  await page.locator("#af-lights").click();
  await page.waitForTimeout(300);
  const calls = await page.evaluate(() => window.__asksCalls.filter((c) => c.cmd !== "get_asks_first"));
  await page.close();
  assert.deepEqual(calls, [{ cmd: "set_lights_without_card", enabled: false }]);
});

await check("Settings: reading a website you named - three choices with pros and cons", async () => {
  let page = await settings(C.pc_shipped);
  const text = await page.locator("#af-browser").innerText();
  const ask = await page.locator("#af-browser-ask").isChecked();
  // click, not check(): the box redraws from the PC's answer, and the PC still
  // says "ask" until the card is approved, so the radio does not stay ticked.
  await page.locator("#af-browser-app").click();
  await page.waitForTimeout(300);
  let calls = await page.evaluate(() => window.__asksCalls.filter((c) => c.cmd !== "get_asks_first"));
  await page.close();
  assert.equal(ask, true, "it ships as Always ask");
  for (const word of ["Always ask", "Pros:", "Cons:", "settings file"]) {
    assert.ok(text.includes(word), word);
  }
  assert.deepEqual(calls, [{ cmd: "set_browser_trust", mode: "app" }]);
  page = await settings(C.pc_shipped, { link: { stale: true } });
  const held = await page.locator("#af-browser-app").isDisabled();
  const askFree = await page.locator("#af-browser-ask").isDisabled();
  await page.close();
  assert.equal(held, true, "a looser choice is held on a stale link");
  assert.equal(askFree, false, "Always ask is never held");
});

await check("Settings: offering a tool - ON held on a stale link, OFF goes", async () => {
  let page = await settings(C.pc_shipped, { link: { stale: true } });
  const held = await page.locator("#af-tool-calendar_read").isDisabled();
  await page.close();
  assert.equal(held, true, "turning it ON is held on a stale link");
  page = await settings(C.pc_stricter_lights_on, { link: { stale: true } });
  const offHeld = await page.locator("#af-tool-calendar_read").isDisabled();
  await page.close();
  assert.equal(offHeld, false, "already offered: turning it OFF is never held");
  page = await settings(C.pc_stricter_lights_on, { link: { stale: true } });
  await page.locator("#af-tool-calendar_read").click();
  await page.waitForTimeout(300);
  const calls = await page.evaluate(() => window.__asksCalls.filter((c) => c.cmd !== "get_asks_first"));
  await page.close();
  assert.deepEqual(calls, [{ cmd: "set_tool_enabled", tool: "calendar_read", enabled: false }]);
});

await check("Settings: the GitHub group switch - one row, ON held, OFF goes", async () => {
  let page = await settings(C.pc_shipped, { link: { stale: true } });
  const held = await page.locator("#af-github-group").isDisabled();
  await page.close();
  assert.equal(held, true, "turning all twenty ON is held on a stale link");
  page = await settings(C.pc_github_group_on, { link: { stale: true } });
  const offHeld = await page.locator("#af-github-group").isDisabled();
  await page.close();
  assert.equal(offHeld, false, "already on: turning all twenty OFF is never held");
  page = await settings(C.pc_github_group_on, { link: { stale: true } });
  await page.locator("#af-github-group").click();
  await page.waitForTimeout(300);
  const calls = await page.evaluate(() => window.__asksCalls.filter((c) => c.cmd !== "get_asks_first"));
  await page.close();
  assert.deepEqual(calls, [{ cmd: "set_tool_enabled", tool: GITHUB_TOOLS_GROUP, enabled: false }]);
  page = await settings(C.pc_github_group_partial);
  const partialText = await page.locator("#asks-first").innerText();
  const partialBox = await page.locator("#af-github-group").isChecked();
  await page.close();
  assert.equal(partialBox, false, "a partial list never draws as checked");
  assert.ok(partialText.includes("4 of the 20 GitHub tools are on now"), partialText.slice(0, 400));
});

await check("Settings: Lockdown - ON sent at once even on a stale link; OFF held, then ONE request", async () => {
  let page = await settings(C.pc_shipped, { link: { stale: true } });
  const box = await page.locator("#af-lockdown").innerText();
  await page.locator("#af-lockdown-button").click();
  await page.waitForTimeout(300);
  let calls = await page.evaluate(() => window.__asksCalls.filter((c) => c.cmd !== "get_asks_first"));
  await page.close();
  assert.ok(box.includes(LOCKDOWN_LABEL) && box.includes(LOCKDOWN_OFF_SAYS), box);
  assert.deepEqual(calls, [{ cmd: "set_asks_first", action: "lockdown", ask: true }]);
  page = await settings(C.pc_lockdown_on, { link: { stale: true } });
  const held = await page.locator("#af-lockdown-button").isDisabled();
  await page.close();
  assert.equal(held, true, "turning it off is held on a stale link");
  page = await settings(C.pc_lockdown_on);
  await page.locator("#af-lockdown-button").click();
  await page.waitForTimeout(300);
  calls = await page.evaluate(() => window.__asksCalls.filter((c) => c.cmd !== "get_asks_first"));
  const text = await page.locator("#asks-first").innerText();
  await page.close();
  assert.deepEqual(calls, [{ cmd: "set_asks_first", action: "lockdown", ask: false }]);
  assert.ok(text.includes(LOCKDOWN_ON_SAYS) && text.includes(LOCKDOWN_ROW_NOTE));
  page = await settings(C.phone_lockdown_on);
  const none = await page.locator("#af-lockdown-button").count();
  await page.close();
  assert.equal(none, 0, "not from the PC: no button to turn it off");
});

await check("The Atlas bar says Lockdown is on, from the link, and nothing when it is off", async () => {
  let page = await K.open(browser, base, "index.html", { link: { lockdown: true } });
  await page.waitForTimeout(400);
  const shown = await page.locator("#lockdown-strip").isVisible();
  const words = await page.locator("#lockdown-strip").innerText();
  await page.close();
  assert.equal(shown, true);
  assert.ok(words.includes(LOCKDOWN_BAR_LABEL), words);
  page = await K.open(browser, base, "index.html", { link: {} });
  await page.waitForTimeout(400);
  const hidden = await page.locator("#lockdown-strip").isHidden();
  await page.close();
  assert.equal(hidden, true);
});

await check("Settings: a PC without it says what to do", async () => {
  const page = await settings({ available: false, why: MISSING });
  const state = await page.locator("#af-state").innerText();
  const hidden = await page.locator("#af-body").isHidden();
  await page.close();
  assert.equal(state, MISSING);
  assert.equal(hidden, true);
});

await browser.close();
close();

/* ── CONTROL ───────────────────────────────────────────────────────────── */

await check("CONTROL: Settings only; Rust refuses an action off the list; no approving here", async () => {
  const toml = read("src-tauri/permissions/surfaces.toml");
  const sets = toml.split("[[set]]");
  const settingsSet = sets.find((s) => s.includes('identifier = "settings-surface"'));
  for (const p of ["allow-get-asks-first", "allow-set-asks-first", "allow-set-lights-without-card",
    "allow-set-tool-enabled", "allow-set-browser-trust", "allow-set-app-notes"]) {
    assert.ok(settingsSet.includes(`"${p}"`), p);
    // Settings only, with one exception the owner chose ("show and switch",
    // 2026-12-27): Atlas Lab holds the tool switches too. Exactly those two.
    const holders = sets.filter((s) => s.includes(`"${p}"`))
      .map((s) => s.match(/identifier = "([^"]+)"/)[1]).sort();
    assert.deepEqual(holders,
      p === "allow-get-asks-first" || p === "allow-set-tool-enabled"
        ? ["atlas-lab", "settings-surface"] : ["settings-surface"], `${p} is held by ${holders}`);
  }
  const build = read("src-tauri/build.rs");
  for (const c of ["get_asks_first", "set_asks_first", "set_lights_without_card",
    "set_tool_enabled", "set_browser_trust", "set_app_notes"]) {
    assert.ok(build.includes(`"${c}"`), c);
  }
  const rs = read("src-tauri/src/asks_first.rs");
  assert.match(rs, /if action != LOCKDOWN && action != OFFLINE && !SWITCHABLE\.contains\(&action\)/);
  // D4 (2026-11-04): only the ON direction is refused before it is sent now.
  // OFF goes to the PC for any real tool name, because the settings file may
  // have a tool on that this app has no switch row for.
  // The master GitHub group switch (2026-11-10) is accepted by the SAME
  // command in both directions, and it is NOT added to the per-tool list.
  assert.match(rs, /pub\(crate\) const GITHUB_TOOLS_GROUP: &str = "github_tools_group"/);
  // FULL GITHUB MODE (2026-11-25) is the SECOND row id the SAME command accepts
  // beside the group switch - no new Tauri command - and it is NOT added to the
  // per-tool list, so the count of tool switches does not move.
  assert.match(rs, /pub\(crate\) const GITHUB_MODE: &str = "github_mode"/);
  assert.match(rs, /const ROW_SWITCHES: \[&str; 2\] = \[GITHUB_TOOLS_GROUP, GITHUB_MODE\]/);
  assert.match(rs,
    /if enabled && !ROW_SWITCHES\.contains\(&tool\) && !TOOLS_SWITCHABLE\.contains\(&tool\)/);
  assert.match(rs, /held_on_stale\(!ask\) && stale\(&app\)/);
  assert.doesNotMatch(rs, /api\/approve/);
  const js = read("src/asks-first-settings.js");
  assert.doesNotMatch(js, /decide_approval|approve/i);
});

await check("several tools, one card: only ticked OFF rows are sent, PC and live link only", async () => {
  const shipped = readAsksFirst(C.pc_shipped);
  const offIds = shipped.tools.items.filter((i) => !i.on).map((i) => i.id).slice(0, 2);
  const v = pickedToolsView(shipped.tools, new Set([...offIds, "gone_tool"]), true);
  assert.deepEqual(v.ids, offIds, "a tick on a row that is not drawn is never sent");
  assert.equal(v.disabled, false);
  assert.match(v.label, /Turn on the 2 ticked abilities \(one card\)/);
  assert.equal(pickedToolsView(shipped.tools, new Set(), true).disabled, true, "nothing ticked");
  assert.equal(pickedToolsView(shipped.tools, new Set(offIds), false).disabled, true,
    "held on a stale link");
  const phone = readAsksFirst(C.phone_cards_waiting);
  const pv = pickedToolsView(phone.tools, new Set(offIds), true);
  assert.equal(pv.disabled, true, "not from the phone");
  const rs = read("src-tauri/src/asks_first.rs");
  assert.match(rs, /pub async fn set_tools_enabled_many/);
  assert.match(rs, /tool_body\(tool, true\)\?;/, "every name checked like one switch");
  const js = read("src/asks-first-settings.js");
  assert.match(js, /invoke\("set_tools_enabled_many", \{ tools: ids \}\)/);
});

await check("GitHub shortcut rows come from the PC, and only turn on from it", async () => {
  const pc = readAsksFirst(C.pc_shipped).tools.githubPrefs;
  assert.deepEqual(pc.rows.map((r) => r.id),
    ["github_pref:explain", "github_pref:job_card", "github_pref:skip_low_risk"]);
  const job = pc.rows[1];
  assert.equal(job.on, false);
  assert.equal(githubPrefSwitchView(job, true).disabled, false);
  assert.equal(githubPrefSwitchView(job, false).disabled, true, "held on a stale link");
  assert.equal(githubPrefSwitchView({ ...job, canTurnOn: false }, true).disabled, true);
  assert.equal(githubPrefSwitchView({ ...job, on: true, canTurnOn: false }, false).disabled,
    false, "off is always possible");
  assert.equal(githubPrefSwitchView({ ...job, waiting: true }, true).disabled, true);
});

if (fails.length) {
  console.log(`\n${fails.length} failed: ${fails.join(", ")}`);
  process.exit(1);
}
console.log("\nWhat asks first: the PC's words, stricter at once, looser on the PC only");
