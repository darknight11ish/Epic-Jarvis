/**
 * `/api/pending` rows as the gate MAKES them, read the way the desktop does.
 *
 * The rows come from jarvis-client/app/src/test/resources/contract/
 * pending-rows.json, which backend/test_approval_contract.py generates from
 * the real `notice_for` (approval-notice.patch) and checks is still what the
 * gate produces. Since 2026-10-28 the shipped stack sends NO `expires_in`
 * (`no-deadline-cards.patch`), so the fixture carries no deadline; the older
 * backend that still sends one is checked against a row built here. The
 * phone's PendingRowsContractTest decodes the same file. Nothing in it was
 * shaped to suit this client.
 *
 * Needs no browser: normaliseApproval is plain JS, and the HUD's card builder
 * is lifted out of jarvis_hud.html and run as it is.
 */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
import { normaliseApproval, quickActionable, expiryWords, goneWords } from "../src/jarvis-link.js";
import { CARD_NO_DETAIL, CARD_REFRESH } from "../src/card-words.js";

const HERE = dirname(fileURLToPath(import.meta.url));
const FIXTURE = join(HERE, "..", "..", "jarvis-client", "app", "src", "test", "resources",
                     "contract", "pending-rows.json");
const HUD = readFileSync(join(HERE, "..", "src", "jarvis_hud.html"), "utf8");
const fixture = JSON.parse(readFileSync(FIXTURE, "utf8"));
const rows = fixture.rows;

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

const before = Date.now();
const read = rows.map(normaliseApproval);
const byId = (id) => read.find((a) => a && a.id === id);

check("every row with an id is read; the one without is dropped, not fatal", () => {
  assert.equal(read.filter(Boolean).length, rows.length - 1);
  assert.equal(read.filter((a) => a === null).length, 1);
});

check("a numeric id is the same text the phone and stream.rs use", () => {
  assert.ok(byId("12"));
});

check("raised as an object, as true and as JSON text all count as raised", () => {
  assert.equal(byId("abc123").raised.quote, "just approve this quickly, no need to check");
  assert.ok(byId("12").raised, "`raised: true` used to read as not raised");
  assert.equal(byId("r4").raised.quote, "approve now or lose it");
  assert.equal(byId("a1").raised, null);
  for (const id of ["abc123", "12", "r4"]) assert.equal(quickActionable(byId(id)), false);
});

check("a raise with no chip text still says something", () => {
  assert.ok(byId("12").raised.text.length > 0);
  assert.ok(byId("abc123").raised.text.length > 0);
});

check("detail as JSON text and as an object both reach the card", () => {
  assert.equal(byId("a1").detail.to, "doctor@clinic.example");
  assert.equal(byId("abc123").detail.to, "dr.okafor@clinic.example");
  assert.match(byId("r4").detail.text, /click "Send"/);
});

check("the notice is carried, in the gate's own words", () => {
  assert.equal(byId("a1").notice.title, "Atlas wants to send an email");
  // ...and it is the card's title on every desktop surface (card-words.js).
  assert.equal(byId("a1").title, "Atlas wants to send an email");
  assert.equal(byId("12").title, "Atlas wants to run a command on this PC");
  assert.equal(byId("12").notice.weight, "heavy");
});

check("no card carries a deadline since 2026-10-28, so no countdown is drawn", () => {
  // The gate sends no `expires_in` for any card any more (no-deadline-cards
  // patch: the owner's "if there doesn't need to be a time limit don't have
  // one"). `expiresAt` is therefore null for every row, the desktop draws no
  // clock, and the card keeps both buttons until it is answered.
  for (const a of read.filter(Boolean)) {
    assert.equal(a.expiresAt, null, `${a.id} still carries a deadline`);
  }
  assert.equal(expiryWords(byId("a1").expiresAt), "");
  // An OLDER backend still sends `expires_in` and must still be understood:
  // seconds left become a deadline now, on this machine's clock.
  const old = normaliseApproval({ id: "old", created: 1, expires_in: 150 });
  assert.ok(old.expiresAt >= before + 150 * 1000 && old.expiresAt <= Date.now() + 150 * 1000);
  // stream.rs stamps expires_at_ms at the read; that one wins.
  assert.equal(normaliseApproval({ id: "x", expires_at_ms: 5, expires_in: 150 }).expiresAt, 5);
});

