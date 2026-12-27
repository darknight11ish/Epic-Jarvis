/* The key button (Settings -> Devices, the owner's choice of 2026-12-12).
 *
 * A browser or laptop key used to be made only at the PC's terminal. The owner
 * chose a button here too, behind Windows Hello, keeping the terminal way, and
 * made "which ways are allowed" a setting that also needs Windows Hello.
 *
 *  - devices_mint({name, kind}) asks Windows Hello, then the PC's own
 *    POST /api/devices/mint; it answers {device_id, token} once.
 *  - devices_mint_methods({button, terminal, scan}) asks Windows Hello, then
 *    POST /api/devices/mint-methods; the PC keeps at least one way of making
 *    a key on. `scan` is "Sign in a browser"; a PC without it sends none.
 *  - devices_list's answer carries `mint: {button, terminal, scan}`. This file does
 *    not call it: devices.js reads the list (at start and on every devices
 *    event) and hands each answer over as an `atlas-devices-view` event, so
 *    one devices event stays one read.
 *
 * The key is shown with spaces, for a minute, and then taken off the page.
 * There is no Copy button, for the same reason the token has none: Windows
 * keeps copies in Clipboard History and can send them to other devices.
 * Both commands are sent without the read budget, because a person is
 * answering Windows Hello while they wait.
 */
const TAURI = window.__TAURI__;
const IS_TAURI = Boolean(TAURI && TAURI.core && TAURI.core.invoke);
const SHOW_SECONDS = 60;

const $ = (id) => document.getElementById(id);
const el = {
  box: $("dv-mint"),
  name: $("dv-mint-name"),
  kind: $("dv-mint-kind"),
  make: $("dv-mint-make"),
  status: $("dv-mint-status"),
  shown: $("dv-mint-shown"),
  key: $("dv-mint-key"),
  countdown: $("dv-mint-countdown"),
  hide: $("dv-mint-hide"),
  button: $("dv-mint-button"),
  terminal: $("dv-mint-terminal"),
  scan: $("dv-mint-scan"),
  scanRow: $("dv-mint-scan-row"),
  methodsStatus: $("dv-mint-methods-status"),
};

let timer = null;
let left = 0;
let methods = { button: true, terminal: true };

/** Groups of five, so a long key is easier to type. Display only. */
export function spaced(key) {
  return String(key || "").replace(/(.{5})(?=.)/g, "$1 ");
}

/** An error in words, never a bridge error or JSON. */
function words(error) {
  const said = String((error && error.message) || error || "").trim();
  if (!said || /[{}<>]|::|not allowed|undefined|null/i.test(said) || said.length > 400) {
    return "Try again in a moment, or restart Atlas Desktop.";
  }
  return said;
}

function say(target, text, tone) {
  target.textContent = text;
  if (tone) target.dataset.tone = tone;
  else delete target.dataset.tone;
}

function hideKey() {
  clearInterval(timer);
  timer = null;
  left = 0;
  el.key.textContent = "";
  el.countdown.textContent = "";
  el.shown.hidden = true;
}

function paintMethods() {
  el.button.checked = methods.button !== false;
  el.terminal.checked = methods.terminal !== false;
  el.make.disabled = methods.button === false;
  const knowsScan = typeof methods.scan === "boolean";
  el.scanRow.hidden = !knowsScan;
  el.scan.checked = methods.scan === true;
}

/** Takes the `mint` part of the list devices.js just read. A failed read has
 * no `mint`, and the device list's own card says why. */
function takeView(view) {
  if (view && view.mint && typeof view.mint === "object") {
    methods = { button: view.mint.button !== false, terminal: view.mint.terminal !== false };
    if (typeof view.mint.scan === "boolean") methods.scan = view.mint.scan;
    el.box.hidden = false;
    paintMethods();
  }
}

async function makeKey() {
  hideKey();
  el.make.disabled = true;
  say(el.status, "Confirm with Windows Hello…");
  try {
    const out = await TAURI.core.invoke("devices_mint", {
      name: el.name.value,
      kind: el.kind.value,
    });
    el.key.textContent = spaced(out.token);
    el.shown.hidden = false;
    say(el.status, "Made. Type it into that computer's browser, then it is gone from here.", "ok");
    left = SHOW_SECONDS;
    el.countdown.textContent = `Hides in ${left}s`;
    timer = setInterval(() => {
      left -= 1;
      if (left <= 0) {
        hideKey();
        return;
      }
      el.countdown.textContent = `Hides in ${left}s`;
    }, 1000);
  } catch (error) {
    say(el.status, words(error), "bad");
  } finally {
    paintMethods();
  }
}

async function changeMethods(event) {
  const wanted = { button: el.button.checked, terminal: el.terminal.checked };
  if (typeof methods.scan === "boolean") wanted.scan = el.scan.checked;
  el.button.disabled = el.terminal.disabled = el.scan.disabled = true;
  say(el.methodsStatus, "Confirm with Windows Hello…");
  try {
    const out = await TAURI.core.invoke("devices_mint_methods", wanted);
    if (out && out.mint) methods = out.mint;
    say(el.methodsStatus, "Saved.", "ok");
  } catch (error) {
    say(el.methodsStatus, words(error), "bad");
  } finally {
    el.button.disabled = el.terminal.disabled = el.scan.disabled = false;
    paintMethods();
    if (event && event.target) event.target.focus();
  }
}

if (el.box && IS_TAURI) {
  el.make.addEventListener("click", makeKey);
  el.hide.addEventListener("click", hideKey);
  el.button.addEventListener("change", changeMethods);
  el.terminal.addEventListener("change", changeMethods);
  el.scan.addEventListener("change", changeMethods);
  window.addEventListener("atlas-devices-view", (event) => takeView(event.detail));
}
