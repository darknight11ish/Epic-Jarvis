/**
 * The Atlas PIN lock screen (unlock.html). It only types: Rust (lock.rs) checks
 * the PIN, counts wrong tries, makes the wait and opens what was asked for,
 * then closes this window. Nothing here can unlock anything by itself.
 */
import { call } from "./invoke-budget.js";

const $ = (id) => document.getElementById(id);
const form = $("ul-form");
const pin = $("ul-pin");
const go = $("ul-go");
const hello = $("ul-hello");
const status = $("ul-status");

/** A refusal from Rust is one plain sentence already. */
const said = (error) => String((error && error.message) || error);

let timer = null;
let busy = false;

function paint(waiting) {
  pin.disabled = busy || waiting;
  go.disabled = busy || waiting;
  hello.disabled = busy;
}

/** Counts the wait down, so the screen never looks stuck. */
export function waitFor(seconds, words) {
  clearInterval(timer);
  let left = Math.max(0, Math.ceil(Number(seconds) || 0));
  const say = () => {
    status.textContent = left > 0
      ? `Too many wrong tries. Try again in ${left}s. Nothing has been erased.`
      : words || "";
  };
  if (left === 0) {
    status.textContent = words || "";
    paint(false);
    return;
  }
  say();
  paint(true);
  timer = setInterval(() => {
    left -= 1;
    say();
    if (left <= 0) {
      clearInterval(timer);
      status.textContent = "You can try again.";
      paint(false);
      pin.focus();
    }
  }, 1000);
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const typed = pin.value;
  if (!typed || busy) return;
  busy = true;
  paint(false);
  status.textContent = "Checking…";
  try {
    const out = await call("unlock_with_pin", { pin: typed }, "action");
    pin.value = "";
    busy = false;
    if (!out || out.ok !== true) waitFor(out?.waitSecs, out?.message);
    else status.textContent = "Unlocked.";
  } catch (error) {
    pin.value = "";
    busy = false;
    status.textContent = said(error);
    paint(false);
  }
  if (!pin.disabled) pin.focus();
});

hello.addEventListener("click", async () => {
  if (busy) return;
  busy = true;
  paint(false);
  status.textContent = "Waiting for Windows Hello…";
  try {
    // A person is answering a prompt, so invoke-budget gives it minutes.
    await call("unlock_with_hello", {}, "action");
    status.textContent = "Unlocked.";
  } catch (error) {
    status.textContent = said(error);
  }
  busy = false;
  paint(false);
});

call("get_theme")
  .then((theme) => { if (theme) document.documentElement.setAttribute("data-theme", theme); })
  .catch(() => {});

call("get_unlock_state")
  .then((out) => {
    if (out && out.pinSet === false) {
      status.textContent = "No Atlas PIN is set. Use Windows Hello.";
      pin.disabled = go.disabled = true;
      return;
    }
    if (out?.waitSecs) waitFor(out.waitSecs, "");
    else pin.focus();
  })
  .catch((error) => { status.textContent = said(error); });