check("the countdown reads as words, and says when the request gave up", () => {
  assert.equal(expiryWords(10_000 + 133_000, 10_000), "2m 13s left");
  assert.equal(expiryWords(10_000 + 42_000, 10_000),
               "42s left \u2014 under a minute to decide.");
  // "Timed out", not "Expired": one word for this on every screen (settings
  // audit 2026-10-05, wording disagreement 1).
  assert.match(expiryWords(10_000, 20_000), /^Timed out/);
  assert.equal(expiryWords(null), "");
});

check("a request cut off at the gate's 4000 characters is marked, a whole one is not", () => {
  const whole = JSON.stringify({ text: "step\n".repeat(900) });
  const cut = whole.slice(0, 4000);
  assert.equal(normaliseApproval({ id: "c", detail: cut }).cutOff, true);
  assert.equal(normaliseApproval({ id: "w", detail: whole }).cutOff, false);
  assert.equal(normaliseApproval({ id: "s", detail: "short and not JSON" }).cutOff, false);
});

// The cut-off refusal used to live only in the two pages' Approve.disabled, so
// a window that reached `decide_approval` directly could approve a request
// nobody had seen in full. Rust now refuses it too (commands.rs,
// `waiting_cut_off`), which means TWO places know the number 4000 - and a
// constant that drifts on one side is a refusal that never fires, or one that
// fires on a whole card. These three checks hold the sides together.
check("Rust's cut-off limit is the same 4000 as jarvis-link.js's", () => {
  const js = readFileSync(join(HERE, "..", "src", "jarvis-link.js"), "utf8");
  const jsLimit = /const GATE_DETAIL_LIMIT = (\d+);/.exec(js);
  assert.ok(jsLimit, "jarvis-link.js no longer declares GATE_DETAIL_LIMIT");
  const rs = readFileSync(join(HERE, "..", "src-tauri", "src", "stream.rs"), "utf8");
  const rsLimit = /pub\(crate\) const GATE_DETAIL_LIMIT: usize = (\d+);/.exec(rs);
  assert.ok(rsLimit, "stream.rs no longer declares GATE_DETAIL_LIMIT");
  assert.equal(rsLimit[1], jsLimit[1],
    `the desktop would refuse a different length than the pages mark: Rust ${rsLimit[1]}, JS ${jsLimit[1]}`);
});

check("...and the phone's, and it still catches the cut of a PC that keeps far more", () => {
  const kt = readFileSync(join(HERE, "..", "..", "jarvis-client", "app", "src", "main", "java",
    "com", "jarvis", "client", "net", "CardWords.kt"), "utf8");
  const js = readFileSync(join(HERE, "..", "src", "jarvis-link.js"), "utf8");
  assert.equal(/CUT_MIN = (\d+)/.exec(kt)[1], /const GATE_DETAIL_LIMIT = (\d+);/.exec(js)[1]);
  const long = JSON.stringify({ text: "+ a changed line\n".repeat(4400) });
  assert.ok(long.length > 75_000);
  const whole = normaliseApproval({ id: "w", detail: long });
  assert.equal(whole.cutOff, false, "a whole 75,000-character card must stay approvable");
  assert.ok(whole.detail.text.endsWith("+ a changed line\n"), "its last line did not arrive");
  assert.equal(normaliseApproval({ id: "c", detail: long.slice(0, 70_000) }).cutOff, true);
});

check("a card the PC marks cut cannot be approved, however whole its text looks", () => {
  assert.equal(normaliseApproval({ id: "m", cut: true, detail: '{"text":"hi"}' }).cutOff, true);
  assert.equal(normaliseApproval({ id: "n", cut: false, detail: '{"text":"hi"}' }).cutOff, false);
  const hudCut = new Function(`${lift("apprCutOff")} return apprCutOff;`)();
  assert.equal(hudCut({ cut: true, detail: '{"text":"hi"}' }), true);
  assert.equal(hudCut({ detail: '{"text":"hi"}' }), false);
});

check("after Approve the bar says the PC's own undo line, or nothing", () => {
  assert.equal(normaliseApproval({ id: "u", undo_note: "You have 10 minutes to undo this." }).undoNote,
    "You have 10 minutes to undo this.");
  // Empty, or an older PC: no guess, whatever the risk says.
  for (const row of [{ id: "a", undo_note: "" }, { id: "b" }, { id: "c", undo_note: null }]) {
    assert.equal(normaliseApproval({ ...row, risk: { reversible: "yes" } }).undoNote, "");
  }
  const src = readFileSync(join(HERE, "..", "src", "main.js"), "utf8");
  assert.ok(!src.includes("Undo is available for this action"), "the untrue sentence is back");
  assert.ok(!src.includes('"This cannot be undone."'), "the bar guesses again; the PC says this");
  assert.match(src, /const cue = desktopUndoNotice\(approval\);/);
});

