/**
 * A window that is hidden or minimised pauses animations (motion.css). The
 * approval card and the bar fade in from nothing, so pausing those would keep
 * a new card unseen until draw_sleep.rs notices the window is back.
 */
import assert from "node:assert/strict";
import * as K from "./uikit.mjs";

const { base, close } = await K.serve();
const browser = await K.launch();
try {
  const page = await browser.newPage({ viewport: { width: 750, height: 600 } });
  await page.goto(`${base}/index.html`);
  const states = await page.evaluate(() => {
    document.documentElement.classList.add("jarvis-asleep");
    const other = document.createElement("div");
    document.body.append(other);
    const state = (el) => getComputedStyle(el).animationPlayState;
    return {
      card: state(document.querySelector(".approval")),
      shell: state(document.querySelector(".shell")),
      other: state(other),
    };
  });
  assert.equal(states.card, "running", "the approval card's entrance is never held");
  assert.equal(states.shell, "running", "the bar's entrance is never held");
  assert.equal(states.other, "paused", "everything else still rests while asleep");
  console.log("asleep-card: ok");
} finally {
  await browser.close();
  await close();
}
