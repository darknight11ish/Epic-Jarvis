// One click on "Match Windows" moves the switch once: the PC announces the new
// theme before it answers, and that must not paint the old value back.
import assert from "node:assert/strict";
import * as K from "./uikit.mjs";

const { base, close } = await K.serve();
const browser = await K.launch();
const page = await K.open(browser, base, "settings.html",
  { pending: [], attention: K.ATTENTION_CLEAR }, { width: 1100, height: 800 });
await page.waitForTimeout(800);

const values = await page.evaluate(async () => {
  const box = document.getElementById("follow-system");
  const seen = [];
  let now = box.checked;
  const own = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "checked");
  Object.defineProperty(box, "checked", {
    get: () => own.get.call(box),
    set: (v) => { own.set.call(box, v); seen.push(own.get.call(box)); },
  });
  for (let i = 0; i < 2; i += 1) {
    box.click();
    now = !now;
    seen.push(now);
    await new Promise((r) => setTimeout(r, 500));
  }
  return seen;
});

const changes = values.filter((v, i) => i === 0 || v !== values[i - 1]);
assert.equal(changes.length, 2, `on, then off, with no bounce: ${values}`);
assert.deepEqual(page.__errors, []);
await browser.close();
close();
console.log("match Windows switch: ok");