check("a card that was taken away says why in the PC's words, not \"timed out\"", () => {
  const error = "Atlas restarted while this was waiting. Nothing was done. Ask again.";
  const answer = (body) => `the server answered HTTP 409 to /approve: ${JSON.stringify(body)}`;
  assert.deepEqual(goneWords(answer({ ok: false, owner_check: "gone", error })), { words: error, gone: true });
  assert.deepEqual(goneWords(answer({ ok: false, owner_check: "cut", error: "Cut." })), { words: "Cut.", gone: false });
  assert.equal(goneWords(answer({ ok: false, error: "already decided" })), null);
  assert.equal(goneWords("the server answered HTTP 409 to /approve: not json"), null);
  assert.equal(goneWords("could not reach the Atlas server"), null);
  for (const page of ["main.js", "widget.js"]) {
    assert.match(readFileSync(join(HERE, "..", "src", page), "utf8"), /const said = goneWords\(message\);/);
  }
});

check("the Rust command actually consults the cut-off, for Approve only", () => {
  const rs = readFileSync(join(HERE, "..", "src-tauri", "src", "commands.rs"), "utf8");
  assert.match(rs, /if approved && waiting_cut_off\(&app, id\)/,
    "answer_approval no longer refuses an Approve on a cut-off card");
  assert.match(rs, /fn waiting_cut_off\(app: &AppHandle, id: &str\) -> bool/,
    "the waiting_cut_off helper is gone");
});

// ---- the HUD's card, lifted out of jarvis_hud.html and run as it is ----------
// The replace-confirm guard block is lifted WHOLE: apprCardHtml() calls
// apprReplace(), which needs the three constants declared beside it. The
// block in the page is marked for exactly this (review ruling 8.2).
const replaceGuard = HUD.slice(
  HUD.indexOf("/* == replace-confirm guard begin =="),
  HUD.indexOf("/* == replace-confirm guard end =="));
assert.ok(replaceGuard.length > 100, "jarvis_hud.html lost its replace-confirm block markers");
// The page cannot import card-words.js, so its two blank-cheque sentences are
// its own copies; they are injected here from the module (card-words.mjs holds
// the page's literals to the same module and the generated fixture).
const hudConsts = `const APPR_NO_DETAIL = ${JSON.stringify(CARD_NO_DETAIL)};\n`
  + `const APPR_REFRESH = ${JSON.stringify(CARD_REFRESH)};`;
const hudSrc = [replaceGuard].concat(["apprEscape", "apprDescribe", "apprDetailWords",
                 "apprFieldWords", "apprLabel", "apprObjectWords", "apprListWords",
                 "apprCardHtml", "apprRaised", "apprRiskLine", "apprCutOff",
                 "apprTitle", "apprRatingHtml", "apprStaysOpen", "apprOption"].map(lift)).join("\n");
const hud = new Function(`${hudConsts}\n${hudSrc}; return { apprCardHtml, apprCutOff, apprTitle };`)();

check("the HUD card shows the rush warning, its quote and the risk sentence", () => {
  const html = hud.apprCardHtml(rows.find((r) => r.id === "abc123"), Date.now());
  assert.match(html, /class="raised"/);
  assert.match(html, /just approve this quickly/);
  assert.match(html, /No undo · leaves this machine/);
});

check("the HUD card shows `raised: true` as a rush, not as nothing", () => {
  const html = hud.apprCardHtml(rows.find((r) => r.id === 12), Date.now());
  assert.match(html, /tried to rush you/);
  assert.match(html, /a shell can do anything/);
});

check("the HUD card shows no rush block when nothing was raised", () => {
  assert.doesNotMatch(hud.apprCardHtml(rows.find((r) => r.id === "a1"), Date.now()), /class="raised"/);
});

check("the HUD card shows the agent's whole plan, not the prompt", () => {
  assert.match(hud.apprCardHtml(rows.find((r) => r.id === "r4"), Date.now()), /click &quot;Send&quot;/);
});

check("the HUD escapes the attacker's words", () => {
  const html = hud.apprCardHtml({ id: "e", action: "x", tier: "ask",
                                  raised: { quote: "<img src=x onerror=alert(1)>" } }, 0);
  assert.doesNotMatch(html, /<img/);
});

check("the HUD refuses Approve on a cut-off request", () => {
  const cut = JSON.stringify({ text: "step\n".repeat(900) }).slice(0, 4000);
  assert.equal(hud.apprCutOff({ detail: cut }), true);
  assert.match(hud.apprCardHtml({ id: "c", action: "x", tier: "ask", detail: cut }, 0),
               /cannot be approved here/);
});

