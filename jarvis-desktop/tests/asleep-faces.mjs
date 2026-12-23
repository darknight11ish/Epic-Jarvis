/**
 * A hidden or minimised window stops drawing its face
 * (src-tauri/src/draw_sleep.rs sets `window.__jarvisAsleep` on the top page).
 * Counts the face's canvas calls in display mode inside a frame, as the bar
 * and the widget hold it: they go on while awake, stop while asleep and start
 * again on waking.
 */
import assert from "node:assert/strict";
import * as K from "./uikit.mjs";

const { base, close } = await K.serve();
const browser = await K.launch();
try {
  const page = await browser.newPage({ viewport: { width: 400, height: 400 } });
  await page.addInitScript(() => {
    // Every way a face puts pixels down, counted in whichever frame draws.
    window.__draws = 0;
    for (const [proto, names] of [
      [window.CanvasRenderingContext2D, ["clearRect", "fill", "stroke", "drawImage", "fillRect"]],
      [window.WebGLRenderingContext, ["drawArrays", "drawElements"]],
      [window.WebGL2RenderingContext, ["drawArrays", "drawElements"]],
    ]) {
      if (!proto) continue;
      for (const name of names) {
        const real = proto.prototype[name];
        proto.prototype[name] = function (...args) {
          window.__draws += 1;
          return real.apply(this, args);
        };
      }
    }
  });
  await page.goto(`${base}/faces.html?mode=display`);
  const url = `${base}/faces.html?mode=display`;
  await page.setContent(`<iframe src="${url}" style="width:300px;height:300px"></iframe>`);
  await page.waitForTimeout(1500);
  const face = page.frames().find((f) => f !== page.mainFrame());
  const drawnOver = async (ms) => {
    const from = await face.evaluate(() => window.__draws);
    await page.waitForTimeout(ms);
    return (await face.evaluate(() => window.__draws)) - from;
  };
  assert.ok((await drawnOver(1000)) > 0, "an awake face draws");
  await page.evaluate(() => { window.__jarvisAsleep = true; });
  await page.waitForTimeout(200);
  assert.equal(await drawnOver(1000), 0, "an asleep face draws nothing");
  await page.evaluate(() => { window.__jarvisAsleep = false; });
  await page.waitForTimeout(200);
  assert.ok((await drawnOver(1000)) > 0, "a woken face draws again");
  console.log("asleep-faces: ok");
} finally {
  await browser.close();
  await close();
}
