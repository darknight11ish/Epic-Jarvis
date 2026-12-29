/**
 * "Try again" for a Settings card that could not reach the PC (field test,
 * 2026-12-28: Learning stayed on "The connection to your PC dropped" with its
 * switches hidden, and nothing tried again).
 *
 * One place for every card: it watches each card's status line (`…-state`) and,
 * where the line says the PC could not be reached, puts a button under it. The
 * button reloads the page, which asks every card again and keeps the page you
 * are on. It also reloads once by itself, so a short drop mends on its own.
 */
export const FAILED =
  /connection to your PC dropped|could not be reached|did not answer|could not be asked|not answering/i;

/** How long after a failure the page tries once by itself. */
export const AUTO_MS = 6000;
const ONCE = "jarvis.settings.retried";

export function watch(doc = document, win = window) {
  const lines = [...doc.querySelectorAll('[id$="-state"][role="status"]')];
  let timer = null;
  const typing = () => [...doc.querySelectorAll('input[type="text"], input[type="password"], textarea')]
    .some((box) => box.value && box.value !== box.defaultValue);
  const check = () => {
    let failing = false;
    for (const line of lines) {
      const failed = !line.hidden && FAILED.test(line.textContent || "");
      failing = failing || failed;
      let button = line.nextElementSibling;
      if (!button || !button.classList.contains("settings-retry")) button = null;
      if (failed && !button) {
        button = doc.createElement("button");
        button.type = "button";
        button.className = "btn small settings-retry";
        button.textContent = "Try again";
        button.addEventListener("click", () => win.location.reload());
        line.after(button);
      } else if (!failed && button) {
        button.remove();
      }
    }
    if (failing && !timer && !win.sessionStorage.getItem(ONCE)) {
      timer = win.setTimeout(() => {
        if (typing()) return;
        win.sessionStorage.setItem(ONCE, "1");
        win.location.reload();
      }, AUTO_MS);
    }
  };
  const observer = new win.MutationObserver(check);
  for (const line of lines) {
    observer.observe(line, { childList: true, characterData: true, subtree: true, attributes: true });
  }
  check();
}

if (typeof document !== "undefined") watch();