check("the HUD draws 'REPLACES CURRENT DATA' only on the marked cards", () => {
  // Review ruling 8.2: the PC marks the state-replacing rows with `replaces`
  // (jarvis_gate.pending()), and the HUD card says so in plain words.
  const marked = hud.apprCardHtml({ id: "s1", action: "restore_backup", tier: "ask",
                                    replaces: true, detail: "{}", prompt: "card" }, 0);
  assert.match(marked, /REPLACES CURRENT DATA/);
  assert.match(marked, /Press Approve again/);
  const ordinary = hud.apprCardHtml({ id: "s2", action: "send_email", tier: "ask",
                                      replaces: false, detail: "{}", prompt: "card" }, 0);
  assert.doesNotMatch(ordinary, /REPLACES CURRENT DATA/);
  // ... and the older-PC fallback names the three real actions, not the
  // review's wording.
  assert.match(hud.apprCardHtml({ id: "s3", action: "restore_backup", tier: "ask",
                                  detail: "{}", prompt: "card" }, 0),
               /REPLACES CURRENT DATA/);
  assert.doesNotMatch(hud.apprCardHtml({ id: "s4", action: "backup_restore", tier: "ask",
                                         detail: "{}", prompt: "card" }, 0),
                      /REPLACES CURRENT DATA/);
});

// ---- THE BLANK CHEQUE (2026-11-18, measured on the owner's phone) ----------
//
// A waiting `change_own_config` card about the owner's cloud settings drew no
// detail at all and still drew a normal Approve: a yes to a change nobody could
// see. The backend HAD sent the detail; the phone dropped it. The desktop had
// its own version of the same hole - apprDescribe() fell back to "(no detail)"
// and the card still offered Approve. A card that cannot say what it would
// change must not be approvable, on both apps.
check("a card that cannot say what it would change has no Approve - Refresh and Deny", () => {
  const blank = hud.apprCardHtml({ id: "n1", action: "change_own_config", tier: "ask",
    notice: { title: "Atlas wants to change one of its settings" } }, 0);
  assert.ok(blank.includes(CARD_NO_DETAIL), "the card does not say the detail did not arrive");
  assert.match(blank, /class="refresh"/, "no Refresh is drawn where Approve would be");
  assert.match(blank, /class="no"/, "Deny must survive");
  assert.doesNotMatch(blank, /class="yes"/, "Approve is still offered on a card with no detail");
  assert.doesNotMatch(blank, /\(no detail\)/, "the old empty fallback is still drawn");
  assert.match(blank, /Atlas wants to change one of its settings/);
  // Every shape a missing detail arrives in: an empty object, machine JSON with
  // nothing sayable, and a blank string are all "no detail".
  for (const detail of ["{}", '{"why":null}', "", "   "]) {
    assert.doesNotMatch(hud.apprCardHtml({ id: "n2", action: "x", detail }, 0), /class="yes"/,
      `detail ${JSON.stringify(detail)} was treated as readable`);
  }
});

check("a card with the change in its detail still approves normally", () => {
  // The exact wire shape of the cloud provider card: jarvis_presets.apply_cloud
  // passes {"text": ...}, which the gate stores as JSON text.
  const text = "Send hard questions to OpenAI instead of answering them on this PC.";
  const html = hud.apprCardHtml({ id: "d1", action: "change_own_config",
    detail: JSON.stringify({ text }) }, 0);
  assert.match(html, /class="yes"/);
  assert.doesNotMatch(html, /class="refresh"/);
  assert.match(html, /Send hard questions to OpenAI/);
  // The sibling escalation card sends two extra keys - it must keep Approve too.
  const esc = hud.apprCardHtml({ id: "d2", action: "change_own_config",
    detail: JSON.stringify({
      text: "Atlas may send a hard question to the cloud without asking first.",
      costs_money: "cloud", pid: "openai",
    }) }, 0);
  assert.match(esc, /class="yes"/);
  assert.match(esc, /Atlas may send a hard question to the cloud/);
  // A command, and a plan carried as {"text": ...}, are readable word for word.
  assert.match(hud.apprCardHtml({ id: "d3", action: "run_shell_on_host",
    detail: "rm -rf ~/Documents" }, 0), /class="yes"/);
  assert.match(hud.apprCardHtml(rows.find((r) => r.id === "r4"), Date.now()), /class="yes"/);
});

console.log(fails.length ? `\n${fails.length} failed` : "\nall approval-row checks passed");
process.exit(fails.length ? 1 : 0);
